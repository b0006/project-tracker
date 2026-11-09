"""The one time-zone rule (Phase 7, D-01, D-02, A9): which IANA names a user (or a meeting) may
carry, what the `users.timezone` column stores and what every read returns. Pure: no I/O beyond
the one import-time read of the `tzdata` wheel's `zones` resource, and no service import.

`ACCEPTED` is built from the wheel's `zones` file, never from a scan of the host's zone directory:
that differs between macOS, CI and the Debian image, and in the image it includes `localtime` and
`Factory` (RESEARCH Pitfall 2). The accepted set is the wheel's names that contain a `/` and do
not start with `Etc/`, plus `UTC`, the same on every host. It covers every name a Chrome-class `Intl.supportedValuesOf('timeZone')` offers (CLDR legacy
spellings such as `Europe/Kiev`) and the IANA primary spellings (`Europe/Kyiv`); both are stored
as sent, never canonicalised (the browser would not recognise its own name back).

Never call `ZoneInfo` on a value before the membership check: a user-chosen name must not decide
which file is read.

A stored NULL means "the team default" (`settings.TEAM_TZ`): `stored` maps the team zone itself
to NULL, so a later `TEAM_TZ` change moves every default user with it. `effective` gives every
read a non-null zone and whether it is the default; a stored name that later leaves `ACCEPTED`
(a tzdata update) reads as the default.
"""

from __future__ import annotations

from importlib import resources

from .config import settings
from .errors import UnprocessableError

MAX_ZONE_LEN = 64

ACCEPTED: frozenset[str] = frozenset(
    name
    for name in resources.files("tzdata").joinpath("zones").read_text(encoding="ascii").split()
    if "/" in name and not name.startswith("Etc/")
) | {"UTC"}

_DETAIL = "Pick a time zone from the list."


def _invalid() -> UnprocessableError:
    # The detail never echoes the value (it may be anything the client sent).
    return UnprocessableError("invalid_timezone", _DETAIL, extra={"field": "timezone"})


def normalise_zone(value: object) -> str:
    """A name in `ACCEPTED`, exact and case-sensitive with no strip; else 422 `invalid_timezone`
    (extra `field: "timezone"`). Only `str` is accepted; the ASCII and length checks run before
    the membership check."""
    if not isinstance(value, str) or not value.isascii():
        raise _invalid()
    if not 0 < len(value) <= MAX_ZONE_LEN or value not in ACCEPTED:
        raise _invalid()
    return value


def stored(value: str | None) -> str | None:
    """What `users.timezone` keeps for a written value: None (reset) stays None, the team zone
    becomes None (back to the default), anything else must pass `normalise_zone`."""
    if value is None:
        return None
    zone = normalise_zone(value)
    return None if zone == settings.TEAM_TZ else zone


def effective(column: str | None) -> tuple[str, bool]:
    """`(zone, is_default)` for every read of a stored column: the team zone when the column is
    NULL or holds a name no longer in `ACCEPTED`."""
    if column is None or column not in ACCEPTED:
        return settings.TEAM_TZ, True
    return column, False


def zone_names() -> list[str]:
    """Every accepted name, sorted (the server's picker list)."""
    return sorted(ACCEPTED)
