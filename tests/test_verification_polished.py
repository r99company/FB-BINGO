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


def test_configured_amounts_by_modality_and_stale_config(app, sample):
    repo, series = sample
    card = series.cards[0]
    first = set(card.row_numbers(0))
    second = first | set(card.row_numbers(1))
    config = {"line": True, "line_amount": 12.5, "double_line": True,
              "double_line_amount": 31.75, "bingo": True, "bingo_amount": 103.25}
    window = VerificationWindow(verification_service=VerificationService(repo),
                                called_numbers=first, prizes_provider=lambda: config)
    window.show()
    try:
        window.serial_input.setText(card.serial)
        assert window.verify().line_rows == (0,)
        assert "LÍNEA" in window.payment_label.text() and "12.50" in window.payment_label.text()
        window.called_numbers = second
        assert window.verify().line_rows == (0, 1)
        assert "DOBLE LÍNEA" in window.payment_label.text() and "31.75" in window.payment_label.text()
        window.called_numbers = set(card.numbers)
        assert window.verify().bingo
        assert "103.25" in window.payment_label.text()
        config["bingo_amount"] = 200
        window._refresh_live()
        assert window.payment_label.text() == "Premio: —"
        assert window.verify().bingo
        assert "200.00" in window.payment_label.text()
        config["second_bingo"] = True
        config["second_bingo_amount"] = 80
        assert window.verify().bingo
        assert "confirmar orden" in window.payment_label.text()
        assert "80.00" in window.payment_label.text()
        config["bingo"] = False
        assert window.verify().bingo
        assert "Modalidad no activa" in window.payment_label.text()
        assert "200.00" not in window.payment_label.text()
        window.called_numbers = set()
        assert not window.verify().has_prize
        assert "SIN PREMIO" in window.payment_label.text()
        window.serial_input.setText("999999")
        assert window.verify() is None
        assert window.payment_label.text() == "Premio: —"
    finally:
        window.close()


def test_unconfigured_prize_is_not_invented(app, sample):
    repo, series = sample
    card = series.cards[0]
    window = VerificationWindow(verification_service=VerificationService(repo),
                                called_numbers=set(card.numbers))
    window.serial_input.setText(card.serial)
    assert window.verify().bingo
    assert "Premio sin configurar" in window.payment_label.text()
    assert "$" not in window.payment_label.text()
    window.close()


def test_public_projection_has_exact_balls_no_seller_and_resets(app, sample):
    from app.ui.main_window import TVWindow
    from xml.etree import ElementTree as ET
    repo, series = sample
    real = series.cards[0]
    sales = SalesService(repo.path, repository=repo)
    sales.sell_card(real.serial, seller="PRIVATE SELLER")
    history = [tuple(sorted(real.numbers))]
    tv = TVWindow()
    window = VerificationWindow(verification_service=VerificationService(repo, sales),
                                called_numbers_provider=lambda: history[0],
                                prizes_provider=lambda: {"bingo": True, "bingo_amount": 93.5},
                                public_window_provider=lambda: tv)
    tv.show()
    window.show()
    try:
        window.serial_input.setText(real.serial)
        assert window.verify().bingo
        assert window.public_button.isEnabled()
        window.public_button.click()
        public = tv.public_verification
        assert tv.stack.currentWidget() == public
        assert "BINGO" in public.hero.text()
        assert "93.50" in public.prize.text()
        assert "PRIVATE SELLER" not in " ".join(label.text() for label in public.findChildren(type(public.hero)))
        svg = public.card.property("svg_content")
        root = ET.fromstring(svg)
        circles = [el for el in root.iter() if el.get("class") == "called-number"]
        assert len(circles) == 15 and all(el.tag.endswith("circle") for el in circles)
        from app.printing import A4PrintLayout, A4SvgRenderer, PrintStyle
        from app.printing.qr import load_portal_url
        slot = A4PrintLayout().card_slots()[0]
        printed = ET.fromstring(A4SvgRenderer(style=PrintStyle(portal_base_url=load_portal_url())).render_card(
            real, width=slot.width, height=slot.height
        ))
        # All original cells, labels and QR geometry remain unchanged: only
        # dauber marks and row outlines are added on the screen.
        def original_elements(tree):
            return [(el.tag, dict(el.attrib), el.text) for el in tree.iter()
                    if el.get("class") not in {"called-number", "line-row-highlight"}]
        assert original_elements(root) == original_elements(printed)
        assert {(int(el.get("data-row")), int(el.get("data-column"))) for el in circles} == {
            (row, col) for row, values in enumerate(real.grid)
            for col, val in enumerate(values) if val is not None
        }
        assert public.progress.value() == 15
        history[0] = ()
        tv.update_game(None, ())
        window._refresh_live()
        assert tv.stack.currentIndex() == 0 and public.card.property("svg_content") == ""
        assert not window.public_button.isEnabled()
        assert not window.verify().has_prize
        window.public_button.click()
        assert "SIN PREMIO" in public.hero.text()
        assert "93.50" not in public.prize.text()
        tv.clear_public_verification()
        assert tv.stack.currentIndex() == 0
        window.serial_input.setText("999999")
        assert window.verify() is None
        assert not window.public_button.isEnabled()
    finally:
        window.close()
        tv.close()


def test_public_card_matches_printed_card_with_real_qr_and_custom_style(sample):
    from xml.etree import ElementTree as ET
    from app.printing import A4PrintLayout, A4SvgRenderer, PrintStyle
    from app.ui.public_verification import verification_card_svg

    _, series = sample
    card = series.cards[2]
    style = PrintStyle(
        brand_title="FB-BINGO PRUEBA",
        portal_base_url="https://example.org/cartones",
        empty_cell_color="#EEF0F9", accent_color="#FF5588",
    )
    slot = A4PrintLayout().card_slots()[0]
    original = ET.fromstring(A4SvgRenderer(style=style).render_card(
        card, width=slot.width, height=slot.height,
    ))
    row = card.row_numbers(1)
    screen = ET.fromstring(verification_card_svg(card, row, style))
    decorations = {"called-number", "line-row-highlight"}
    def elements(tree):
        return [(element.tag, element.attrib, element.text) for element in tree.iter()
                if element.get("class") not in decorations]
    assert elements(screen) == elements(original)
    assert len([e for e in screen.iter() if e.get("class") == "called-number"]) == 5
    assert len([e for e in screen.iter() if e.get("class") == "line-row-highlight"]) == 1
    assert any(e.get("class") == "qr-code" for e in screen.iter())
    assert all(e.get("class") not in decorations for e in original.iter())
