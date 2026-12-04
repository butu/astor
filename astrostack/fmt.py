"""Display formats that should be the same everywhere (“date format uniform across the whole app”)."""
from __future__ import annotations

import datetime


def dm(night: str | None, year: bool | None = None) -> str:
    """Date of a night: DD.MM. – with year (DD.MM.YYYY) when it is not the current year.
    ``year`` forces (True) or suppresses (False) the year."""
    n = str(night or "")
    if len(n) < 10 or n[4] != "-" or n[7] != "-":
        return "?"
    if year is None:
        year = n[:4] != str(datetime.date.today().year)
    return "%s.%s.%s" % (n[8:10], n[5:7], n[:4] if year else "")


def dmy(night: str | None) -> str:
    """Date always with year: DD.MM.YYYY."""
    return dm(night, year=True)
