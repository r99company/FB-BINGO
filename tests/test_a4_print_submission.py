from __future__ import annotations

import os
import re
from collections import Counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QPageLayout, QPageSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QPushButton

from app.cards import CardModel, SeriesGenerator
from app.database import SQLiteSeriesRepository
from app.ui import generator_window


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def sample_database(tmp_path_factory):
    repository = SQLiteSeriesRepository(tmp_path_factory.mktemp("a4-sample") / "sample.sqlite3")
    generator = SeriesGenerator(seed=19)
    for series in range(1, 4):
        repository.save(generator.generate(f"{series:04d}", CardModel.A, serial_start=(series - 1) * 6 + 1))
    return repository.path.read_bytes()


@pytest.fixture
def loaded_widget(app, sample_database, tmp_path, monkeypatch):
    database = tmp_path / "sample.sqlite3"
    database.write_bytes(sample_database)
    repository = SQLiteSeriesRepository(database)
    widget = generator_window.GeneratorWidget(repository, max_cards=30)
    widget.series_count.setValue(3)
    widget.generate_series()
    assert len(widget._cards) == 18

    def must_not_generate(*args, **kwargs):
        pytest.fail("Printing must not create or generate production lots")

    monkeypatch.setattr(widget.production_service, "create_lot", must_not_generate)
    monkeypatch.setattr(widget.production_service, "generate_lot", must_not_generate)
    warnings = []
    monkeypatch.setattr(generator_window.QMessageBox, "warning",
                        lambda parent, title, text: warnings.append((title, text)))
    before = repository.path.read_bytes()
    cards_before = repository.get_cards_range(1, 18)
    yield widget, warnings
    assert repository.path.read_bytes() == before
    assert repository.get_cards_range(1, 18) == cards_before
    widget.close()


def _click_print(widget):
    button = next(b for b in widget.findChildren(QPushButton) if b.text() == "IMPRIMIR SERIES GENERADAS")
    button.click()


def _dialog(monkeypatch, configure, accepted=True):
    class Dialog:
        DialogCode = QPrintDialog.DialogCode

        def __init__(self, printer, parent):
            self.printer = printer

        def setWindowTitle(self, title):
            pass

        def exec(self):
            configure(self.printer)
            return self.DialogCode.Accepted if accepted else self.DialogCode.Rejected

    monkeypatch.setattr(generator_window, "QPrintDialog", Dialog)


@pytest.mark.parametrize("duplicate", [False, True])
def test_real_qt_pdf_for_three_persisted_series(monkeypatch, loaded_widget, tmp_path, duplicate):
    widget, warnings = loaded_widget
    widget.duplicate_column.setChecked(duplicate)
    output = tmp_path / "sample.pdf"

    def choose_pdf(printer):
        assert printer.pageLayout().pageSize().id() == QPageSize.PageSizeId.A4
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
        printer.setResolution(300)

    # Qt SVG may convert text to paths/raster during PDF printing. Record the
    # actual SVG passed to the real renderer for exact serial counts independently
    # of whether the PDF backend preserves selectable text.
    rendered_serials = []

    class CapturingRenderer(QSvgRenderer):
        def __init__(self, data):
            super().__init__(data)
            self.serials = Counter(re.findall(r"\b\d{4}-\d{6}\b", bytes(data).decode("utf-8")))

        def render(self, painter):
            super().render(painter)
            rendered_serials.append(self.serials)

    monkeypatch.setattr(generator_window, "QSvgRenderer", CapturingRenderer)
    _dialog(monkeypatch, choose_pdf)
    _click_print(widget)
    assert warnings == []
    assert "EXPORTACIÓN PDF FINALIZADA" in widget.preview_label.text()
    document = QPdfDocument()
    assert document.load(str(output)) == QPdfDocument.Error.None_
    assert document.pageCount() == (3 if duplicate else 2)
    expected_chunks = [widget._cards[i:i + (6 if duplicate else 12)]
                       for i in range(0, 18, 6 if duplicate else 12)]
    for index, cards in enumerate(expected_chunks):
        size = document.pagePointSize(index)
        assert size.width() == pytest.approx(595.3, abs=1)
        assert size.height() == pytest.approx(841.9, abs=1)
        # A real nonblank page reached the PDF backend.
        image = document.render(index, QSize(180, 255))
        assert not image.isNull()
        assert any(image.pixelColor(x, y).red() < 220
                   for x in range(5, 175, 3) for y in range(5, 250, 3))
        expected = Counter(card.serial for card in cards)
        if duplicate:
            expected = Counter({serial: 2 for serial in expected})
        assert rendered_serials[index] == expected
    document.close()


@pytest.mark.parametrize(
    "scenario, expected_warning, begin_calls, end_calls, pages",
    [
        ("cancel", None, 0, 0, 0),
        ("letter", "Selecciona papel A4", 0, 0, 0),
        ("invalid", "destino PDF válido", 0, 0, 0),
        ("begin", "No se pudo iniciar", 1, 0, 0),
        ("new_page", "nueva página A4", 1, 1, 1),
        ("end", "No se pudo finalizar", 1, 1, 2),
        ("aborted", "No se pudo finalizar", 1, 1, 2),
        ("error", "No se pudo finalizar", 1, 1, 2),
        ("success", None, 1, 1, 2),
    ],
)
def test_native_submission_and_failures(monkeypatch, loaded_widget, scenario, expected_warning,
                                        begin_calls, end_calls, pages):
    widget, warnings = loaded_widget
    widget.duplicate_column.setChecked(False)
    calls = Counter()

    class Printer:
        PrinterMode = QPrinter.PrinterMode
        PrinterState = QPrinter.PrinterState
        OutputFormat = QPrinter.OutputFormat

        def __init__(self, mode):
            self.layout = QPageLayout()
            self.layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))

        def setPageSize(self, size):
            self.layout.setPageSize(size)

        def pageLayout(self):
            return self.layout

        def isValid(self):
            return scenario != "invalid"

        def newPage(self):
            calls["newPage"] += 1
            return scenario != "new_page"

        def printerState(self):
            return {"aborted": self.PrinterState.Aborted, "error": self.PrinterState.Error}.get(
                scenario, self.PrinterState.Idle)

        def outputFormat(self):
            return self.OutputFormat.NativeFormat

    class Painter:
        def begin(self, printer):
            calls["begin"] += 1
            return scenario != "begin"

        def end(self):
            calls["end"] += 1
            return scenario != "end"

    class SvgRenderer:
        def __init__(self, svg):
            pass

        def isValid(self):
            return True

        def render(self, painter):
            calls["render"] += 1

    def configure(printer):
        if scenario == "letter":
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))

    monkeypatch.setattr(generator_window, "QPrinter", Printer)
    monkeypatch.setattr(generator_window, "QPainter", Painter)
    monkeypatch.setattr(generator_window, "QSvgRenderer", SvgRenderer)
    _dialog(monkeypatch, configure, accepted=scenario != "cancel")
    # A previous successful job must not leave the same success label after a failure/cancellation.
    widget.preview_label.setText("TRABAJO DE IMPRESIÓN ENVIADO")
    _click_print(widget)
    assert calls["begin"] == begin_calls
    assert calls["end"] == end_calls
    assert calls["render"] == pages
    if expected_warning:
        assert len(warnings) == 1
        assert expected_warning in warnings[0][1]
        assert "IMPRESIÓN NO CONFIRMADA" in widget.preview_label.text()
    else:
        assert warnings == []
        if scenario == "cancel":
            assert "IMPRESIÓN CANCELADA" in widget.preview_label.text()
        else:
            assert "TRABAJO DE IMPRESIÓN ENVIADO · 2 hojas A4 · 18 cartones" in widget.preview_label.text()
    assert "IMPRESIÓN COMPLETADA" not in widget.preview_label.text()
