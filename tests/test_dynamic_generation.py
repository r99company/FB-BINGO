import os
from time import perf_counter

from app.cards import CardModel, SeriesGenerator


def _mask(card):
    return tuple(tuple(cell is not None for cell in row) for row in card.grid)


def _distance(first, second):
    return sum(
        cell_a != cell_b
        for row_a, row_b in zip(first, second)
        for cell_a, cell_b in zip(row_a, row_b)
    )


def test_model_a_never_exceeds_two_numbers_in_a_column():
    series = SeriesGenerator(seed=1001).generate("MODEL-A", CardModel.A)
    assert all(1 <= count <= 2 for card in series.cards for count in card.column_counts)


def test_model_b_allows_zero_to_three_numbers_in_a_column():
    series = SeriesGenerator(seed=1002).generate("MODEL-B", CardModel.B)
    assert all(0 <= count <= 3 for card in series.cards for count in card.column_counts)


def test_each_series_has_at_least_five_distinct_card_layouts():
    series = SeriesGenerator(seed=1003).generate("DYNAMIC", CardModel.A)
    masks = [_mask(card) for card in series.cards]
    assert len(set(masks)) >= 5


def test_each_series_avoids_near_duplicate_card_layouts():
    series = SeriesGenerator(seed=1005).generate("DYNAMIC-DISTANCE", CardModel.A)
    masks = [_mask(card) for card in series.cards]
    distances = [_distance(masks[i], masks[j]) for i in range(6) for j in range(i + 1, 6)]
    assert min(distances) >= 8


def test_250_series_can_be_generated_without_random_failure():
    # Default CI stays bounded; opt in to the full commercial batch.
    series_count = int(os.environ.get("FB_BINGO_TEST_SERIES", "250"))
    assert series_count >= 2 and series_count % 2 == 0
    started = perf_counter()
    generators = {model: SeriesGenerator(seed=1004) for model in (CardModel.A, CardModel.B)}
    serials = set()
    generation_seconds = {model: 0.0 for model in generators}
    validation_seconds = {model: 0.0 for model in generators}
    for series_number in range(1, series_count + 1):
        model = CardModel.A if series_number <= series_count // 2 else CardModel.B
        series_id = f"{series_number:04d}"
        serial_start = (series_number - 1) * 6 + 1
        generation_started = perf_counter()
        series = generators[model].generate(series_id, model, serial_start=serial_start)
        validation_started = perf_counter()
        generation_seconds[model] += validation_started - generation_started
        assert len(series.cards) == 6
        assert sorted(n for card in series.cards for n in card.numbers) == list(range(1, 91))
        assert [card.serial for card in series.cards] == [
            f"{series_id}-{n:06d}" for n in range(serial_start, serial_start + 6)
        ]
        for card in series.cards:
            assert card.model is model
            assert len(card.numbers) == 15
            assert card.serial not in serials
            serials.add(card.serial)
            assert all(sum(cell is not None for cell in row) == 5 for row in card.grid)
            low, high = (1, 2) if model is CardModel.A else (0, 3)
            assert all(low <= count <= high for count in card.column_counts)
        for row in range(3):
            assert len({tuple(cell is not None for cell in card.grid[row]) for card in series.cards}) == 6
        validation_seconds[model] += perf_counter() - validation_started
    assert len(serials) == series_count * 6
    elapsed = perf_counter() - started
    for model in generators:
        print(f"Model {model.value}: generation={generation_seconds[model]:.2f}s, validation={validation_seconds[model]:.2f}s")
    print(f"Generated {len(serials)} cards in {elapsed:.2f}s ({len(serials) / elapsed:.2f} cards/s)")
