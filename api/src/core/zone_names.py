"""The zone names the server accepts (Phase 7, D-01, A9; R1 IN-03), read once from the pinned
`tzdata` wheel's `zones` resource. Pure and import-free beyond the stdlib, so both
`core.config` (the `TEAM_TZ` check at start-up) and `core.timezones` (the one zone rule, which
needs `settings`) use the same set without an import cycle.

The accepted set is the wheel's names that contain a `/` and do not start with `Etc/`, plus
`UTC`: the same on every host (never a scan of the host's zone directory, RESEARCH Pitfall 2).
"""

from __future__ import annotations

from importlib import resources

ACCEPTED: frozenset[str] = frozenset(
    name
    for name in resources.files("tzdata").joinpath("zones").read_text(encoding="ascii").split()
    if "/" in name and not name.startswith("Etc/")
) | {"UTC"}
