from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest
from app.services.billing import calculate_bill, validate_rules


def rule(start, end, period, price, fee):
    return dict(start_minute=start, end_minute=end, period_type=period,
                elec_price=D(price), service_fee=D(fee))


RULES = [rule(0, 480, "VALLEY", ".40", ".20"), rule(480, 1440, "FLAT", ".80", ".30")]
START = datetime(2026, 1, 1, 23)


def test_midnight():
    total, details = calculate_bill(START, START + timedelta(hours=2), D("20"), RULES)
    assert total == D("17.00")
    assert [r["subtotal"] for r in details] == [D("11"), D("6")]
    assert details[0]["segment_end"] == details[1]["segment_start"] == datetime(2026, 1, 2)


@pytest.mark.parametrize("energy", ["0", ".001", ".111", "999.999"])
def test_multiday_conservation(energy):
    total, details = calculate_bill(START, START + timedelta(days=3, seconds=31), D(energy), RULES)
    assert sum(r["kwh"] for r in details) == D(energy)
    assert sum(r["subtotal"] for r in details) == total
    assert all(r["kwh"] >= 0 and r["subtotal"] >= 0 for r in details)


@pytest.mark.parametrize("minute", [479, 481])
def test_gaps_and_overlaps(minute):
    with pytest.raises(ValueError):
        validate_rules([RULES[0], dict(RULES[1], start_minute=minute)])


def test_exact_boundary():
    total, details = calculate_bill(START, START + timedelta(hours=1), D("1"), RULES)
    assert len(details) == 1 and total == D("1.10")


def test_empty_interval():
    with pytest.raises(ValueError):
        calculate_bill(START, START, D("0"), RULES)
