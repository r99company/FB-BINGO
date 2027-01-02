""""End-to-end regression: the same persisted serial survives two exported copies and verifies."""
import os
import re
from collections import Counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QApplication, QPushButton

from app.cards import CardModel
from app.database import SQLiteSeriesRepository
from app.ui import generator_window
from app.ui.verification_window import VerificationWindow
from app.verification import VerificationService


def test_reopen_print_twice_verify_current_prize(tmp_path, monkeypatch):
    application = QApplication.instance() or QApplication([])
    assert application is not None
    db = tmp_path / "integrated.sqlite3"
    repo = SQLiteSeriesRepository(db)
    first = generator_window.GeneratorWidget(repo, max_cards=30)
    first.model.setCurrentIndex(first.model.findData(CardModel.B.value))
    first.series_count.setValue(3)
    first.generate_button.click()
    original = repo.get_cards_range(1, 18)
    first.close()
    before = db.read_bytes()

    reopened = generator_window.GeneratorWidget(SQLiteSeriesRepository(db), max_cards=30)
    reopened.series_count.setValue(3)
    reopened.generate_button.click()
    assert reopened._cards == original
    assert reopened.model.currentData() == CardModel.B.value
    reopened.duplicate_column.setChecked(False)
    outputs = (tmp_path / "a.pdf", tmp_path / "b.pdf")
    destinations = iter(outputs)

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
            self.printer.setOutputFileName(str(next(destinations)))
            self.printer.setResolution(150)
            return self.DialogCode.Accepted

    # Qt's Windows PDF backend may convert SVG text to paths. Verify the exact
    # serials submitted to the real SVG renderer instead of relying on text
    # extraction from the resulting PDF.
    rendered_serials = []
    paint_real = generator_window.paint_svg_page

    def capture_page(svg, painter):
        rendered_serials.append(Counter(re.findall(r"\\b\\d{4}-\\d{6}\\b", svg)))
        paint_real(svg, painter)

    monkeypatch.setattr(generator_window, "paint_svg_page", capture_page)
    monkeypatch.setattr(generator_window, "QPrintDialog", Dialog)
    button = next(b for b in reopened.findChildren(QPushButton)
                  if b.text() == "IMPRIMIR SERIES GENERADAS")
    expected_pages = [Counter(card.serial for card in original[:12]),
                      Counter(card.serial for card in original[12:18])]
    for destination in outputs:
        first_page_index = len(rendered_serials)
        button.click()
        document = QPdfDocument()
        assert document.load(str(destination)) == QPdfDocument.Error.None_
        assert document.pageCount() == 2
        # PySide6 6.8 requires an explicit render target size.
        assert all(not document.render(page, QSize(1191, 1684)).isNull() for page in range(2))
        assert rendered_serials[first_page_index:first_page_index + 2] == expected_pages
        document.close()
        assert reopened._cards == original and db.read_bytes() == before

    selected = original[15]
    prize = {"line": True, "line_amount": 12, "double_line": True,
             "double_line_amount": 25, "bingo": True, "bingo_amount": 125}
    verification = VerificationWindow(
        verification_service=VerificationService(repo),
        called_numbers=set(selected.numbers), expected_model=CardModel.B,
        prizes_provider=lambda: prize,
    )
    verification.show()
    verification.serial_input.setText(selected.serial)
    result = verification.verify()
    assert result.card == selected and result.bingo
    assert "125.00" in verification.payment_label.text()
    prize["bingo_amount"] = 250
    verification._refresh_live()
    assert verification.result is None
    assert verification.verify().bingo
    assert "250.00" in verification.payment_label.text()
    assert repo.get_cards_range(1, 18) == original and db.read_bytes() == before
    verification.close()
    reopened.close()
