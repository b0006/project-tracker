---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-10T05:36:59Z
depth: standard
files_reviewed: 18
files_reviewed_list:
  - api/src/api/v1/meetings.py
  - api/src/cli.py
  - api/src/mcp_server/__init__.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/__init__.py
  - api/src/mcp_server/tools/meetings.py
  - api/src/schemas/meeting.py
  - api/src/services/meeting_service.py
  - .env.example
  - CHANGELOG.md
  - CLAUDE.md
  - _docs/MCP-SETUP.md
  - _docs/MIGRATIONS.md
  - deploy/README.md
  - docs/ARCHITECTURE.md
  - docs/adr/0025-meeting-calendar.md
  - docs/adr/README.md
  - ui/src/shared/lib/docAnchor.cases.json
findings:
  critical: 0
  warning: 7
  info: 7
  total: 14
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report (lane: api-meetings + docs)

**Reviewed:** 2026-11-10T05:36:59Z
**Depth:** standard (cross-file where an invariant spans files: `recurrence`, `docs_service`, `calendar_feed_service`, `RsvpControl.tsx`, the MCP argument model)
**Files Reviewed:** 18
**Status:** issues_found

## Summary

I reviewed the Phase 7 diff (`6443ee7d..HEAD`) of the meeting service, its schemas and REST routes, the MCP tool and wiring, the CLI `meetings-doc-note`/seed changes, and the docs that describe them.

What holds up:
- `require_lead(actor)` is the first statement of every lead write in the service: create, update, cancel, set/clear exception, notes and `ensure_docs_pages`.
- D-09 holds on every read path. `visible_clause` is used in list, series, occurrence and MCP. `notes_path` and `doc_path` go through `_visible_paths` → `docs_service.visible_clause`, so a 1:1's lead-only notes path is null for members.
- Services only flush and adapters commit.
- `meeting_changes` is only ever appended.
- MCP calls `_actor(db)` first and wraps title, agenda and call link with `untrusted()`.
- The CLI note command is idempotent on the exact note text.
- The targeted tests pass (`test_mcp.py`, `test_mcp_meetings.py`, `test_meeting_rsvp.py`, `test_meeting_notes.py`, `test_meeting_edits.py`, `test_meetings_visibility.py`: 176 passed).

The defects are about semantics. I confirmed four of them by running probes against the real app (a throwaway test file, deleted afterwards; the working tree is clean):
1. **RSVP reason loss.** An answer sent without a reason deletes the saved one. List rows have no `my_reason`. **The known item is confirmed.**
2. **Cancelled series.** Cancelling a series makes even its already-held occurrences read `cancelled` on REST, the UI and MCP. The ICS feed keeps them confirmed.
3. **Restore into the past.** `DELETE …/exception` can put an occurrence back at a start that has already passed.
4. **"require_lead before the body is validated" is not true for schema-level errors.** A member gets 422 `invalid_input`, not 403.
5. **MCP strict ints.** The `days`/`limit` checks never see the raw value through real MCP. Tests call the Python function directly.
6. **Docs vs code.** Several doc claims do not match the code (`meeting_cancelled` scope, prefs key names, the MCP-SETUP visibility sentence).

Nothing found is Critical: no auth bypass, no D-09 leak, no data-loss path beyond the reason overwrite.

## Warnings

### WR-01 (High): PUT rsvp treats a missing `reason` as "clear it", and list rows cannot send the saved reason, so the reason is silently lost (known item: CONFIRMED)

**File:** `api/src/services/meeting_service.py:1546-1561`, `api/src/api/v1/meetings.py:241-248`, `api/src/schemas/meeting.py:89-98`, `api/src/services/meeting_service.py:102-121` (`OccurrenceView` has no `my_reason`); consumer `ui/src/features/RsvpMeeting/RsvpControl.tsx:101-102,169-191`

**Issue:**

*Server side.*
- `RsvpPut.reason` defaults to `None`, and the handler passes `body.reason`. So a missing key and an explicit `null` cannot be told apart.
- `set_rsvp` then runs `_reason(None)` → `None` and overwrites `row.reason` whenever it differs (`elif row.response != response or row.reason != text`).
- When the response is unchanged, no `rsvp` change row is written (`if old != response`). So a re-sent answer wipes the reason with no trace in `meeting_changes`.

*UI side.*
- `RsvpControl` documents "Maybe re-sends the saved reason, Going drops it" and sends `saved.reason` for Maybe.
- List rows (`GET /meetings`, My work) carry only `my_rsvp`, so `reason` is null there.
- Result: switching Can't (with a reason) → Maybe from a row deletes the reason. The same click in the Drawer keeps it.
- Can't from a row also opens the modal with an empty field (`openCant(saved.reason ?? '')`), so re-sending it clears the reason too.

*Probe result.* PUT `{response: maybe, reason: "may be late"}`, then PUT `{response: maybe}`. The occurrence answer shows `reason: None`, and the list row has no reason key.

*Verdict.* Dropping the reason on a change to Going is a defensible product choice. The current "absent = clear" semantics, combined with rows that lack the reason, is wrong. The reason is the organizer-facing message D-18 asks for, and whether it survives depends on which surface the user clicked.

**Fix:** Make a missing key mean "keep" and an explicit `null`/`""` mean "clear". The UI's Going path then sends `reason: null` explicitly. Optionally also return `my_reason` on rows: the reason is already team-visible through the occurrence detail (D-18), so this leaks nothing.
```python
# api/src/api/v1/meetings.py
reason = body.reason if "reason" in body.model_fields_set else meeting_service.KEEP
# api/src/services/meeting_service.py (set_rsvp)
KEEP = object()
...
text = (row.reason if row is not None else None) if reason is KEEP else _reason(reason)
```
```ts
// RsvpControl.tsx put(): Going → { response, reason: null }; Maybe/Can't without a new reason → { response }
```

### WR-02 (High): A cancelled series marks every occurrence `cancelled`, including the ones held before the cancel (REST, UI and MCP disagree with the ICS feed)

**File:** `api/src/services/meeting_service.py:761` (`status = "cancelled" if meeting.cancelled_at is not None else occ.status`); compare `api/src/services/calendar_feed_service.py:261-266`

**Issue:**
- `_occurrence_view` overrides the status of every occurrence of a cancelled series. A weekly sync that ran on Monday and was cancelled on Wednesday shows Monday's held call as `cancelled` in the Week tab, the Drawer (`get_occurrence`) and the series' rows for the next 7 days.
- The feed's `_cancelled` deliberately keeps "an occurrence that already took place" `CONFIRMED`, and ARCHITECTURE flow 29 step 4 documents that rule. So the same occurrence is "cancelled" in the app and "confirmed" in the calendar app.
- MCP `upcoming_meetings` also drops an in-progress occurrence that started before the cancel.

**Fix:** Use the feed's rule in the read model:
```python
cancelled = meeting.cancelled_at is not None and occ.start >= meeting.cancelled_at
status = "cancelled" if cancelled else occ.status
```

### WR-03 (Medium): `DELETE …/exception` can restore an occurrence to a start that already passed; the equivalent PUT is refused

**File:** `api/src/services/meeting_service.py:1219-1245` (`clear_exception`), against `1148-1150` (`set_exception` refuses `new_start <= at`)

**Issue:**
- `clear_exception` checks only the occurrence's current start (`_current_occurrence`: the moved start), never `occ.original_start`.
- Probe: on Nov 9, move the Thu Nov 12 20:00 MSK occurrence to Sat Nov 14. Then on Fri Nov 13:
  - PUT move back to `2026-11-12T20:00` → 422 `invalid_occurrence_move`.
  - DELETE exception → 200, `start: 2026-11-12T17:00:00Z`, `status: scheduled`.
- The result is a scheduled occurrence in the past that never took place:
  - RSVPs to it are closed (`occurrence_past`).
  - It shows in history and the feed as held.
  - The notify job gets a `restore` row whose target time is already over.
- This also contradicts CLAUDE.md ("never for one already started", and the spirit of D-14).

**Fix:** In `clear_exception`, after `_current_occurrence`, refuse a restore whose original start is not in the future:
```python
if occ.original_start <= at:
    raise ConflictError("occurrence_past", "The original time has passed, so it can't be restored.")
```
(Or `invalid_occurrence_move`, to match the PUT.)

### WR-04 (Medium): "require_lead before the body is validated" does not hold for schema-level errors; a member gets 422, not 403

**File:** `api/src/api/v1/meetings.py:4-7` (docstring: "a member's invalid body … is still 403 `forbidden`"), `api/src/schemas/meeting.py:37-98` (`extra="forbid"`, typed fields, `max_length`); doc claims at `CLAUDE.md:44` and `docs/ARCHITECTURE.md:405` (rule 31)

**Issue:**
- FastAPI validates `MeetingCreate`, `MeetingPatch` and `ExceptionPut` before the handler runs. So a member's request with an unknown key, a non-int `duration_min` or an over-cap string never reaches `require_lead`.
- Probe as a member:
  - `PATCH /meetings/{id} {"revision":1,"bogus":1}` → 422 `invalid_input`.
  - `POST /meetings {"duration_min":"abc"}` → 422 `invalid_input`.
  - `PUT …/exception {"action":"skip","x":1}` → 422 `invalid_input`.
- There is no existence oracle (body checks never touch the DB). But the documented contract is false, and the authz matrix only sends valid bodies, so nothing pins it.
- The Phase 5.4 precedent (`PATCH /team/settings`) takes a raw body precisely to keep `require_lead` first.

**Fix:** Either take the lead write bodies as a raw `dict = Body(...)` and validate them with the Pydantic model inside the service after `require_lead` (the team-settings pattern), or reword the docstring, CLAUDE.md and ARCHITECTURE rule 31 to "before the meeting is looked up or the field rules run (schema shape errors are 422 for everyone)". Add a matrix row with an invalid member body to pin whichever behaviour you choose.

### WR-05 (Medium): MCP `upcoming_meetings` "strict ints" are never strict in production: the SDK coerces `true`, `7.0` and `"7"` before `_strict_int` runs

**File:** `api/src/mcp_server/tools/meetings.py:40-44,84,100-101`; test `api/src/tests/test_mcp_meetings.py:100-117`

**Issue:**
- The tool is declared `days: int = 7, limit: int = 10`. The MCP SDK validates arguments through `fn_metadata.arg_model` (Pydantic, lax), so `type(value) is not int` only ever sees an `int`.
- Verified against the real argument model: `{"days": True}` → `1`, `{"days": 7.0}` → `7`, `{"days": "7"}` → `7`, `{"limit": "3"}` → `3`.
- `test_days_and_limit_are_strict_ints_in_range` passes only because it calls `m.upcoming_meetings(**kwargs)` directly and bypasses `mcp.call_tool`.
- So D-29's "strict ints" and the CLAUDE.md claim are untrue for real clients. For example, `days=true` quietly means one day.

**Fix:** Type the parameters so the raw value reaches the check, as `TicketRefInput` does for tickets (e.g. `days: Annotated[int, Strict()] = 7`, or an `object`-typed input checked in `_strict_int`). Change the test to go through `await m.mcp.call_tool("upcoming_meetings", {...})`.

### WR-06 (Medium): Notes can be created on a cancelled series, contradicting the `meeting_cancelled` contract in CLAUDE.md and D-35

**File:** `api/src/services/meeting_service.py:1663-1665` (comment: "a cancelled series still takes notes"), `1796-1853` (no `_not_cancelled`); claim at `CLAUDE.md:44` ("409 `meeting_cancelled` (any write on a cancelled series but a restore)") and D-35

**Issue:**
- `create_notes` is the one lead write that skips `_not_cancelled`, so `POST …/notes` on a cancelled series writes a Docs page, a `meeting_occurrence_notes` row and a `notes` change row.
- The behaviour may be intended (notes for a call held before the cancel), but the published error contract says otherwise.
- Combined with WR-02, the UI shows such an occurrence as cancelled while it accepts notes.

**Fix:** Pick one rule and make code and docs agree. Either:
- call `_not_cancelled(meeting)` after `_visible_meeting`, or allow notes only when `occ.start < meeting.cancelled_at`; or
- amend CLAUDE.md, ARCHITECTURE and D-35 to "any write but a restore or notes".

### WR-07: Impossible-state guard: `isinstance(..., bool)` checks on `revision` and `duration_min` defend against nothing, and booleans are in fact accepted

**File:** `api/src/services/meeting_service.py:1280` (`_check_meeting_revision`), `284` (`_duration`)
**Category:** necessity
**Issue:**
- The only callers are the REST adapters (`api/src/api/v1/meetings.py:59,136,194`; grep shows no other caller of these writes), and they pass values Pydantic has already validated as `int | None` (`api/src/schemas/meeting.py:48,65,86`).
- In lax mode Pydantic turns `true` into `1` (the same coercion verified for WR-05), so the bool branch can never fire.
- The guard reads as "a boolean revision or duration is refused", but `{"revision": true}` is accepted as revision 1 and `{"duration_min": true}` as one minute (then refused only for range).

**Fix:** Either use `StrictInt` in the schemas (and keep the guard as documentation), or delete the dead `isinstance(..., bool)` branches and say in the schema docstring that the field is lax.

## Info

### IN-01: The schema's loose caps pre-empt the documented field codes

**File:** `api/src/schemas/meeting.py:44-55,98`
**Issue:**
- A title over 500 characters, an agenda over 20,000, a call URL over 2,000 or a reason over 1,000 gets 422 `invalid_input` from Pydantic instead of the contract codes `invalid_meeting_title`, `meeting_too_long` (`field`), `invalid_call_url` and `invalid_rsvp`.
- The UI's `getErrorCode` copy for those codes never shows in these cases.

**Fix:** Drop the `max_length` caps on fields the service already bounds, or raise them well above any request a client could send and document the `invalid_input` fallback.

### IN-02: `orphaned` counts include past history, and the PATCH docstring says a zone change can orphan

**File:** `api/src/services/meeting_service.py:1320-1331`, `api/src/api/v1/meetings.py:131-135`
**Issue:**
- `_orphaned` counts every stored RSVP or exception whose date stops being a series date, months-old answers included. Re-keying an old weekly series can warn "120 answers no longer match" when almost all of them are history.
- The route docstring lists "zone" as a re-key cause. `is_original_date` ignores `tz`, so a zone change never orphans anything.

**Fix:** Count only dates whose original start is after `now`, and remove "zone" from the docstring.

### IN-03: The suffixed notes path is not re-checked against taken paths; a contrived 1:1 username collision ends in a 500

**File:** `api/src/services/meeting_service.py:1712-1715`, `1815-1842`
**Issue:**
- When `meetings/D-one-on-one-olya` is taken, meeting 7 gets `…-olya-7`. That path is not re-checked against `taken`.
- A 1:1 with a user whose slug is `olya-7` (`olya_7`, `olya.7`) may already hold it. The `existing` page is then "linked" a second time, and the UNIQUE `meeting_occurrence_notes.doc_path` raises an IntegrityError (500).
- Without the UNIQUE constraint, two private 1:1s would share one notes page.

**Fix:** Loop on the suffix (`-<id>`, `-<id>-2`, …) until the path is not in `taken`, or include the meeting id whenever the path is taken.

### IN-04: An invalid meeting `tz` answers `field: "timezone"`, but the body field is `tz`

**File:** `api/src/services/meeting_service.py:431-433` (via `core/timezones.normalise_zone`)
**Issue:** The form's field mapping gets `timezone` for the meeting's `tz` input.
**Fix:** Re-raise with `extra={"field": "tz"}` in `_validate_fields`.

### IN-05: Docs claims that do not match the code

**File:**
- `_docs/MCP-SETUP.md:177`: «Вы видите только созвоны всей команды и те, куда вас пригласили». A lead's `upcoming_meetings` lists every meeting (`visible_clause` → `true()` for leads), other people's 1:1s included, with `my_rsvp: null`.
- `CLAUDE.md:44`: "`GET`/`PUT /meetings/prefs` holds the caller's `meeting_remind_24h`, `meeting_remind_15m` and `meeting_15m_quiet_bypass`". Those are the column names; the API keys are `remind_24h`, `remind_15m`, `quiet_bypass` (`PREF_COLUMNS`, `MeetingPrefsPut` with `extra="forbid"`), so a client that sends the documented names gets 422.
- `CHANGELOG.md`: "the next three calls this week". D-17 and the card use the next 7 days.
- `CLAUDE.md:44` and `docs/ARCHITECTURE.md:405`: the "require_lead before the body is validated" claim (see WR-04) and the `meeting_cancelled` scope (see WR-06).

**Fix:** Add "лид видит все созвоны команды" to MCP-SETUP, name the API keys in CLAUDE.md, say "next 7 days" in the CHANGELOG, and align the rest with whatever WR-04 and WR-06 settle.

### IN-06: The meeting title allows newlines and control characters

**File:** `api/src/services/meeting_service.py:251-258`
**Issue:**
- `_title` only trims, unlike `_call_url`, which refuses `C*` categories.
- A title with `\n# …` flows into the notes heading and the backlink (`notes_body`), into Telegram lines and the ICS `SUMMARY` (escaped there), and into MCP (wrapped). It is not exploitable, but it breaks the one-line title assumption.

**Fix:** Refuse `unicodedata.category(ch).startswith("C")` characters in `_title` with `invalid_meeting_title`.

### IN-07: The notes visibility is fixed at creation and the CLI note check is exact-text

**File:** `api/src/services/meeting_service.py:1832`, `1911`
**Issue:**
- Changing a meeting's `kind` to `one_on_one` after notes were created leaves those notes `team`-visible, and the reverse leaves them lead-only.
- `meetings-doc-note` detects the note by its exact text, so a lead who rewords the note gets a second note prepended on the next run.

**Fix:** Document both cases, or on a `kind` change touching `one_on_one` warn in the edit answer. For the CLI, match a stable marker (e.g. the `/meetings` link) instead of the whole sentence.

---

_Reviewed: 2026-11-10T05:36:59Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
