import pytest

from app.cards import CardModel, SeriesGenerator


@pytest.mark.parametrize("model", [CardModel.A, CardModel.B])
@pytest.mark.parametrize("seed,variant", [(0, 0), (17, 1), (2026, 2)])
def test_cached_scoring_preserves_seeded_grids(monkeypatch, model, seed, variant):
    cache = SeriesGenerator._cached_row_distance
    cache.cache_clear()
    args = dict(series_id="CACHE-EQUIVALENCE", model=model, serial_start=100, variant=variant)
    try:
        cold = SeriesGenerator(seed=seed).generate(**args)
        warm = SeriesGenerator(seed=seed).generate(**args)
        with monkeypatch.context() as patch:
            patch.setattr(SeriesGenerator, "_cached_row_distance",
                          staticmethod(SeriesGenerator._hamming))
            uncached = SeriesGenerator(seed=seed).generate(**args)

        def snapshot(series):
            return series.series_id, tuple(
                (card.serial, card.model, card.grid) for card in series.cards
            )

        assert snapshot(cold) == snapshot(warm) == snapshot(uncached)
    finally:
        cache.cache_clear()
