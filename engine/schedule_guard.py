"""Weekend and Hesse (Germany) public-holiday guard for daily Video Studio runs."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

BERLIN_TZ = ZoneInfo("Europe/Berlin")


def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm (Meeus/Jones/Butcher) for Easter Sunday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def hesse_non_publishing_holidays(year: int) -> dict[date, str]:
    """Return official Hesse public holidays plus Christmas Eve (24.12) and New Year's Eve (31.12)."""
    easter = easter_sunday(year)
    return {
        date(year, 1, 1): "Neujahr",
        easter - timedelta(days=2): "Karfreitag",
        easter + timedelta(days=1): "Ostermontag",
        date(year, 5, 1): "Tag der Arbeit",
        easter + timedelta(days=39): "Christi Himmelfahrt",
        easter + timedelta(days=50): "Pfingstmontag",
        easter + timedelta(days=60): "Fronleichnam",
        date(year, 10, 3): "Tag der Deutschen Einheit",
        date(year, 12, 24): "Heiligabend",
        date(year, 12, 25): "1. Weihnachtstag",
        date(year, 12, 26): "2. Weihnachtstag",
        date(year, 12, 31): "Silvester",
    }


def skip_reason_for_date(day: date) -> str | None:
    """Return human-readable skip reason if day is a weekend or Hesse holiday, else None."""
    holidays = hesse_non_publishing_holidays(day.year)
    if day in holidays:
        return f"Hesse holiday ({holidays[day]})"
    if day.weekday() == 5:
        return "Weekend (Saturday)"
    if day.weekday() == 6:
        return "Weekend (Sunday)"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exit 0 if today is a publishing workday (Mon-Fri, non-holiday in Hesse), or 10 if skipped."
    )
    parser.add_argument("--date", help="Optional YYYY-MM-DD override for testing")
    args = parser.parse_args(argv)
    if args.date:
        day = date.fromisoformat(args.date)
    else:
        day = datetime.now(BERLIN_TZ).date()
    reason = skip_reason_for_date(day)
    if reason:
        print(f"[schedule-guard] Skipping video run for {day.isoformat()}: {reason}")
        return 10
    print(f"[schedule-guard] Workday OK for {day.isoformat()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
