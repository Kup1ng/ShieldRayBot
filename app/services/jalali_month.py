"""The Jalali (Solar Hijri) month in Asia/Tehran: its key and its UTC bounds.

Shop discount levels count purchases per Jalali month as the Owner sees it in Tehran, so a
month starts at 00:00 Tehran time on the 1st, not at UTC midnight.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.services.daily_report import gregorian_to_jalali

TEHRAN = ZoneInfo("Asia/Tehran")
MONTHS_PER_YEAR = 12


def _is_gregorian_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _gregorian_from_day_number(days: int) -> tuple[int, int, int]:
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    month_days = [31, 29 if _is_gregorian_leap(gy) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gd > month_days[gm]:
        gd -= month_days[gm]
        gm += 1
    return gy, gm + 1, gd


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> tuple[int, int, int]:
    """Convert Jalali Y/M/D to Gregorian Y/M/D; the inverse of ``gregorian_to_jalali``."""
    if not 1 <= jm <= MONTHS_PER_YEAR or not 1 <= jd <= 31:
        raise ValueError("تاریخ شمسی نامعتبر است")
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    return _gregorian_from_day_number(days)


def jalali_year_month(now: datetime) -> tuple[int, int]:
    """Jalali ``(year, month)`` of ``now`` in Tehran; ``now`` must be timezone-aware."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(TEHRAN)
    jy, jm, _ = gregorian_to_jalali(local.year, local.month, local.day)
    return jy, jm


def month_key(now: datetime) -> str:
    """``"1405-08"`` for any moment of Aban 1405 in Tehran."""
    jy, jm = jalali_year_month(now)
    return f"{jy:04d}-{jm:02d}"


def _tehran_midnight_utc(jy: int, jm: int) -> datetime:
    gy, gm, gd = jalali_to_gregorian(jy, jm, 1)
    return datetime(gy, gm, gd, tzinfo=TEHRAN).astimezone(timezone.utc)


def jalali_month_bounds(now: datetime) -> tuple[datetime, datetime]:
    """UTC half-open window ``[start, end)`` of the Tehran Jalali month that holds ``now``."""
    jy, jm = jalali_year_month(now)
    next_jy, next_jm = (jy + 1, 1) if jm == MONTHS_PER_YEAR else (jy, jm + 1)
    return _tehran_midnight_utc(jy, jm), _tehran_midnight_utc(next_jy, next_jm)


def current_month_key() -> str:
    return month_key(datetime.now(timezone.utc))

