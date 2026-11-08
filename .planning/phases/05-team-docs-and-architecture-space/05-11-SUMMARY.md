---
phase: 05-team-docs-and-architecture-space
plan: 11
subsystem: docs-comments-and-backlinks
tags: [docs, comments, backlinks, visibility, fastapi, react, antd, rtk-query, fsd]
status: complete

requires:
  - phase: 05-01
    provides: "DocComment model (page_id, author_id, body_md, created_at, updated_at, deleted_at), docs_service.visible_clause"
  - phase: 05-07
    provides: "_visible_page_by_id (404 for missing and hidden alike), team page create / archive over REST (used by the tests)"
  - phase: 05-09
    provides: "DocView's viewingVersion (version view), archived banner"
  - phase: 05-10
    provides: "_doc_link_re(PUBLIC_UI_URL) (the doc-link regex), DOC_LINK_LIMIT = 20"
provides:
  - "docs_service.list_comments / add_comment / edit_comment / delete_comment (CommentView with .edited), list_backlinks, _links_to"
  - "REST: GET/POST /docs/pages/{page_id}/comments (list_doc_comments, add_doc_comment), PATCH/DELETE /docs/comments/{comment_id} (edit_doc_comment, delete_doc_comment, 204), GET /docs/pages/{page_id}/linked-from (list_doc_backlinks)"
  - "schemas: DocCommentCreate, DocCommentPatch, DocCommentResponse, DocCommentListResponse, DocBacklink, DocBacklinksResponse"
  - "error code 422 invalid_comment"
  - "UI: features/DocComments (DocCommentForm, DocCommentItem), widgets/DocView CommentsSection and LinkedFromSection; entities/Doc exports the comment and backlink hooks and the DocComment / DocBacklink types"
affects: [05-12, 05-13, 05-14, docs-page]

estimate:
  tokens: 80000
  tasks: 3
actuals:
  tokens: 20500   # chars/4 over the added lines under api/ and ui/ incl. api/openapi.json and the generated client (RED artifacts excluded)
  tasks: 3
  commits: 5
plan_head_before: c3c16194ada58e80411fff7a6e96226d335c76c4
plan_head_after: f47c1a7b2c5921c6470a40ca812d6c6d246b7c5a

tech-stack:
  added: []
  patterns:
    - "Comment rows load through a join to doc_pages with visible_clause, so a deleted comment, a missing one and one on a page hidden from the actor are the same 404"
    - "Backlinks: a bounded LIKE finds candidates, the doc-link regex confirms them (no stored link table)"
    - "Each page-bottom section (Linked from, Comments) has its own query and fails on its own"

key-files:
  created:
    - api/src/tests/test_docs_comments.py
    - ui/src/features/DocComments/DocComments.tsx
    - ui/src/features/DocComments/index.ts
    - ui/src/features/DocComments/DocComments.test.tsx
    - ui/src/widgets/DocView/CommentsSection.tsx
    - ui/src/widgets/DocView/LinkedFromSection.tsx
    - .planning/phases/05-team-docs-and-architecture-space/05-11-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-11-red-junit.xml
    - .planning/phases/05-team-docs-and-architecture-space/05-11-task3-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-11-task3-red-junit.xml
  modified:
    - api/src/services/docs_service.py
    - api/src/api/v1/docs.py
    - api/src/schemas/doc.py
    - api/src/schemas/__init__.py
    - api/src/tests/test_docs_links.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/entities/Doc/api/cacheTags.ts
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/model/types.ts
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/pages/DocsPage/DocsPage.test.tsx

key-decisions:
  - "Comment bodies are stored trimmed; 1..100,000 characters after trimming, else 422 invalid_comment (the rule lives in docs_service, the request schemas carry no length rule, like every docs schema)"
  - "The CLI operator (SystemActor) cannot comment either (403): a comment needs an author row. It may still delete (it passes every role check)"
  - "Lead-only page: list and add answer exactly the missing-page body; edit and delete answer exactly the missing-comment body ('Comment not found.'), so neither leaks the page"
  - "Comment create sets created_at = updated_at; edited = updated_at > created_at, so a fresh row is never 'edited'"
  - "DELETE answers 204 with only the comment id in the argument, so the UI invalidates every cached DocComments list (only the open page's list is mounted); add and edit invalidate {DocComments, page_id} from the response"
  - "Linked from tickets renders nothing while loading, on error or when empty (no skeleton, no error line): it is optional chrome and must not push the page"
  - "Avatars use the name-hash colour, not the user's chosen colour: DocAuthor has no avatar_color, and pulling the user list into every doc page for a colour was not worth a request"
  - "'Create one' on the Team page Specs panel was left to 05-13, which owns it (05-13-PLAN must_haves)"

requirements-completed: []

duration: 24min
completed: 2026-11-08
---

# Phase 5 Plan 11: Doc comments and "Linked from tickets" Summary

**Every active member or lead can now comment on any doc page they can see, repo or team, archived pages included. Comments list oldest first under a "Comments" heading, with sanitised Markdown bodies and " · edited" on changed ones. Authors edit their own inline and delete them with a confirm; a lead deletes anyone's (soft, `deleted_at`). Doc comments write no notification and no activity event. A lead-only page's comments are 404 for members, exactly like a missing page or comment. A page also shows "Linked from tickets": up to 20 tickets, newest first, whose description or comments link to `/docs/<that path>`. Each is found by a LIKE and confirmed by the doc-link regex, so `/docs/product/login` never matches `/docs/product/login-flow`. Both sections are hidden while an old version is shown.**

## Performance

- **Duration:** ~24 min
- **Started:** 2026-11-08T16:26:58Z
- **Completed:** 2026-11-08T16:50:30Z
- **Tasks:** 3 (one tracer, two TDD)
- **Files:** 10 created (incl. 4 RED artifacts), 13 modified

## Accomplishments

- **Service (`docs_service`):**
  - `list_comments` / `add_comment` / `edit_comment` / `delete_comment` and `CommentView(.edited)`.
  - Every page lookup goes through `_visible_page_by_id` (`visible_clause`). Every comment lookup joins `doc_pages` with `visible_clause` and `deleted_at IS NULL`.
  - The github system user (`is_system`) and SYSTEM are refused with 403 `forbidden`.
  - Edit is author-only; a lead is 403 too (D-06 gives leads delete only). Delete is author or lead, soft.
  - `grep -c "log_event(\|Notification(" docs_service.py` = 0.
- **Backlinks:** `list_backlinks(db, *, actor, page_id, limit=DOC_LINK_LIMIT)`:
  - Candidates are comments `LIKE '%/docs/<path>%'` plus tickets whose `body_md` matches the same pattern (one query each).
  - The path alphabet `[a-z0-9-/]` holds no LIKE wildcard, and the pattern is bound as a parameter.
  - `_links_to(texts, path)` confirms each candidate with `_doc_link_re(settings.PUBLIC_UI_URL)`, with no dedupe limit. It drops longer paths, other hosts, inline code and capitals.
  - Results are ordered `updated_at DESC, id DESC`, at most 20.
- **REST:** five routes in `api/v1/docs.py`, all `get_current_user`, all writes commit in the adapter. Schemas are in `schemas/doc.py` and exported from the package.
- **UI:**
  - `features/DocComments`: `DocCommentForm` uses `MarkdownEditor` with mentions and attachments off, `rows={3}` and the UI-SPEC placeholder. **Add comment** is primary, disabled on blank, and shows `loading`; success toasts "Comment added".
  - `DocCommentItem`: `UserAvatar` 24, a strong name, a 12px secondary timestamp + " · edited", and the Markdown body.
    - Own rows get Edit / Delete icon buttons (tooltips **Edit comment** / **Delete comment**; 24px, 32px below `md`). A lead gets Delete on every row.
    - Inline edit shows **Save comment** / **Keep original**.
    - The delete confirm reads "Delete this comment?" or "Delete {Name}'s comment?" with "It disappears for everyone. This can't be undone.", OK **Delete comment** (danger), Cancel **Keep comment**. Success toasts "Comment deleted".
    - Write errors show `errorMessage(code)`, and an unmapped code shows "Couldn't save the comment. Try again.".
  - `widgets/DocView`:
    - `CommentsSection` has its own query, a loading Skeleton, "Couldn't load the comments." + **Reload comments**, and the empty line, then the form.
    - `LinkedFromSection` lists `TicketKey` + one-line ellipsis title links to `getRouteTicket(key)` and refetches on each visit.
    - Order: body → Linked from → Comments. Both are hidden while `viewingVersion`.

## Task Commits

1. **Task 1 (tracer): a member comments and everyone sees it.** `f9cf045` (feat). Tracer gate: `<verify>` passed end-to-end (api 2240, ruff, contract, vitest paths, build, lint) before expansion.
2. **Task 2 (TDD): edit, delete, moderation, hidden pages.** RED `fb83b77` (test), GREEN `7b78f8b` (feat).
3. **Task 3 (TDD): Linked from tickets.** RED `ab95456` (test), GREEN `f47c1a7` (feat).

## TDD Gate Compliance

- **Task 2 RED** `fb83b77`: `05-11-red-evidence.json` / `05-11-red-junit.xml`, `RED_EVIDENCE_OK`.
  - UI: 8 of 17 failed on the missing Edit / Delete buttons ("Unable to find … button … Delete comment by Max"). The member-has-no-actions negative already held. The module loaded, and the 9 Task 1 tests passed.
  - api: the 8 new tests failed on 404/405 from the missing PATCH/DELETE routes; the 12 Task 1 tests passed.
- **Task 2 GREEN** `7b78f8b`: one RED test was corrected. Comparing an edit/delete 404 body with the *missing-page* body was wrong; it is now compared with the *missing-comment* body. Both are `not_found` with the same shape, and neither leaks the page. One UI assertion now uses `/Save comment/`, because jsdom keeps AntD's leaving loading icon in the accessible name.
- **Task 3 RED** `ab95456`: `05-11-task3-red-evidence.json` / `05-11-task3-red-junit.xml`, `RED_EVIDENCE_OK`.
  - UI: 2 of 56 failed (no "Linked from tickets" heading; no linked-from request). The version-view negative already held.
  - api: the 5 new tests failed on 404 from the missing route.
- **Task 3 GREEN** `f47c1a7`. REFACTOR: none.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2259 passed**, 3 deselected (baseline 2224; +20 `test_docs_comments.py`, +5 `test_docs_links.py`, +10 from the parametrized forced-change matrix over the 5 new routes).
- `uvx ruff@0.17.2 check .`: All checks passed. `format --check .`: 198 files already formatted.
- Contract: export + codegen give a clean `git diff --exit-code` after the last commit.
- `npm --prefix ui test`: **1261 passed** (91 files; baseline 1235, +26). `npm --prefix ui run build` OK; `npm --prefix ui run lint` clean.
- Alembic head 0013 (no migration). MCP tools 25 (no MCP change; the plan gives MCP no comment tools).
- **Acceptance greps:**
  - `async def add_comment` / `list_comments` / `edit_comment` / `delete_comment` / `list_backlinks` are found.
  - `log_event(` / `Notification(` count = 0.
  - `deleted_at` is found.
  - `/pages/{page_id:int}/comments` and `/pages/{page_id:int}/linked-from` are found.
  - The placeholder, `mentions={false}`, "Keep original", "Keep comment" and "It disappears for everyone. This can't be undone." are found.
  - "Linked from tickets" is in `LinkedFromSection.tsx`, not `DocView.tsx` (see Deviations 2).
  - `_DOC_LINK_RE` is not found (see Deviations 1).

## Decisions Made

See `key-decisions` in the frontmatter. "Linked from tickets" shipped, as the plan's planner assumption (UI-SPEC unresolved row) expected. A bounded LIKE over descriptions and comments, plus regex confirmation, is exact and cheap at team scale.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug avoided] No module-level `_DOC_LINK_RE` constant**
- **Found during:** Task 3
- **Issue:** The plan said to factor 05-10's regex as a module-level `_DOC_LINK_RE`. But the regex embeds `settings.PUBLIC_UI_URL`, and 05-10 deliberately compiles it per host (`_doc_link_re(public_ui_url)`, `lru_cache`). The tests monkeypatch `PUBLIC_UI_URL`, and a constant compiled at import would ignore the configured host.
- **Fix:** `list_backlinks` shares the same `_doc_link_re(settings.PUBLIC_UI_URL)` through `_links_to`, so there is still exactly one regex. The acceptance grep for `_DOC_LINK_RE` therefore finds nothing; the key link's intent (one shared regex confirms the LIKE) holds. `test_an_absolute_link_on_the_ui_host_counts` locks it.
- **Commit:** `f47c1a7`

**2. [Scope] Two widget-local files for the page-bottom sections**
- **Issue:** The plan's file list puts both sections inside `DocView.tsx`.
- **Fix:** They are `widgets/DocView/CommentsSection.tsx` and `LinkedFromSection.tsx` (same slice), so DocView only places them. "Linked from tickets" lives in `LinkedFromSection.tsx`.
- **Commits:** `f9cf045`, `f47c1a7`

**3. [Rule 3 - Blocking] Test harnesses answer the new section queries**
- **Issue:** The `renderView` / `renderAs` harnesses in `DocView.test.tsx` and `renderAt` in `DocsPage.test.tsx` would have fed the comment and linked-from requests a page response or a 404.
- **Fix:** All three now answer `/docs/pages/{id}/comments|linked-from` with `{items: []}` unless a test gives them. `DocsPage.test.tsx` was not in the plan's file list.
- **Commit:** `f9cf045`

**4. [Rule 2 - Missing critical] SYSTEM cannot comment**
- **Issue:** The plan names only the github system user.
- **Fix:** `add_comment` also refuses the CLI `SystemActor` (403), because a comment needs a real author row.
- **Commit:** `f9cf045`

**5. [Test robustness] waitFor around comment rows in DocView tests**
- **Issue:** `DocCommentItem` re-renders once the AntD breakpoints settle, and `Markdown` then remounts its nodes, so an element returned by `findByText` can detach.
- **Fix:** Those assertions use `waitFor(() => getBy…)`.
- **Commit:** `7b78f8b`

---

**Total deviations:** 5, all within the plan's surfaces. **Impact:** no scope change. Behaviour matches every must-have truth.

## Issues Encountered

- A shell polling loop of mine matched its own command line with `pgrep -f` and had to be killed. It did not touch the repo.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register.
- **T-05-47:** bodies render only through `Markdown`, names and titles as React text (XSS test), with the 100,000-character cap.
- **T-05-48:** edit and delete rules are in the service, with member / lead / other tests.
- **T-05-49:** every comment and backlink route loads through `visible_clause`. Member 404 bodies are identical to the missing ones (tests).
- **T-05-50:** `is_system` is refused with 403 (test).
- **T-05-51:** no event, no notification (counts unchanged after add, edit and delete; grep = 0).
- **T-05-52:** the LIKE pattern is built from the validated stored path, bound, and confirmed by the regex.
- **T-05-SC:** no package added.

## Handoffs

- **05-12 (MCP):** no comment tools (the plan and the D-24 budget). If `get_doc` should mention comments, `docs_service.list_comments(db, actor=…, page_id=…)` exists; wrap the bodies with `untrusted()`. `list_backlinks` is available for a "linked from" field the same way.
- **05-13 (leak sweep / Specs panel):** **Create one** (`getRouteNewDoc({ spec, path: 'product/' })`) is yours per your plan; 05-11 did not add it. The comment and linked-from routes already return 404 for a member on a lead page; add them to the sweep's route list if it enumerates doc routes.
- **05-14 (docs pass):**
  - Add `features/DocComments` and `widgets/DocView/{CommentsSection,LinkedFromSection}` to the CLAUDE.md key paths and ARCHITECTURE.md.
  - Document the five routes and 422 `invalid_comment`, and note that doc comments do not notify (D-06, recorded as deferred).
  - Note that "Linked from" is computed on read (LIKE + regex, no table).
  - `invalid_comment` currently shows the generic "Couldn't save the comment. Try again." (plan's flagged assumption); add a copy line if wanted.
- **Visual check:** verified by tests only. The comment rows, the inline editor and the Linked from rows with a 500-character ticket title have not been looked at in a browser at 320 px and 1280 px.

## Next Phase Readiness

Ready for 05-12. No blockers.

## Self-Check: PASSED
