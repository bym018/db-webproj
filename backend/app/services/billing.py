"""Time-of-use billing in station-local civil time, at second resolution."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
MILLI = Decimal("0.001")


def validate_rules(rules):
    ordered = sorted(rules, key=lambda rule: rule["start_minute"])
    cursor = 0
    for rule in ordered:
        start, end = rule["start_minute"], rule["end_minute"]
        if type(start) is not int or type(end) is not int or not cursor == start < end <= 1440:
            raise ValueError("电价时段须连续覆盖全天")
        if rule["period_type"] not in {"PEAK", "FLAT", "VALLEY"}:
            raise ValueError("无效电价类型")
        for field in ("elec_price", "service_fee"):
            value = rule[field]
            if isinstance(value, float):
                raise ValueError("费率需使用十进制定点数")
            rate = Decimal(value)
            if not rate.is_finite() or not 0 <= rate < 100 or rate != rate.quantize(Decimal("0.0001")):
                raise ValueError("费率应为非负数，最多四位小数且小于100")
        cursor = end
    if cursor != 1440:
        raise ValueError("电价时段须连续覆盖全天")
    return ordered


def calculate_bill(start: datetime, end: datetime, total_kwh: Decimal, rules):
    rules = validate_rules(rules)
    if end <= start or start.microsecond or end.microsecond:
        raise ValueError("充电区间须为正整数秒")
    if not isinstance(total_kwh, Decimal) or not total_kwh.is_finite() or total_kwh < 0:
        raise ValueError("无效电量")
    total_kwh = total_kwh.quantize(MILLI, rounding=ROUND_HALF_UP)
    duration = (end - start) // timedelta(seconds=1)
    day = start.replace(hour=0, minute=0, second=0)
    details = []
    weighted_rate_seconds = assigned_cost = assigned_kwh = Decimal(0)
    while day < end:
        for rule in rules:
            a = max(start, day + timedelta(minutes=rule["start_minute"]))
            b = min(end, day + timedelta(minutes=rule["end_minute"]))
            if a >= b:
                continue
            elapsed = (b - start) // timedelta(seconds=1)
            # Round cumulative allocations so tiny segments cannot consume
            # more than the entire order before the final segment.
            cumulative = (total_kwh * elapsed / duration).quantize(MILLI, rounding=ROUND_HALF_UP)
            energy = cumulative - assigned_kwh
            price, fee = Decimal(rule["elec_price"]), Decimal(rule["service_fee"])
            weighted_rate_seconds += ((b - a) // timedelta(seconds=1)) * (price + fee)
            rounded = (total_kwh * weighted_rate_seconds / duration).quantize(CENT, rounding=ROUND_HALF_UP)
            details.append(dict(period_type=rule["period_type"], segment_start=a, segment_end=b,
                                kwh=energy, unit_price=price, service_fee=fee, subtotal=rounded-assigned_cost))
            assigned_cost, assigned_kwh = rounded, cumulative
        day += timedelta(days=1)
    return assigned_cost, details
