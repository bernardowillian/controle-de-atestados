from datetime import date
import pytest
from app.services.dates import count_days, end_date, expected_return

def test_single_day():
    start = date(2026, 12, 14)
    assert end_date(start, 1) == start
    assert count_days(start, start) == 1

def test_cross_year():
    start = date(2026, 12, 30)
    end = end_date(start, 5)
    assert end == date(2027, 1, 3)
    assert expected_return(end) == date(2027, 1, 4)
    assert count_days(start, end) == 5

def test_leap_year():
    assert end_date(date(2028, 2, 28), 2) == date(2028, 2, 29)

@pytest.mark.parametrize("days", [0, -1, 1.5, True])
def test_invalid_days(days):
    with pytest.raises(ValueError):
        end_date(date(2026, 12, 14), days)

def test_inverted_dates():
    with pytest.raises(ValueError):
        count_days(date(2026, 12, 15), date(2026, 12, 14))
