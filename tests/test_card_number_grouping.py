import pytest

from app.database.series_repository import SQLiteSeriesRepository


@pytest.mark.parametrize('value', ['2455', '2.455', '2,455', '2 455', '0001-002455'])
def test_card_number_formats(value):
    assert SQLiteSeriesRepository._card_number(value) == 2455


@pytest.mark.parametrize('value', ['2.45', '2,,455', '0.000'])
def test_invalid_grouped_card_numbers(value):
    with pytest.raises(KeyError):
        SQLiteSeriesRepository._card_number(value)
