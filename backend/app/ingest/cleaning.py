"""Pure functions that turn the messy hospital CSV values into clean data.

Everything here is deliberately side-effect free so it can be unit tested in
isolation. The decisions encoded here are explained in DECISIONS.md.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# Dates earlier than this are treated as sentinels/garbage (e.g. 01/01/1900,
# 1999-01-01) rather than real values. All genuine data in this domain is
# recent, so anything before 2000 is noise.
_MIN_REAL_YEAR = 2000

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%Y/%m/%d")
_DATETIME_FORMATS = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S")


def normalize_claim_number(raw: str | None) -> str:
    """Collapse the different ways the same claim number is written.

    ' 001895285' and '1895285' are the same claim; '437517A' and '437517a'
    are the same claim. We trim, upper-case and strip leading zeros so all of
    these collapse to one identity.
    """
    if raw is None:
        return ""
    s = raw.strip().upper()
    stripped = s.lstrip("0")
    return stripped if stripped else s  # keep "0" rather than empty string


def normalize_reference(raw: str | None) -> str:
    """Payment reference is the dedup key: trim + upper-case."""
    if raw is None:
        return ""
    return raw.strip().upper()


def normalize_payer(raw: str | None) -> tuple[str, str]:
    """Return (grouping_key, display_name) for a payer.

    Dirty inputs like 'Pioneer Mutual Health ' (trailing space) and
    'BLUEBONNET EMPLOYEE HEALTH' (all caps) must group with their clean
    siblings, so the key folds case and whitespace. An empty payer becomes a
    clearly-labelled 'Unknown payer' bucket.
    """
    if raw is None or not raw.strip():
        return ("", "Unknown payer")
    collapsed = " ".join(raw.split())
    key = collapsed.lower()
    # Title-case only when the source is shouting; otherwise keep as-is so we
    # don't mangle intentional casing.
    display = collapsed.title() if collapsed.isupper() else collapsed
    return (key, display)


def parse_money(raw: str | None) -> Decimal | None:
    """Parse '$27,118.42', '27118.42', '' -> Decimal or None."""
    if raw is None:
        return None
    s = raw.strip().replace("$", "").replace(",", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_date(raw: str | None) -> tuple[date | None, str | None]:
    """Parse a date in any of the formats the hospitals use.

    Returns (value, issue). `issue` is a human-readable string when the value
    was blank or a sentinel, so the importer can report it.
    """
    if raw is None or not raw.strip():
        return (None, None)
    s = raw.strip()
    parsed: date | None = None
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(s, fmt).date()
            break
        except ValueError:
            continue
    if parsed is None:
        # Maybe it's a datetime string in a date column.
        dt = parse_datetime(s)
        parsed = dt.date() if dt else None
    if parsed is None:
        return (None, f"unrecognized date {s!r}")
    if parsed.year < _MIN_REAL_YEAR:
        return (None, f"sentinel date {s!r}")
    return (parsed, None)


def parse_datetime(raw: str | None) -> datetime | None:
    """Parse an ISO-ish timestamp like '2026-09-18T12:43'."""
    if raw is None or not raw.strip():
        return None
    s = raw.strip()
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    # Last resort: date only.
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None
