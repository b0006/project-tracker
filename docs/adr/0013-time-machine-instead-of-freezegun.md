---
id: 0013
title: time-machine instead of freezegun for test time
status: accepted
date: 2026-11-07
deciders: Andrew (lead), Claude
---

## Context
- The pattern library (`docs/pattern-library/backend-and-infra.md` §7.1) says "Time: freezegun".
- Phase 2 adds weekly cycles whose boundaries are Monday 00:00 in `TEAM_TZ` (Europe/Moscow). The lazy close, carry-over and the 2026-W53 → 2027-W01 rollover must be tested at exact instants (D-11), through async SQLAlchemy sessions on aiosqlite.
- Supply-chain rule: exact pins, nothing younger than ~14 days at lock time.

## Options considered
1. **freezegun:** the pattern-library default. It replaces `datetime` by walking loaded modules, so references bound before the freeze (`from datetime import datetime` in a C extension, a default argument) can escape it. It also freezes `time.monotonic` unless told not to, which stalls asyncio timers.
2. **time-machine:** patches the clock at the C level, so every reference sees the travelled time. Since 3.0 it does not mock `time.monotonic`, so the asyncio loop and aiosqlite's worker thread keep running.
3. **Monkeypatching `datetime` by hand, or a `now=` argument everywhere:** no dependency, but each call site needs a seam, and code that calls `datetime.now(UTC)` deep inside SQLAlchemy defaults is not covered.

## Decision
Option 2: `time-machine==3.5.1`, in the `dev` extra; application code never imports it. Tests use `time_machine.travel(datetime(..., tzinfo=UTC), tick=False)` with aware UTC destinations. Services also take an explicit `now=` where it keeps a test simple, so time-machine is the safety net, not the only seam.

## Consequences
**Easier:**
- Boundary tests (Sunday 20:59:59Z vs 21:00:00Z, W53) read like the spec, and the async stack is unaffected.

**Harder:**
- One more dev dependency to keep pinned. A JWT minted outside a travel block is wrong inside it (12 h expiry, `iat` in the future), so REST tests log in inside the travel block (Pitfall 8).

**Revisit when:** time-machine stops publishing wheels for the CI Python, or the pattern library changes its default.

## Follow-ups
- Pattern library §7.1 could name time-machine for async projects; that is the owner's call.
