---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-10T12:00:00Z
depth: deep
round: 4 (R3 fix commits 83d335ca..4db197bb, api + ui)
status: in_progress
---

# Phase 7: Code Review Report, Round 4 (in progress)

Draft written early so an interruption loses nothing. Final findings follow.

## Provisional findings

- Info: server `str.strip()` and client `String.prototype.trim()` disagree at the ends of a title
  (U+001C..U+001F and U+0085 are stripped by the server, refused by the client; U+FEFF is
  trimmed by the client, refused by the server over REST).
- Info: restore of a skipped move refused as `collision` toasts "Pick a different time." on a
  button that takes no time; no UI test.
- Info: `exception_rules` runs outside the per-meeting savepoints (meeting_notify and the
  Telegram re-check), so one malformed exception row fails every meeting (pre-existing).
- Info: the >=2-meetings rule makes the systemic-fault signal rarely fire for a small team.
- Info: the 0020 CHECK now admits a skip with `duration_min` and no `start_local`.
- Info: IN-05's ref is updated in a passive effect; a refetch read before the commit can still
  flip a switch back.
