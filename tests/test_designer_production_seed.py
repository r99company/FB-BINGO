import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.cards import CardModel, SeriesGenerator
from app.database import SQLiteSeriesRepository
from app.printing import A4SvgRenderer
from app.ui.designer_window import DesignerWindow


def test_designer_preview_uses_persisted_series_instead_of_reseeding(tmp_path, monkeypatch):
    monkeypatch.setattr("app.ui.designer_window.application_data_dir", lambda: tmp_path)
    app = QApplication.instance() or QApplication([])
    repo = SQLiteSeriesRepository(tmp_path / "test_bingo.db")
    generator = SeriesGenerator()
    series = generator.generate("1923", CardModel.A, serial_start=11533, variant=1)
    assert series.cards != generator.generate("1923", CardModel.A, serial_start=11533).cards
    repo.save(series)
    window = DesignerWindow(repo)
    try:
        window.set_preview_card_number("11534")
        expected = A4SvgRenderer(layout=window._layout(), style=window._style()).render_columns(series.cards, series.cards)
        assert window.preview_svg() == expected
        assert "Serie guardada 1923" in window.preview_info.text()
    finally:
        window.close()
        app.processEvents()
