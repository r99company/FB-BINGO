import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from app.cards import CardModel
from app.database import SQLiteSeriesRepository
from app.production import DuplicateProductionError, ProductionService
from app.ui import generator_window


def test_reopen_and_adjacent_generation_through_widget(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "test.sqlite3"
    repo = SQLiteSeriesRepository(db)
    widget = generator_window.GeneratorWidget(repo, max_cards=30)
    warnings = []
    monkeypatch.setattr(generator_window.QMessageBox, "warning", lambda *args: warnings.append(args))
    widget.model.setCurrentIndex(widget.model.findData(CardModel.B.value))
    widget.generate_button.click()
    assert not warnings
    original = repo.get_cards_range(1, 6)
    saved = db.read_bytes()
    widget.close()

    restarted = generator_window.GeneratorWidget(SQLiteSeriesRepository(db), max_cards=30)
    assert restarted.model.currentData() == CardModel.A.value
    old_create = restarted.production_service.create_lot
    def no_generate(*args, **kwargs):
        pytest.fail("Reopening stored lot must not generate")
    monkeypatch.setattr(restarted.production_service, "create_lot", no_generate)
    for _ in range(3):
        restarted.generate_button.click()
        assert not warnings
        assert restarted._cards == original
        assert restarted.model.currentData() == CardModel.B.value
        assert "REIMPRESIÓN" in restarted.preview_label.text()
    assert db.read_bytes() == saved

    monkeypatch.setattr(restarted.production_service, "create_lot", old_create)
    restarted._select_next_free()
    assert restarted.start_card.value() == 7
    restarted.generate_button.click()
    assert not warnings
    assert len(restarted._cards) == 6
    assert repo.get_cards_range(1, 6) == original
    assert repo.count_cards() == 12
    restarted.close()


def test_failed_lot_resumes_same_identity_and_preserves_complete_series(tmp_path, monkeypatch):
    repo = SQLiteSeriesRepository(tmp_path / "partial.sqlite3")
    service = ProductionService(repo)
    lot = service.create_lot(1, 12)
    original_generate = service._generate_candidate
    def fail_second(series_id, *args, **kwargs):
        if series_id == "0002":
            raise RuntimeError("controlled failure")
        return original_generate(series_id, *args, **kwargs)
    monkeypatch.setattr(service, "_generate_candidate", fail_second)
    with pytest.raises(RuntimeError, match="controlled failure"):
        service.generate_lot(lot.lot_id)
    first = repo.get_cards_range(1, 6)
    assert service.get_lot(lot.lot_id).status == "failed"
    restarted = ProductionService(SQLiteSeriesRepository(repo.path))
    retry = restarted.create_lot(1, 12)
    assert retry.lot_id == lot.lot_id
    assert restarted.generate_lot(retry.lot_id).status == "generated"
    assert repo.get_cards_range(1, 6) == first
    assert repo.count_cards() == 12
    with repo._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM production_lots").fetchone()[0] == 1


def test_completed_damaged_lot_cannot_regenerate_even_as_different_model(tmp_path):
    repo = SQLiteSeriesRepository(tmp_path / "damaged.sqlite3")
    service = ProductionService(repo)
    lot = service.create_lot(1, 12)
    service.generate_lot(lot.lot_id)
    with repo._connect() as db:
        db.execute("DELETE FROM cards WHERE series_id = '0002'")
        db.execute("DELETE FROM series WHERE series_id = '0002'")
    before = repo.get_cards_range(1, 6)
    with pytest.raises(DuplicateProductionError, match="incompleto"):
        service.generate_lot(lot.lot_id)
    overlapping = service.create_lot(7, 18, CardModel.B)
    with pytest.raises(DuplicateProductionError, match="incompleto"):
        service.generate_lot(overlapping.lot_id)
    assert service.get_lot(lot.lot_id).status == "generated"
    assert repo.get_cards_range(1, 6) == before
    assert repo.count_cards() == 6


def test_mismatched_partial_range_does_not_generate_prefix(tmp_path):
    repo = SQLiteSeriesRepository(tmp_path / "model.sqlite3")
    service = ProductionService(repo)
    stored = service.create_lot(7, 12, CardModel.B)
    service.generate_lot(stored.lot_id)
    before = repo.get_cards_range(7, 12)
    overlap = service.create_lot(1, 12, CardModel.A)
    with pytest.raises(DuplicateProductionError, match="modelo distinto"):
        service.generate_lot(overlap.lot_id)
    assert repo.count_cards() == 6
    assert repo.get_cards_range(7, 12) == before


def test_repeat_real_print_same_saved_lot(tmp_path, monkeypatch):
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from PySide6.QtWidgets import QPushButton
    app = QApplication.instance() or QApplication([])
    repo = SQLiteSeriesRepository(tmp_path / "reprint.sqlite3")
    widget = generator_window.GeneratorWidget(repo, max_cards=30)
    widget.generate_button.click()
    widget.duplicate_column.setChecked(False)
    before = repo.path.read_bytes()
    exact = widget._cards
    outputs = iter([tmp_path / "one.pdf", tmp_path / "two.pdf"])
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
            self.printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            self.printer.setOutputFileName(str(next(outputs)))
            self.printer.setResolution(150)
            return self.DialogCode.Accepted
    monkeypatch.setattr(generator_window, "QPrintDialog", Dialog)
    def cannot_generate(*args, **kwargs):
        pytest.fail("Printing must never regenerate a saved lot")
    monkeypatch.setattr(widget.production_service, "create_lot", cannot_generate)
    monkeypatch.setattr(widget.production_service, "generate_lot", cannot_generate)
    btn = next(b for b in widget.findChildren(QPushButton) if b.text() == "IMPRIMIR SERIES GENERADAS")
    for output in ("one.pdf", "two.pdf"):
        btn.click()
        pdf = QPdfDocument()
        assert pdf.load(str(tmp_path / output)) == QPdfDocument.Error.None_
        assert pdf.pageCount() == 1
        pdf.close()
        assert widget._cards == exact
        assert repo.path.read_bytes() == before
    widget.close()
