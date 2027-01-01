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
        PrintDialogOption = QPrintDialog.PrintDialogOption
        PrintRange = QPrintDialog.PrintRange

        def setOption(self, option, enabled):
            assert not enabled

        def setPrintRange(self, selected):
            assert selected == self.PrintRange.AllPages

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

    paint_real = generator_window.paint_svg_page

    def capture_page(svg, painter):
        rendered_serials.append(Counter(re.findall(r"\b\d{4}-\d{6}\b", svg)))
        paint_real(svg, painter)

    monkeypatch.setattr(generator_window, "paint_svg_page", capture_page)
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
        pdf_text = document.getAllText(index).text()
        missing = [serial for serial in expected if serial not in pdf_text]
        assert not missing, f"Missing expected serials on PDF page {index + 1}: {missing!r}; extracted text={pdf_text!r}"
    document.close()


@pytest.mark.parametrize(
    "scenario, expected_warning, begin_calls, end_calls, pages",
    [
        ("cancel", None, 0, 0, 0),
        ("letter", "Selecciona papel A4", 0, 0, 0),
        ("invalid", "destino PDF válido", 0, 0, 0),
        ("native_range", "Todas las páginas", 0, 0, 0),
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
        PrintRange = QPrinter.PrintRange
        OutputFormat = QPrinter.OutputFormat

        def __init__(self, mode):
            self.layout = QPageLayout()
            self.layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))

        def setPageSize(self, size):
            self.layout.setPageSize(size)

        def pageLayout(self):
            return self.layout

        def printRange(self):
            return self.PrintRange.PageRange if scenario == "native_range" else self.PrintRange.AllPages

        def isValid(self):
            return scenario != "invalid"

        def copyCount(self):
            return 1

        def setCopyCount(self, count):
            assert count == 1

        def abort(self):
            return True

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
    monkeypatch.setattr(generator_window, "paint_svg_page", lambda svg, painter: calls.update(["render"]))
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


@pytest.mark.parametrize("duplicate", [True, False])
def test_repeat_saved_lot_exact_serials_and_copy_count(monkeypatch, loaded_widget, tmp_path, duplicate):
    widget, warnings = loaded_widget
    assert widget.duplicate_column.isChecked()
    assert "3 hojas" in widget.pages_label.text()
    assert "36 físicos" in widget.pages_label.text()
    widget.duplicate_column.setChecked(duplicate)
    pages_per_copy = 3 if duplicate else 2
    assert f"{pages_per_copy} hojas" in widget.pages_label.text()
    assert f"{36 if duplicate else 18} físicos" in widget.pages_label.text()
    expected = [c.serial for c in widget._cards]
    outputs = []
    for index in range(2):
        output = tmp_path / f"repeat{index}.pdf"
        def choose_pdf(printer):
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(output))
            printer.setResolution(300)
            printer.setCopyCount(2)
        _dialog(monkeypatch, choose_pdf)
        _click_print(widget)
        doc = QPdfDocument()
        assert doc.load(str(output)) == QPdfDocument.Error.None_
        assert doc.pageCount() == 2 * pages_per_copy
        texts = [doc.getAllText(page).text() for page in range(2 * pages_per_copy)]
        assert texts[:pages_per_copy] == texts[pages_per_copy:]
        missing = [serial for serial in expected if serial not in "".join(texts[:pages_per_copy])]
        assert not missing, f"Missing serials in repeated PDF: {missing!r}; extracted pages={texts[:pages_per_copy]!r}"
        outputs.append(texts)
        doc.close()
    assert outputs[0] == outputs[1]
    assert warnings == []


def test_cancel_mid_job(monkeypatch, loaded_widget, tmp_path):
    from PySide6.QtWidgets import QProgressDialog
    widget, warnings = loaded_widget
    output = tmp_path / "cancel.pdf"
    def choose_pdf(printer):
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
        printer.setResolution(300)
    _dialog(monkeypatch, choose_pdf)
    paint_real = generator_window.paint_svg_page
    pages = []
    def cancel_after_first(svg, painter):
        paint_real(svg, painter)
        pages.append(1)
        widget.findChild(QProgressDialog).cancel()
    monkeypatch.setattr(generator_window, "paint_svg_page", cancel_after_first)
    _click_print(widget)
    assert len(pages) == 1
    assert "IMPRESIÓN CANCELADA" in widget.preview_label.text()
    assert not widget._printing
    assert warnings == []

def test_duplicate_mode_default_preview_svg_export_and_capacity(monkeypatch, loaded_widget, tmp_path):
    widget, warnings = loaded_widget
    from xml.etree import ElementTree as ET
    from app.printing.qr import save_portal_url
    monkeypatch.setattr("app.printing.qr._config_path", lambda: tmp_path / "portal.txt")
    save_portal_url("https://example.com/consulta")
    widget.preview_a4()
    assert widget.duplicate_column.isChecked()
    cards = ET.fromstring(widget._svg).findall("{http://www.w3.org/2000/svg}g")
    assert len(cards) == 12
    for left, right in zip(cards[::2], cards[1::2]):
        assert left.attrib["transform"] != right.attrib["transform"]
        # All children, including numbers, serial text and real QR path, match.
        assert [ET.tostring(c) for c in left] == [ET.tostring(c) for c in right]
        assert any(c.attrib.get("class") == "qr-code" for c in left)
    default = Counter(re.findall(r"\b\d{4}-\d{6}\b", widget._svg))
    assert default == Counter({c.serial: 2 for c in widget._cards[:6]})
    widget.preview_a4()
    assert "6 cartones repetidos" in widget.preview_label.text()
    output = tmp_path / "first-sheet.svg"
    monkeypatch.setattr(generator_window.QFileDialog, "getSaveFileName",
                        lambda *args: (str(output), "SVG"))
    widget.save_a4()
    assert output.read_text(encoding="utf-8") == widget._svg
    widget.duplicate_column.setChecked(False)
    assert Counter(re.findall(r"\b\d{4}-\d{6}\b", widget._svg)) == Counter(
        {c.serial: 1 for c in widget._cards[:12]})
    widget.save_a4()
    assert output.read_text(encoding="utf-8") == widget._svg
    widget.duplicate_column.setChecked(True)
    assert Counter(re.findall(r"\b\d{4}-\d{6}\b", widget._svg)) == default
    assert warnings == []

    large = generator_window.GeneratorWidget(widget.repository, max_cards=30_000)
    large.series_count.setValue(2500)
    assert "2,500 hojas" in large.pages_label.text()
    assert "30,000 físicos" in large.pages_label.text()
    large.duplicate_column.setChecked(False)
    assert "1,250 hojas" in large.pages_label.text()
    assert "15,000 físicos" in large.pages_label.text()
    large.close()


def test_windows_print_font_fallback_uses_installed_files(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app.printing import qt_page

    font_dir = tmp_path / "Fonts"
    font_dir.mkdir()
    (font_dir / "arial.ttf").touch()
    (font_dir / "arialbd.ttf").touch()
    calls = []

    class FontDatabase:
        @staticmethod
        def hasFamily(name):
            return bool(calls)

        @staticmethod
        def addApplicationFont(filename):
            calls.append(filename)
            return 0

    monkeypatch.setattr(qt_page, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setenv("WINDIR", str(tmp_path))
    monkeypatch.setattr(qt_page, "QFontDatabase", FontDatabase)
    qt_page.prepare_print_fonts()
    assert calls == [str(font_dir / "arial.ttf"), str(font_dir / "arialbd.ttf")]
    qt_page.prepare_print_fonts()
    assert len(calls) == 2

    # If neither the platform database nor the installed files supply Arial,
    # abort before exporting instead of silently producing box glyphs.
    calls.clear()
    (font_dir / "arial.ttf").unlink()
    (font_dir / "arialbd.ttf").unlink()
    with pytest.raises(RuntimeError, match="Arial"):
        qt_page.prepare_print_fonts()
