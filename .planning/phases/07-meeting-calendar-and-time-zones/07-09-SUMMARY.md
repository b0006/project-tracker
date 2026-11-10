---
phase: 07-meeting-calendar-and-time-zones
plan: 09
subsystem: api
tags: [fastapi, sqlalchemy, meetings, docs, notes, cli, typer, openapi, rtk-query]

requires:
  - phase: 07-08
    provides: "the D-09 sweep file (test_meetings_visibility.py, the `hidden` fixture), _record, _visible_meeting"
  - phase: 07-06
    provides: "meeting_occurrence_notes table, meeting_changes kind notes in its CHECK, _shown_path through docs_service.visible_clause"
provides:
  - "meeting_service.create_notes / notes_path_for / notes_body + NotesView, TEMPLATE_PATH, KIND_SLUG, NOTES_ROOT"
  - "meeting_service.ensure_docs_pages + DocsSetupResult, DOCS_NOTE, TEMPLATE_BODY, TEMPLATE_TITLE, SCHEDULE_PATH, SCHEDULE_MISSING"
  - "POST /meetings/{meeting_id}/occurrences/{occurrence_date}/notes -> NotesResult {notes_path, created} (useCreateMeetingNotesMutation)"
  - "CLI meetings-doc-note --as <lead>; seed creates meetings and meetings/template"
  - "meeting_changes kind notes written, payload {doc_path, created}"
affects: [07-15, 07-18, 07-20]

actuals:
  tokens: 11600
  tasks: 3
  commits: 4

plan_head_before: 4c59838be3edf9bac160ebfc62165bc7276cdefb
plan_head_after: 0f6474d723ed84ff2f8da3d9280ba6b29b1f111a
commits: 4

tech-stack:
  added: []
  patterns:
    - "Notes write order: require_lead -> the CLI refused (422 invalid_input) -> load (404) -> date strict + a series date (422 unknown_occurrence; cancelled allowed) -> the occurrence's link (answered as is) -> path -> a page at the path is linked, never written -> template (409 notes_template_missing) -> docs_service.create_page + link row + one notes change row -> flush"
    - "Idempotency by lookup, never by catching doc_path_taken (RESEARCH Q6)"
    - "A CLI refusal that must print as a plain sentence is a CommandRefusedError the command echoes to stderr and exits 1 on"

key-files:
  created:
    - api/src/tests/test_meeting_notes.py
  modified:
    - api/src/services/meeting_service.py
    - api/src/schemas/meeting.py
    - api/src/api/v1/meetings.py
    - api/src/cli.py
    - api/src/tests/test_authz_matrix.py
    - api/src/tests/test_meetings_visibility.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Path rule (A2): meetings/<YYYY-MM-DD>-<kind slug>, one_on_one -> one-on-one; a 1:1 adds its listed attendees' usernames except the organizer's (system users excluded), sorted case-insensitively, lowercased, [^a-z0-9]+ -> '-', trimmed, empties dropped. Cut to 200 with any trailing '-' trimmed"
  - "The -<meeting_id> collision suffix applies when the path is already linked in meeting_occurrence_notes (any occurrence of that date, found with one prefix query). The base is cut to 200 minus the suffix length, so the suffix always survives the cut"
  - "A Docs page already at the path that no occurrence links is linked with created false and left untouched, whatever its visibility (the lead sees every page)"
  - "Any series date takes notes, a skipped one included (the lead sees skipped occurrences); no past check; a cancelled series is allowed (D-19)"
  - "The backlink label escapes \\, [ and ] so a title with brackets keeps the first line a link"
  - "The heading: the template's first line starting with '# ' becomes '# {title} · {date}'; with none, the heading is prepended. The page title is '{title} · {date}' cut to docs_service.TITLE_MAX"
  - "The CLI actor (SYSTEM) cannot create notes (422 invalid_input): meeting_occurrence_notes.created_by is NOT NULL and names the lead"
  - "ensure_docs_pages: the meetings page is read through docs_service.get_page. When it is missing and create_schedule_page is off, it raises 404 not_found with SCHEDULE_MISSING before anything else is touched. The note is prepended only when the body does not already contain it (anywhere). The template is created only when no page holds meetings/template (any visibility, archived included)"
  - "The seed's meetings page body is '# Созвоны' then the note; the template title is «Шаблон заметок созвона». The seed calls ensure_docs_pages before the ticket seed's early return, so it runs on every seed"

patterns-established:
  - "Notes pages only through docs_service.create_page (version 1, attributed); the «Созвоны» note only through docs_service.save_page with the loaded revision"

requirements-completed: [CAL-03]

coverage:
  - id: D1
    description: "A lead's POST on 2026-11-12 of a team sync -> {notes_path meetings/2026-11-12-sync, created true}; the page is version 1 by the lead, team, title 'Thursday sync · 2026-11-12', first line the /meetings?occ={id}:2026-11-12 backlink, then the replaced heading; a member's occurrence GET carries the notes_path"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_tracer_lead_creates_notes_and_both_link"
        status: pass
    human_judgment: false
  - id: D2
    description: "Idempotent: a second press -> created false, one version, one link row, one change row; a hand-made page at meetings/2026-11-19-sync is linked (created false), body/title/version unchanged, one change row {created false}"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_second_press_answers_the_same_page_and_changes_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_page_already_at_the_path_is_linked_not_overwritten"
        status: pass
    human_judgment: false
  - id: D3
    description: "Refusals: no template -> 409 notes_template_missing with nothing written; a member -> 403 forbidden before any lookup (existing, missing, malformed); a lead on 999999 -> 404; a non-series, malformed, impossible or pre-series date -> 422 unknown_occurrence; a cancelled series -> 200"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_no_template_is_notes_template_missing_and_writes_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_member_is_refused_before_any_lookup"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_only_a_date_of_the_series_takes_notes"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_cancelled_series_still_takes_notes"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_missing_row_is_404_for_a_lead_and_403_for_a_member"
        status: pass
    human_judgment: false
  - id: D4
    description: "1:1s (A2, A3, A20): andrew + Olya.K_2 -> meetings/2026-11-12-one-on-one-olya-k-2, visibility lead; the attendees (Olya, bob) get notes_path null and 404 on the page, the lead sees the path; a second sync on the date gets -<id>; seven 32-character usernames are cut to <= 200, valid, no trailing '-'; the suffix survives the cut; the slug rule table"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_1_1_notes_name_the_attendee_and_stay_the_leads"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_two_meetings_on_one_date_get_two_pages"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_long_1_1_path_is_cut_to_a_valid_path"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_meeting_notes.py#test_the_collision_suffix_survives_the_cut"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_meeting_notes.py#test_the_path_rule"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_meeting_notes.py#test_a_cut_never_leaves_a_trailing_dash"
        status: pass
    human_judgment: false
  - id: D5
    description: "D-09 sweep: the 1:1's lead-only notes_path is null for bob (the attendee) on the list, the occurrence and the series' next occurrences; the page answers bob and alice exactly like a missing page; the lead sees the path; a member's notes POST on the hidden 1:1 answers exactly like one on a missing id (403)"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py#test_a_lead_only_notes_path_is_null_for_every_non_lead"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py#test_a_member_creating_notes_on_the_hidden_meeting_learns_nothing"
        status: pass
    human_judgment: false
  - id: D6
    description: "meetings-doc-note: adds the D-31 note as version 2 by the lead and creates meetings/template (team, by the lead, Russian headings); a second run prints 'already present' / 'already exists' and adds nothing; a note the lead moved and an existing template are left alone; a missing meetings page exits 1 with the plain sentence and creates nothing; mira (member) forbidden, github system_user, nobody not_found, all exit 1; ensure_docs_pages refuses a member before the lookup"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_the_command_adds_the_note_and_the_template_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_the_command_keeps_a_note_the_lead_moved_and_an_existing_template"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_a_missing_schedule_page_creates_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_the_service_refuses_a_member"
        status: pass
      - kind: e2e
        ref: "api/src/tests/test_meeting_notes.py#test_the_command_refuses_plainly"
        status: pass
    human_judgment: false
  - id: D7
    description: "The seed (twice) leaves meetings (with the note) and meetings/template at version 1; Create notes then works from the seeded template; meetings-doc-note after the seed changes nothing"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notes.py#test_the_seed_pages_make_create_notes_work"
        status: pass
      - kind: e2e
        ref: "api/src/tests/test_meeting_notes.py#test_the_command_after_the_seed_changes_nothing"
        status: pass
    human_judgment: false

duration: 75min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 09: Meeting notes in Docs and the «Созвоны» note Summary

**A lead presses Create notes on any occurrence and gets one Docs page built from `meetings/template`, at `meetings/<date>-<kind>`. The page's first line links back to `/meetings?occ=<id>:<date>`, and the occurrence's `notes_path` points at the page. Pressing again, or finding a page already at the path, only links (`created: false`) and never overwrites. A 1:1's notes are lead-only and their path is null for everyone else. The new command `meetings-doc-note --as <lead>` adds the Russian pointer note to the production «Созвоны» page and creates the template when it is missing. The dev seed creates both pages.**

## Performance

- **Duration:** about 75 min. About 35 min of that was two full api suite runs and two full UI runs.
- **Started:** 2026-11-10T00:04Z
- **Completed:** 2026-11-10T01:20Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 1 created, 8 modified

## Accomplishments

- **`create_notes` (D-19, A2, A3, A20):**
  - Checks run in the Pattern 3 order (see `tech-stack.patterns`).
  - Idempotency comes from looking up the link row first and then `DocPage.path`. It never relies on catching `doc_path_taken`.
  - Pages are written only through `docs_service.create_page` (version 1, attributed to the lead). `docs_service` is imported inside the functions that need it.
  - Every created or linked page writes one `notes` change row `{doc_path, created}`. Nothing notifies.
- **`notes_path_for`** is a pure function of the meeting, the date, the usernames and the taken set, and always ends in `docs_service.check_team_path`. **`notes_body`** builds the backlink and the heading.
- **Route (tag `meetings`):** `POST /meetings/{meeting_id}/occurrences/{occurrence_date}/notes` answers `NotesResult`. New hook: `useCreateMeetingNotesMutation`.
- **`ensure_docs_pages` (D-31, A15):**
  - The note is prepended with `save_page(revision=page.revision)` only when it is absent.
  - The template (`# Встреча`, then `## Повестка`, `## Решения`, `## Задачи`, each with an empty bullet) is created when no page holds the path.
  - A missing `meetings` page is refused, unless the call is the seed.
- **CLI:**
  - `meetings-doc-note --as <lead>` resolves the user the `import-tz` way (`exclude_system=False`, so the system user gets `system_user`, a non-lead gets `forbidden`, an unknown name gets `not_found`).
  - It prints one line per outcome and commits.
  - A missing page prints the plain sentence on stderr and exits 1.
  - `seed` calls `ensure_docs_pages(actor=SYSTEM, create_schedule_page=True)`.
- **Tests:**
  - `test_meeting_notes.py`: 25 functions, 31 cases.
  - `test_meetings_visibility.py`: 2 new functions.
  - One new authz by-id row.

## Task Commits

1. **Task 1 (tracer): the lead creates notes and both link:** `61a9011d` (feat)
2. **Task 2 (TDD): idempotency, 1:1 privacy, the path rule:** `c17b83f0` (test; no GREEN change needed, see TDD Gate Compliance)
3. **Task 3 (TDD): `meetings-doc-note` and the seed pages:** RED `307489eb` (test), GREEN `0f6474d7` (feat)

## TDD Gate Compliance

- **Task 1 (tracer gate):**
  - After the commit I re-ran its `<verify>`:
    - the targeted test passed;
    - the full api suite passed (5086 passed, 3 deselected);
    - ruff was clean;
    - the export and codegen left no diff, `useCreateMeetingNotesMutation` was present and the UI build passed.
  - I logged "Tracer verified end-to-end — expanding" and only then started Task 2.
- **Task 2:**
  - All new cases passed on their first run, because Task 1's action already specified the whole `create_notes` (path rule, idempotency, visibility).
  - I did not fake RED. I proved the tests bite with 18 mutants instead. Each mutant was applied to `meeting_service.py`, and the file was restored from a scratchpad copy, never with git; `filecmp` confirmed it was byte-identical afterwards.
  - All 18 were killed:

  | Mutant | Result |
  |---|---|
  | no idempotent early return | killed |
  | existing page not looked up (always create) | killed |
  | 1:1 notes team visibility | killed |
  | kind slug keeps the underscore | killed |
  | no collision suffix | killed |
  | names sorted case-sensitively | killed |
  | organizer named in the path | killed |
  | no change row on a link | killed |
  | no `require_lead` | killed |
  | suffix cut away by the 200 cut | killed |
  | template 404 not mapped | killed |
  | trailing `-` kept after the cut | killed |
  | heading prepended, never replaced | killed |
  | every `# ` line replaced | killed |
  | brackets not escaped in the backlink | killed |
  | a non-series date accepted | killed |
  | a cancelled series refused | killed |
  | taken paths of the date ignored | killed |

- **Task 3:**
  - RED `307489eb` comes before GREEN `0f6474d7`.
  - Record: `api/.pytest_cache/red/07-09-t3.json` (report `07-09-t3.xml`, console `07-09-t3.console`; gitignored, kept locally).
  - Target: `test_the_command_refuses_plainly`.
  - The checker returned `RED_EVIDENCE_OK` / `target_test_failed` (31 tests: 7 failed, 24 passed).
  - **semanticAssessment:** the target failed on `assert r.returncode == 1` with exit 2: typer had no `meetings-doc-note` command, which is the intended reason. The other six failures were the same missing feature: `AttributeError` on `cli._meetings_doc_note`, `cli.CommandRefused` and `meeting_service.ensure_docs_pages`, and the seed creating no Docs pages. Every failure was inside a test body; none was a collection, import or fixture fault.
  - GREEN mutants (10) were applied to `meeting_service.py` and `cli.py` and restored byte-identical. The first run had one survivor, "no `require_lead`": `save_page` refused the member anyway. I strengthened `test_the_service_refuses_a_member` with a member call before any page exists. After that, all 10 were killed: note re-added every run, template always created, missing page created without the flag, no `require_lead`, note appended instead of prepended, template lead-only, command acting as SYSTEM, seed skipping the pages, system user not refused, missing page printed as a coded error.
  - The class was renamed `CommandRefusedError` in GREEN because of ruff N818.
- **REFACTOR:** nothing needed a separate commit.

## Files Created/Modified

- `api/src/services/meeting_service.py`:
  - the Notes section (`TEMPLATE_PATH`, `NOTES_ROOT`, `KIND_SLUG`, `NotesView`, `_slug`, `_cut`, `notes_path_for`, `_note_row`, `_notes_usernames`, `_taken_paths`, `_link_text`, `notes_body`, `create_notes`);
  - the «Созвоны» section (`SCHEDULE_PATH`, `SCHEDULE_TITLE`, `DOCS_NOTE`, `TEMPLATE_TITLE`, `TEMPLATE_BODY`, `SCHEDULE_MISSING`, `DocsSetupResult`, `ensure_docs_pages`);
  - `doc_outline` added to the `core` import.
- `api/src/schemas/meeting.py`: `NotesResult`, `notes_out`.
- `api/src/api/v1/meetings.py`: `create_meeting_notes`, plus a docstring line.
- `api/src/cli.py`: the module docstring, `CommandRefusedError`, `_meetings_doc_note`, the `meetings-doc-note` command, and the seed call.
- Tests:
  - `api/src/tests/test_meeting_notes.py` (new);
  - `api/src/tests/test_meetings_visibility.py` (two notes cases and a docstring update);
  - `api/src/tests/test_authz_matrix.py` (the by-id notes row).
- `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`: regenerated.

## Decisions Made

See `key-decisions` in the frontmatter. The ones later plans depend on:
- the path rule and the `-<id>` suffix;
- `created: false` for both the repeat and the link of an existing page;
- skipped occurrences take notes;
- the CLI's plain-sentence refusal.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The collision suffix could be lost in the 200-character cut**
- **Found during:** Task 1
- **Issue:** The plan's order (append `-<id>`, then cut to `PATH_MAX`) drops the suffix on a long 1:1 path, so two occurrences would collide on the unique `doc_path`.
- **Fix:** The base is cut to `PATH_MAX - len(suffix)` before the suffix is appended. The test is `test_the_collision_suffix_survives_the_cut`, and the "suffix cut away" mutant is killed.
- **Commit:** `61a9011d`

**2. [Rule 2 - Correctness] The CLI actor cannot create notes**
- **Issue:** `meeting_occurrence_notes.created_by` is NOT NULL. A `SystemActor` would cause an IntegrityError, which is a 500.
- **Fix:** `create_notes` refuses the actor with 422 `invalid_input` right after `require_lead`. No route or tool passes SYSTEM today.
- **Commit:** `61a9011d`

**3. [Rule 2 - Correctness] The backlink label is escaped**
- **Issue:** A title with `[`/`]` would break the first-line link that D-19 relies on.
- **Fix:** `\`, `[` and `]` are escaped in the label.
- **Commit:** `61a9011d`

**4. [Plan clarity] The CLI tests are in-process plus subprocess, not a CliRunner**
- **Issue:** The plan says "test_cli.py (CliRunner style)", but test_cli.py runs `python -m src.cli` as a subprocess on a migrated temp file DB.
- **Fix:** The outcome lines and versions are tested in-process through `cli._meetings_doc_note` (the `test_lead_login_link` precedent). The exit codes, the plain message and the seed are tested by subprocess, reusing `test_cli._cli` / `_run`.

**5. [Plan clarity] `DocsSetupResult` has two more fields**
- **Fix:** I added `schedule_created` (for the seed's output lines) and `schedule_version` (so the command can print "version N").

---

**Total deviations:** 3 auto-fixes and 2 clarifications. **Impact:** no scope change, no new dependency, no Docs schema change, no direct `DocPage`/`DocPageVersion` insert.

## Issues Encountered

- **UI flake:** the first full UI run reported 31 timing failures in `TzPage`, `PhaseEditor`, `CyclesPage` and `DailyPage`. Those four files passed alone (63/38/29/50), and a second full run passed 137/137 files and 2670/2670 tests. This is the known load flake, out of scope. This plan's only UI change is the added generated hook.

## Verification

- **Full api suite:**
  - after Task 1: 5086 passed, 3 deselected;
  - final, at `0f6474d7`: 5119 passed, 3 deselected, 0 failed.
- **UI:** a full vitest run passed 137/137 files and 2670/2670 tests (second run, see Issues). `lint` and `build` are clean.
- **Ruff 0.17.2:** `check` and `format --check` are clean.
- **Contract:** re-exporting the schema and running codegen at HEAD leaves no diff (`CONTRACT_CLEAN`). `useCreateMeetingNotesMutation` is present.
- **Acceptance greps:**
  - `async def create_notes`, `def notes_path_for` and `notes_template_missing` are in the service;
  - there is no `DocPage(` or `DocPageVersion(` in `meeting_service.py`;
  - `one-on-one` is the slug;
  - the `/notes", {}` row is in `test_authz_matrix.py`;
  - `def test_` count in `test_meeting_notes.py`: 25 (8 or more needed);
  - `@app.command("meetings-doc-note")` is present, and `ensure_docs_pages` appears in the command and in `_seed`;
  - the Russian note is in the service.
- **Prohibitions:**
  - No Docs schema change, and no network call.
  - No Notification is written.
  - No MCP tool is added.

## Hand-offs for Later Plans

- **07-18 (UI, Create notes button):**
  - Call `useCreateMeetingNotesMutation({meetingId, occurrenceDate})`. The answer is `{notes_path, created}`; open `/docs/<notes_path>`.
  - `getErrorCode.ts` needs `notes_template_missing` (409), with wording that points the lead at creating `meetings/template`, or at running `meetings-doc-note` on the box.
  - The button is lead-only (members get 403).
  - `notes_path` on reads is already null for members on a 1:1.
- **07-15 (MCP):** there is no notes tool, since writes are not on MCP. A read tool that shows `notes_path` must go through the same `_shown_path`, and needs a case in `test_meetings_visibility.py`.
- **07-20 (runbook/docs):**
  - After the deploy, run `docker compose ... exec api python -m src.cli meetings-doc-note --as <lead>`. It is idempotent. It needs the production page at `meetings` (A15); otherwise it prints "The Docs page 'meetings' does not exist. Create it first, then run this again." and exits 1.
  - Add the command to `CLAUDE.md` Quick commands and to the `cli.py`-style docs.
  - Add `notes_template_missing` to the `core/errors.py` catalog, together with the 07-07/07-08 codes still missing there.
- **The notify job (07-11/07-12):** `notes` change rows exist (`{doc_path, created}`). They are not alert-worthy (D-20 lists none), so skip them.

## Known Stubs

None.

## User Setup Required

None in this plan. After the deploy, the operator runs `meetings-doc-note --as <lead>` (07-20 runbook).

## Next Phase Readiness

The notes API is ready for the 07-18 button. Nothing blocks it.

## Self-Check: PASSED

- The created file `api/src/tests/test_meeting_notes.py` exists.
- All four task commits are ancestors of HEAD: `61a9011d`, `c17b83f0`, `307489eb`, `0f6474d7`.
