---
phase: 05-team-docs-and-architecture-space
plan: 13
subsystem: team-read-model, docs-visibility
status: complete
tags: [team, spec-progress, docs, d-19, leak-sweep, mcp]
requires:
  - 05-01 (docs_service.visible_clause, DocPage.spec_labels, archived_at, visibility)
  - 05-08 (getRouteNewDoc, parseNewDocQuery prefills spec and path)
  - 05-10 (resolve_doc_links, ticket doc_links)
  - 05-11 (comment and linked-from routes)
  - 05-12 (MCP list_docs, get_doc, get_conventions, search scope, get_ticket.doc_links)
provides:
  - team_query_service.SpecDoc, SpecRow.docs, spec_progress(db, *, actor)
  - schemas SpecDocRef, SpecProgressRow.docs (REST GET /specs/progress and MCP spec_progress)
  - Specs panel Architecture link, No architecture page yet, the lead's Create one, No tickets yet, new empty copy
  - api/src/tests/test_docs_visibility.py (the D-19 sweep over every REST and MCP docs read path)
affects:
  - 05-14 (docs pass: spec_progress is now per caller and carries docs; the sweep file)
tech-stack:
  added: []
  patterns:
    - per-caller read model (spec progress goes through visible_clause like every docs read)
    - a sweep test that compares a member's response with a never-created path or id
    - mutation check to prove a green-on-first-run sweep can fail
key-files:
  created:
    - api/src/tests/test_docs_visibility.py
  modified:
    - api/src/services/team_query_service.py
    - api/src/schemas/team.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/team.py
    - api/src/mcp_server/tools/team.py
    - api/src/tests/test_spec_progress.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/widgets/TeamView/SpecProgressPanel.tsx
    - ui/src/widgets/TeamView/TeamView.test.tsx
key-decisions:
  - "MCP spec_progress wraps each doc title with untrusted(), as the CLAUDE.md MCP rule requires for user text. REST and MCP still map rows through spec_progress_response and match once the titles are unwrapped; the equality test checks that"
  - "Doc-only labels (0/0) sort last, with the fully closed specs, because the existing key (open == 0, -open, label) puts them there. The UI keeps the server's order"
  - "Create one is an AntD link Button with href plus an in-app navigate on a plain click (the DocNotFound pattern), not a Button nested in a router Link, so it is one interactive element. It is small (24px) at md and above and middle (32px) below md, the same rule DocComments uses"
  - "SpecDocRef.status is optional (null for a plain page). The generated SpecProgressRow.docs is optional in TS because the field has a default, so the panel reads row.docs?.[0]"
duration: 25min
completed: 2026-11-08
estimate:
  tokens: 70000
  tasks: 2
actuals:
  tokens: 10200
  tasks: 2
  commits: 3
plan_head_before: 22e40712e9434d784fa8f5d68b7fcce300542b42
plan_head_after: 638ff15c54cfc048b06c046c984ec67ebd35260d
requirements: [DOCS-04]
---

# Phase 5 Plan 13: Spec progress links to architecture pages, and the D-19 leak sweep Summary

Each `spec:*` row in spec progress (REST and MCP) now carries a `docs` list: the non-archived pages the caller may read that have that label, filtered through `docs_service.visible_clause`. A label that only doc pages carry shows as a 0/0 row. On the Team page, a Specs row links **Architecture →** to its first page, or says **No architecture page yet**, and a lead also gets **Create one**. One sweep test checks that a lead-only page leaves no trace for a member on any REST or MCP read path.

## What was built

- **`team_query_service.spec_progress(db, *, actor)`:**
  - The ticket query is unchanged.
  - A second query runs over `doc_pages` with `json_each(spec_labels)`. It uses the same guards: `json_type == 'array'`, text items, and `substr(value, 1, 5) == 'spec:'`. It also requires `archived_at IS NULL` and `visible_clause(actor)`, and uses `DISTINCT`.
  - It orders by label, then plain pages before ADRs, then by path.
  - A label that no ticket carries becomes `SpecRow(label, 0, 0, docs)`. The sort key stays `(open == 0, -open, label)`.
  - New dataclass: `SpecDoc(path, title, kind, status)`. `SpecRow.docs` defaults to an empty list.
- **Schemas:** `SpecDocRef {path, title, kind, status}` is exported from `schemas/__init__`. `SpecProgressRow.docs` defaults to `[]` and is mapped in `spec_progress_response`.
- **Adapters:** `GET /specs/progress` passes `actor=current_user`. The MCP `spec_progress` tool passes the `_actor(db)` result and wraps each doc title as untrusted. Its docstring now describes `docs`, the 0/0 rows and `get_doc(path)`.
- **Contract:** `api/openapi.json` exported and the client regenerated. The generated types gain `SpecDocRef` and `SpecProgressRow.docs?`.
- **`SpecProgressPanel`:**
  - After the count text there is a new `SpecArchitecture` item.
  - With pages, it shows a router `Link` **Architecture →** to `getRouteDoc(path)`. Its `aria-label` is `Architecture for {label}: {title}` and its `title` is the page title.
  - Without pages, it shows **No architecture page yet** (12px, `fontSizeSM`, secondary). A lead (`selectIsLead`) also gets **Create one**: a link Button with `PlusOutlined` and the aria-label `Create an architecture page for {label}`. It links to `getRouteNewDoc({ path: 'product/', spec: label })`.
  - A row with `total === 0` reads **No tickets yet**, with an empty bar.
  - The empty line now reads "No spec labels yet. Add a label like spec:login to tickets or a doc page to follow a spec here."
  - The panel does not import `entities/Doc`. Ticket `spec:*` chips are unchanged.
- **`test_docs_visibility.py`:**
  - **Setup:** `lead/teamlead-memo` (Cyrillic title, `zebracorn` under `## Секрет`, `spec:secret-plan`, lead visibility), a lead comment, and a ticket (created over REST) whose description links `/docs/lead/teamlead-memo#секрет`.
  - **`test_member_sees_no_trace_of_a_lead_page`, REST reads.** The tree does not list the page. These routes return a 404 body identical to a never-created path or id:
    - `GET by-path`
    - `/versions` and `/versions/1`
    - `/comments` (list and add)
    - `PATCH` and `DELETE` of the lead's comment id
    - `/linked-from`

    Docs search for `zebracorn` returns no hits. The ticket's `doc_links` entry is `{exists: false, page_title: null, section_heading: null}`. Spec progress has no `spec:secret-plan` row and no doc row for the page.
  - **Member writes:** `PUT`, `archive` and `unarchive` are 403 `forbidden`, both on the page's id and on a missing id.
  - **MCP reads:**
    - `list_docs` does not list it.
    - `get_doc` (whole page and section) gives the same `not_found` message as a missing path.
    - `search` with scope docs and with scope all returns `[]`.
    - `get_conventions("zebracorn")` returns no suggestions.
    - `spec_progress` has no row for the label.
    - `get_ticket` shows the link with `exists: false` and no title.
    - A final check asserts that nothing the member received contains the title, the word or the label.
  - **`test_lead_sees_the_lead_page_everywhere`:** the lead sees the page on all of the same REST and MCP paths. That includes the comment, the linked-from ticket, the search hit at anchor `секрет`, the resolved link title and heading, the 0/0 spec row with the page, the MCP section text, and the wrapped titles.
- **`test_spec_progress.py`** gains 5 tests:
  - the row carries its page, and REST matches MCP once the title is unwrapped
  - plain pages come before ADRs, each sorted by path
  - a doc-only label is a 0/0 row and sorts last
  - archived pages are not listed
  - member vs lead on a lead-only doc label, over REST and MCP

  The existing REST-vs-MCP equality test now expects `docs: []`.

## Task Commits

| Task | Commit | Message |
|------|--------|---------|
| 1 (tracer) | dc1f96b | feat(05-13): spec progress links each spec to its architecture page |
| 2 | 762f27c | test(05-13): D-19 leak sweep over every REST and MCP docs read path |
| 2 (follow-up) | 638ff15 | test(05-13): spell the sweep's search word literally at each search call |

## Tracer gate (Task 1)

Task 1's `<verify>` was run in full before Task 2 started:
- the targeted pytest files (`test_spec_progress`, `test_mcp`, `test_team_status`: 33 + 8 passed)
- the full backend suite (2302 passed)
- ruff check and format
- the OpenAPI export and codegen
- the vitest runs for `src/widgets/TeamView` and `src/pages/TeamPage` (38 passed)
- `build` and `lint`

Everything was green. After the commit, the openapi and generated files have no diff.

## TDD Gate Compliance (Task 2, `tdd="true"`)

- **RED was not reachable.** Every read path already filtered through `visible_clause` (05-01..05-12) before this plan, so both sweep tests and the new `test_spec_progress` member-vs-lead case passed on their first run. The plan expected this: its step 2 is "if any path leaks, fix it", and no path leaked.
- **Mutation check instead of RED.** This proves the tests can fail. Both mutations were reverted from a scratch backup, and `git diff` was clean afterwards.
  - `visible_clause` changed to return `true()` for members: `test_member_sees_no_trace_of_a_lead_page` fails at the tree assertion.
  - `visible_clause(actor)` replaced by `True` in the `spec_progress` docs query: both `test_member_sees_no_trace_of_a_lead_page` and `test_lead_only_pages_reach_the_lead_only` fail.
- No RED commit or `red-evidence.json` exists for this task, because no failing state exists without a mutation.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2305 passed**, 3 deselected (baseline 2298, plus 5 in `test_spec_progress.py` and 2 in `test_docs_visibility.py`).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean (201 files).
- `npm --prefix ui test`: **1266 passed** (baseline 1262, plus 4 Specs panel tests). `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: built.
- The contract is regenerated and committed with Task 1. The Alembic head is still 0013, and the MCP tool count is still 29 (no new tool).
- All acceptance greps pass: `class SpecDoc`, the `spec_progress(db: AsyncSession, *, actor` signature, `visible_clause` in `team_query_service`, `actor=` in both callers, all four UI strings, 0 `@/entities/Doc` imports in the panel, both sweep test names, and 8 `zebracorn` occurrences (at least 3 required).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Security, CLAUDE.md MCP rule] MCP `spec_progress` wraps doc titles as untrusted**
- **Found during:** Task 1.
- **Issue:** The plan says REST and MCP return the same `docs`. CLAUDE.md requires every piece of user text in MCP output to be wrapped with `untrusted()`, and page titles are lead-written text (`get_doc` already wraps them).
- **Fix:** The MCP tool wraps `docs[].title` after `spec_progress_response`. The REST-vs-MCP test with a doc unwraps the title and then asserts the two are equal. The existing equality test, which has no docs, still compares directly.
- **Files modified:** `api/src/mcp_server/tools/team.py`, `api/src/tests/test_spec_progress.py`.
- **Commit:** dc1f96b.

**2. [Rule 3 - Blocking] The panel test store needed the `auth` reducer**
- **Found during:** Task 1.
- **Issue:** `SpecProgressPanel` now reads `selectIsLead`, and the test store only had `rtkApi`.
- **Fix:** `renderPanel(role?)` adds `authReducer` and, when a role is given, dispatches `setUser`.
- **Commit:** dc1f96b.

**3. [Scope addition] The sweep also covers comment PATCH and DELETE, `get_doc(section=…)` and `search(scope="all")`**
- These are the rest of 05-11's five comment and linked-from routes, and further MCP read variants. Each returns the same 404 or empty result as a missing page or id.

No production fix was needed for D-19. Apart from the Rule 2 wrapping above, the only files changed are the ones the plan lists, plus `schemas/__init__.py` for the `SpecDocRef` export.

## Known Stubs

None.

## Threat Flags

None. The plan's threat register already covers every new surface: T-05-59 (`visible_clause` plus `archived_at` in the spec docs query, with member and lead tests over REST and MCP), T-05-60 (the sweep) and T-05-61 (titles rendered as React text, links built with `getRouteDoc` / `getRouteNewDoc`).

## Handoffs

- **05-14 (docs pass):**
  - CLAUDE.md "Team views" and ARCHITECTURE.md: spec progress is now **per caller**. It is filtered through `visible_clause`, and each row carries `docs` (`path, title, kind, status`; plain pages first, then ADRs by path; archived pages left out).
  - Note also that labels only doc pages carry show as 0/0 rows (sorted last), and that MCP `spec_progress` wraps doc titles.
  - Add `api/src/tests/test_docs_visibility.py` to the key-paths table as the D-19 sweep. Any new docs read path should be added there.
- **Requirements:** DOCS-04 stays **Pending** in REQUIREMENTS.md as instructed (phase verification marks it).
- **Visual check:** verified by tests only. These have not been looked at in a browser at 320 px and 1280 px:
  - the trailing Architecture / Create one item wrapping under the bar on a narrow card
  - a 200-character page title in the `title` tooltip

## Self-Check: PASSED

- FOUND: api/src/tests/test_docs_visibility.py
- FOUND: dc1f96b, 762f27c, 638ff15 (all ancestors of HEAD)
