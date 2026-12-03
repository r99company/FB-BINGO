from itertools import combinations

import pytest

from app.cards import CardModel, SeriesGenerator
from app.database import SQLiteSeriesRepository
from app.production.service import ProductionService


@pytest.mark.parametrize("model", [CardModel.A, CardModel.B])
def test_production_occupancy_diversity(tmp_path, model):
    repository = SQLiteSeriesRepository(tmp_path / "cards.db")
    service = ProductionService(repository, SeriesGenerator(seed=42), max_cards=600)
    lot = service.create_lot(1, 60, model=model)
    service.generate_lot(lot.lot_id)
    cards = repository.get_cards_range(1, 60)
    assert len({card.serial for card in cards}) == 60
    masks = [service._layout_mask(card) for card in cards]
    assert all(service._mask_distance(a, b) >= 6 for a, b in combinations(masks, 2))
    for offset in range(0, 60, 6):
        series = cards[offset:offset + 6]
        assert sorted(n for card in series for n in card.numbers) == list(range(1, 91))
        for row in range(3):
            assert len({mask[row] for mask in masks[offset:offset + 6]}) == 6
    service.generate_lot(lot.lot_id)
    assert repository.get_cards_range(1, 60) == cards
