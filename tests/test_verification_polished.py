from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from app.cards import CardModel, SeriesGenerator
from app.database import SQLiteSeriesRepository
from app.sales import SalesService
from app.ui.verification_window import VerificationWindow
from app.verification import VerificationService


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def sample(tmp_path):
    repo = SQLiteSeriesRepository(tmp_path / "sample.db")
    series = SeriesGenerator(seed=77).generate("0001", CardModel.A, 12500)
    repo.save(series)
    return repo, series


def test_keypad_enter_recheck_and_clear(app, sample):
    repo, series = sample
    card = series.cards[0]
    called = tuple(sorted(card.numbers))
    window = VerificationWindow(verification_service=VerificationService(repo),
                                called_numbers=called, expected_model=CardModel.A)
    window.show()
    try:
        for digit in "12500":
            window.findChild(QPushButton, "Key" + digit).click()
        assert window.serial_input.text() == "12500"
        QTest.keyClick(window.serial_input, Qt.Key.Key_Return)
        assert window.result is not None and window.result.bingo
        assert window.hits.value() == 15
        assert "Ninguno" in window.missing_label.text()
        assert window.result_label.property("tone") == "win"
        assert "Última:" in window.live_label.text()
        window.serial_input.setText("99999")
        assert window.result is None
        assert window.card_preview.property("svg_content") == ""
        QTest.keyClick(window.serial_input, Qt.Key.Key_Return)
        assert window.result is None
        assert window.result_label.property("tone") == "error"
    finally:
        window.close()


def test_live_draw_model_and_failure_never_leave_old_winner(app, sample):
    repo, series = sample
    card = series.cards[0]
    current = [tuple(card.numbers)]
    models = [CardModel.A]

    def provider():
        if current[0] is None:
            raise RuntimeError("unavailable")
        return current[0]

    window = VerificationWindow(verification_service=VerificationService(repo),
                                called_numbers_provider=provider,
                                expected_model_provider=lambda: models[0],
                                expected_model=CardModel.A)
    window.show()
    try:
        window.serial_input.setText(card.serial)
        assert window.verify().bingo
        current[0] = ()
        window._refresh_live()
        assert window.result is None
        assert window.card_preview.property("svg_content") == ""
        assert not window.verify().bingo
        models[0] = CardModel.B
        window._refresh_live()
        assert window.result is None
        assert window.verify() is None
        models[0] = CardModel.A
        current[0] = tuple(card.numbers)
        assert window.verify().bingo
        current[0] = None
        assert window.verify() is None
        assert "NO SE PUDO" in window.result_label.text()
        assert window.card_preview.property("svg_content") == ""
    finally:
        window.close()


def test_exact_serial_and_indexed_sale_lookup(sample, monkeypatch):
    repo, series = sample
    card = series.cards[0]
    sales = SalesService(repo.path, repository=repo)
    sales.sell_series("0001", seller="Vendedor")
    monkeypatch.setattr(sales, "list_sales", lambda: pytest.fail("Full sale scan"))
    service = VerificationService(repo, sales)
    result = service.verify("12500", set(card.numbers))
    assert result.card == card and result.sold and result.sale_type == "serie"
    assert result.seller == "Vendedor"
    with pytest.raises(ValueError, match="no existe"):
        service.verify("9999-012500", set(card.numbers))


def test_serial_header_is_never_marked_as_called_ball(app, tmp_path):
    repo = SQLiteSeriesRepository(tmp_path / "low.db")
    series = SeriesGenerator(seed=91).generate("0001", CardModel.A, 1)
    repo.save(series)
    card = series.cards[0]
    window = VerificationWindow(verification_service=VerificationService(repo),
                                called_numbers={1}, expected_model=CardModel.A)
    window.serial_input.setText("1")
    assert window.verify() is not None
    svg = window.card_preview.property("svg_content")
    assert svg.count('class="called-number"') == int(1 in card.numbers)
    window.close()
