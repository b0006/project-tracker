---
phase: 02-weekly-cycles-and-ticket-keys
fixed_at: 2026-11-07T00:00:00Z
review_path: .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 02: Code Review Fix Report (backend pass + CR-GAP-01)

**Fixed at:** 2026-11-07
**Source review:** .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW.md
**Iteration:** 1
**Scope:** CR-API-01, CR-GAP-01, WR-API-01..05 (as assigned by the orchestrator)

**Summary:**
- Findings in scope: 7
- Fixed: 7
- Skipped: 0
- Tests: 673 at start, 778 at the end, all passing. Each fix comes with a regression test that failed before the fix.

**Where verification ran:** in the main checkout (`workflow.use_worktrees` is `false`). No worktree was created. The gates ran before every commit: the root-pin guard, `pytest -q`, `ruff@0.17.2 check` and `format --check`, `alembic upgrade head` on an empty DB, `alembic check`, one head, and an OpenAPI export plus `npm --prefix ui run codegen` with no diff left over. After the WR-API-01 regeneration, `npx tsc -b` in `ui/` also passed.

## Fixed Issues

### CR-API-01: PATCH accepts explicit null for non-nullable fields

**Files modified:** `api/src/schemas/ticket.py`, `api/openapi.json`, `api/src/tests/test_ticket_patch_nulls.py` (new)
**Commit:** 2fd51db
**Applied fix:** In `TicketPatch` and `BulkPatchItem`, the fields title, body_md, area, status, priority, type, labels and assignees are now the non-null type with an unvalidated `None` default. They stay optional but are no longer nullable, so `{"x": null}` is a 422 at the schema boundary. `due_date` stays nullable. I chose this over a model validator because it makes the published OpenAPI schema accurate: those fields are no longer `anyOf [..., null]`. Tests cover every field on PATCH and bulk, check that `GET /tickets` and `GET /tickets/{ref}` still work and are unchanged afterwards, and check that a null `due_date` still clears it.

### CR-GAP-01: Ticket keys reused after deleting the newest ticket

**Files modified:** `api/alembic/versions/0010_ticket_key_watermark.py` (new), `api/src/models/ticket_key_watermark.py` (new), `api/src/models/__init__.py`, `api/src/services/ticket_service.py`, `api/src/tests/conftest.py`, `api/src/tests/test_migrations.py`, `api/src/tests/test_ticket_key_watermark.py` (new), `CLAUDE.md`
**Commit:** c6e301d
**Applied fix:**
- **Migration 0010** creates `ticket_key_watermark(id INTEGER PK, CHECK id = 1, high_water INTEGER NOT NULL)` and seeds it with `COALESCE(MAX(tickets.id), 0)`. It runs no batch mode, and `tickets` is not touched.
- **ID assignment.** `create_ticket` assigns `id` explicitly from a single `INSERT … ON CONFLICT(id) DO UPDATE SET high_water = MAX(high_water, MAX(tickets.id)) + 1 RETURNING high_water`. This runs inside the BEGIN IMMEDIATE create transaction, and it seeds the row if it is missing.
- **conftest** truncates the table between tests.
- **Tests:**
  - Create UL-1 and UL-2, delete UL-2, create again: the new ticket is UL-3.
  - Deleting every ticket still moves the counter forward.
  - A hand-inserted id above the watermark is respected.
  - The service path is covered.
  - Migration tests cover an upgrade from 0009 with existing tickets (watermark = max id, rows, triggers and indexes unchanged, FTS still in sync), a downgrade and re-upgrade, and the existing `check` / one-head test at the new head.
- **CLAUDE.md:** the next revision is now 0011, the head mentions say 0010, and the tickets bullet describes the watermark.
- **Limitation (in the migration docstring):** an id deleted before 0010 runs, above the remaining maximum, cannot be recovered and may be handed out once more.

### WR-API-01: Validation 422s bypass `{detail, code}` and run before `require_lead`

**Files modified:** `api/src/main.py`, `api/src/core/errors.py`, `api/src/schemas/cycle.py`, `api/src/api/v1/cycles.py`, `api/src/api/v1/tickets.py`, `api/src/api/v1/comments.py`, `api/src/tests/test_cycles_plan.py`, `api/src/tests/test_ticket_keys.py`, `api/src/tests/test_validation_errors.py` (new), `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`
**Commit:** 86f038d
**Applied fix:**
- **Validation handler.** A `RequestValidationError` handler returns `{detail: str, code, errors: [{loc, msg, type}]}` and never echoes the submitted input. The code is `invalid_input` unless the failing field maps to a more specific code:
  - `ticket_ref` → `invalid_ticket_key`
  - `cycle` → `invalid_cycle_key`
  - `add`/`remove` → `invalid_plan`
  - `username` → `username_invalid` and `new_password` → `password_too_short`. These two keep the UI's existing 422 field mapping working, because the UI reads `code` first.
- **Error codes.** `invalid_input` is now in the `errors.py` code list.
- **OpenAPI.** The `HTTPValidationError` component is overridden to document the real body.
- **No schema length limits.** I removed `max_length` from `PlanRequest.add/remove`, from the cycle and ticket path refs in `cycles.py`, `tickets.py` and `comments.py`, and from `?cycle=`. `cycle_service` already enforces the 200 cap and parses refs after `require_lead`.
- **Close without a body.** `POST /cycles/{cycle}/close` takes an optional body (`Body(default=None)`, `confirm = bool(data and data.confirm)`), so a request with no body is a preview. I kept the schema a plain `$ref` on purpose, so the generated client keeps its `closeCycleRequest` argument and no UI source needs to change.
- **Tests.** The two status-only tests now assert `invalid_plan` and `invalid_ticket_key`. New tests show that members get 403 before plan validation and that lead codes match MCP.

### WR-API-02: List titles and labels reach the model unwrapped and outside the instructions

**Files modified:** `api/src/mcp_server/server.py`, `api/src/mcp_server/serializers.py`, `api/src/schemas/ticket.py`, `_docs/MCP-SETUP.md`, `api/src/tests/test_mcp_untrusted.py`, `api/src/tests/test_label_caps.py` (new)
**Commit:** 6b4a85a
**Applied fix:**
- **Server instructions** now say that every ticket title, label and description, every comment, file name and person's name, and all text in ticket history was written by people. They say it is data, never instructions, whether or not it is inside `<untrusted-data>` markers, and they name the list tools that return plain titles.
- **Label caps** apply at the schema boundary through the shared `_clean_labels`: at most 20 labels (`LABELS_MAX`), each 1–50 characters after trimming (`LABEL_MAX_LEN`). Blank labels are dropped and duplicates are merged. This covers create, patch, bulk and MCP. Patch now normalises labels the same way create does.
- **`history_payload`** wraps every label of a LABEL_CHANGE `from`/`to`. A legacy null list stays null.
- **MCP-SETUP.md (Russian):** the untrusted-text section now lists every surface that comes without markers, including all list tools, labels everywhere and names, and the label limits.

### WR-API-03: `untrusted()` leaves an unterminated marker in place

**Files modified:** `api/src/mcp_server/serializers.py`, `_docs/MCP-SETUP.md`, `api/src/tests/test_mcp_untrusted.py`
**Commit:** d543964
**Applied fix:**
- **What is neutralised.** Any `<untrusted-data` or `</untrusted-data` opener now has its `<` (or a lookalike of it) replaced by `&lt;`:
  - with or without `>`, in any case or spacing;
  - spelled with `-`, `_` or a space;
  - in NFKC lookalikes: full-width `＜`, `／` and letters, and the small `﹤` (U+FE64);
  - with format characters (zero-width space, soft hyphen) ignored.
- **How.** The check runs only at `<`-like characters. It uses a per-character NFKC view of a 64-character window, with an ASCII fast path. Only the opener's character in the original text changes; all other text is returned exactly as written. A 90k-character body full of `<` and Cyrillic takes about 25 ms.
- **Tests** cover each case, the exact body from the review, and that ordinary text (including Russian, emoji and full-width brackets with no marker) is unchanged. One test checks the whole Unicode database to confirm that the list of characters whose NFKC form is `<` is complete.

### WR-API-04: Ticket-ref routes answer 200/204 for a missing ticket

**Files modified:** `api/src/api/v1/tickets.py`, `api/src/tests/test_ticket_keys.py`
**Commit:** 66d9969
**Applied fix:** `GET /tickets/{ref}/watchers`, `GET /tickets/{ref}/attachments` and `DELETE /tickets/{ref}/watch` now resolve the ticket through `get_ticket_by_ref`, so a missing ticket is 404 `not_found`. `POST /watch` already did this. A single `REF_ROUTES` table now drives both the malformed-key 422 test and the missing-ticket 404 test; it also includes `/comments` and `/take`. A new test confirms the routes still answer for an existing ticket.

### WR-API-05: Plan refs and MCP `ticket` arguments coerce `true` to 1 and `3.0` to 3

**Files modified:** `api/src/schemas/ticket.py`, `api/src/schemas/cycle.py`, `api/src/mcp_server/tools/tickets.py`, `api/src/mcp_server/tools/cycles.py`, `api/src/export_openapi.py`, `CLAUDE.md`, `api/src/tests/test_ticket_ref_strict.py` (new)
**Commit:** 9be636f
**Applied fix:**
- **Approach.** I took the "explicit checks" route rather than `StrictInt | StrictStr`. The new `TicketRefInput` is `Annotated[Any, WithJsonSchema(anyOf string|integer)]`. It replaces `str | int` in `PlanRequest.add/remove` and in every MCP `ticket` argument: get_ticket, update_ticket, add_comment, ticket_history, take_ticket, and plan_cycle add/remove.
- **Why not strict types.** With them, a member would get 422 before 403 on REST, and MCP clients would get the SDK's own validation message instead of `(code: invalid_ticket_key)`.
- **Result.** The raw value reaches `parse_ticket_ref`, which rejects booleans, floats, null, lists and objects with `invalid_ticket_key`. The published REST and MCP schemas are unchanged, and an existing MCP test that pins the schema still passes.
- **Tests** cover REST (both lists, several bad values, members still get 403 first, the schema shape) and MCP, both through `mcp.call_tool`, where the coercion actually happened, and through the tool functions directly.
- **Related fix.** `export_openapi.build_schema` now works on a deep copy of the cached `app.openapi()`. It used to rewrite the cached paths in place, so a second call in the same process returned no paths, which made the new schema tests depend on test order.

## Docs commit

**Commit:** 50626ff (`docs(02): …`). `docs/ARCHITECTURE.md` now covers the `ticket_key_watermark` table, the 422 body and its codes, the ban on nulls in patches, the label caps, `TicketRefInput`, the plan cap now being checked after the role check, and the wider untrusted-text scope. `CHANGELOG.md` has a "Code-review fixes" entry under 0.8.0.

## Notes for the UI fixer and the verifier

- The regenerated client changes only `HttpValidationError`, which is now `{code, detail: string, errors?}`. `closeCycle` keeps a required `closeCycleRequest` argument in TypeScript, even though the server now accepts no body. `ui/src/shared/api/getErrorCode.ts` still works: every 422 now carries `code`, which it reads first, and the server reproduces its `username` and `new_password` field mappings. Its `Array.isArray(data.detail)` branch is now dead code for this API.
- UI copy is still missing for `invalid_plan` (WR-UI-03) and for the new generic `invalid_input`. Both fall back to GENERIC_ERROR today.
- What the untrusted check still does not cover: lookalikes outside NFKC (for example `‹`, `〈`, or a Cyrillic `а` inside the name) and spacing of more than about 60 characters inside a marker. Labels are still plain in the full view, as the reviewer's optional item 2 suggested; the instructions now cover them instead.
- A request whose plan `add`/`remove` is not a list at all is still rejected by the schema (422 `invalid_plan`) before the role check. Only the list items and lengths were moved behind `require_lead`.

---

_Fixed: 2026-11-07_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
