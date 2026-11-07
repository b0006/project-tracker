---
phase: 02
review: 02-REVIEW.md (+ 02-REVIEW-R2.md)
titles: json
findings:
  - id: CR-API-01
    severity: critical
    disposition: fixed
    title: "`PATCH /tickets/{ref}` and `PATCH /tickets/bulk` accept explicit `null` for non-nullable fields; `labels: null` persists and turns every REST read of that ticket into a 500"
  - id: WR-API-01
    severity: warning
    disposition: fixed
    title: "Validation 422s from FastAPI/Pydantic bypass the `{detail, code}` contract and run before `require_lead`"
  - id: WR-API-02
    severity: warning
    disposition: fixed
    title: "Prompt-injection exposure: list titles and labels reach the model unwrapped, and the server instructions do not cover them"
  - id: WR-API-03
    severity: warning
    disposition: fixed
    title: "`untrusted()` leaves an unterminated marker in place"
  - id: WR-API-04
    severity: warning
    disposition: fixed
    title: "Ticket-ref routes answer 200 `[]` / 204 for a valid key of a ticket that does not exist"
  - id: WR-API-05
    severity: warning
    disposition: fixed
    title: "Plan refs bypass D-02: JSON `true` becomes UL-1 and `3.0` becomes UL-3"
  - id: IN-API-01
    severity: info
    disposition: deferred
    title: "Read-only tool annotations are inconsistent and partly untrue"
  - id: IN-API-02
    severity: info
    disposition: deferred
    title: "`resolve_cycle(\"next\")` creates a row on reads, while `cycle_filter(\"next\")` promises never to"
  - id: IN-API-03
    severity: info
    disposition: deferred
    title: "PATCH/bulk/create responses can carry last week's badges on Monday morning"
  - id: IN-API-04
    severity: info
    disposition: deferred
    title: "The server instructions omit the lead-only cycle tools and hard-code Moscow time"
  - id: IN-API-05
    severity: info
    disposition: deferred
    title: "The guide says a week that never existed is `not_found`, but list filters return an empty result"
  - id: IN-API-06
    severity: info
    disposition: deferred
    title: "A deactivated assignee permanently blocks `take` and hides the ticket from \"unassigned\""
  - id: IN-API-07
    severity: info
    disposition: deferred
    title: "`DELETE /tickets/{ref}` now silently rewrites the history of closed cycles"
  - id: IN-API-08
    severity: info
    disposition: accepted
    title: "Migration 0009 does not backfill existing in-progress work"
  - id: IN-API-09
    severity: info
    disposition: deferred
    title: "Weekly carry-over bumps `updated_at` and floods the watched-updates feed"
  - id: IN-API-10
    severity: info
    disposition: accepted
    title: "Changing `TEAM_TZ` after cycles exist, or a zone whose DST switch falls at midnight, gives overlapping or skewed windows"
  - id: IN-API-11
    severity: info
    disposition: deferred
    title: "Minor dead code and drift"
  - id: CR-UI-01
    severity: critical
    disposition: fixed
    title: "`/cycles/:key` is a client-side path traversal and can crash the whole app"
  - id: WR-UI-01
    severity: warning
    disposition: fixed
    title: "Apply is not bound to the previewed request, and a stale preview survives a week switch"
  - id: WR-UI-02
    severity: warning
    disposition: fixed
    title: "Enter in Quick open while a search is pending opens \"New ticket \u201cquery\u201d\""
  - id: WR-UI-03
    severity: warning
    disposition: fixed
    title: "An invalid or conflicting pick in the URL dead-ends Plan mode, and `invalid_plan` has no copy"
  - id: WR-UI-04
    severity: warning
    disposition: fixed
    title: "Cmd+K inside the create modal can wipe the ticket being written"
  - id: WR-UI-05
    severity: warning
    disposition: fixed
    title: "**Apply plan** and **Review changes** have no in-flight guard, unlike Take and Close"
  - id: WR-UI-06
    severity: warning
    disposition: fixed
    title: "Deleting a ticket leaves the Cycles page, the Unassigned card and the dashboard stale"
  - id: IN-UI-01
    severity: info
    disposition: deferred
    title: "Previews invalidate every ticket and cycle cache"
  - id: IN-UI-02
    severity: info
    disposition: deferred
    title: "The Markdown autolink rewrites the user's `#42` into `UL-42`"
  - id: IN-UI-03
    severity: info
    disposition: deferred
    title: "Dead or unused API surface"
  - id: IN-UI-04
    severity: info
    disposition: deferred
    title: "Stale comment in the codegen config"
  - id: IN-UI-05
    severity: info
    disposition: deferred
    title: "Negative tests rely on short fixed sleeps"
  - id: IN-UI-06
    severity: info
    disposition: deferred
    title: "The canonical ticket-URL rewrite drops the query string and hash"
  - id: IN-UI-07
    severity: info
    disposition: deferred
    title: "Switching weeks in Plan mode silently discards the picks"
  - id: IN-UI-08
    severity: info
    disposition: deferred
    title: "Plan candidates are silently truncated at 200"
  - id: IN-UI-09
    severity: info
    disposition: fixed
    title: "`CycleHistory` reads `data`, not `currentData`"
  - id: IN-UI-10
    severity: info
    disposition: deferred
    title: "An existing feature-to-feature import in a file this phase touched"
  - id: CR-GAP-01
    severity: critical
    disposition: fixed
    title: "Ticket keys are not stable. Deleting the newest ticket hands its `UL-n` to the next ticket created"
  - id: WR-GAP-01
    severity: warning
    disposition: fixed
    title: "The board and the lists render the previous filter's tickets under the new error alert, and while a new filter loads"
  - id: WR-GAP-02
    severity: warning
    disposition: fixed
    title: "Every 422 without a `code` dead-ends as \"Check your connection\" with a Reload that can never succeed"
  - id: WR-GAP-03
    severity: warning
    disposition: fixed
    title: "The board says \"Nothing in this week's cycle yet.\" (and offers **Plan this week**) for a week that has tickets"
  - id: IN-GAP-01
    severity: info
    disposition: deferred
    title: "The cycle filter's URL value is not normalised the way the server normalises it"
  - id: IN-GAP-02
    severity: info
    disposition: deferred
    title: "Branch-slug transliteration drops or glues text in a few realistic cases"
  - id: IN-GAP-03
    severity: info
    disposition: deferred
    title: "The UI and backend parsers trim different characters"
  - id: IN-GAP-04
    severity: info
    disposition: deferred
    title: "`showCycle` is never set to false, and the bar fetches both cycles even when it is hidden"
  - id: IN-GAP-05
    severity: info
    disposition: deferred
    title: "The migration tests miss two things the probes had to check by hand"
  - id: IN-GAP-06
    severity: info
    disposition: deferred
    title: "The filter URL parsing and serialising is copied into three places, and the copies already differ"
  - id: IN-GAP-07
    severity: info
    disposition: deferred
    title: "Naming and comment drift"
  - id: IN-GAP-08
    severity: info
    disposition: deferred
    title: "Test hygiene in the new UI tests"
  - id: CR-R2-01
    severity: critical
    disposition: fixed
    title: "`untrusted()` runs a quadratic regex on whole bodies, so one ticket or comment freezes the API for every user"
  - id: WR-R2-01
    severity: warning
    disposition: fixed
    title: "The new label caps lock existing over-cap tickets out of label edits, and bulk edits that touch them"
  - id: WR-R2-02
    severity: warning
    disposition: fixed
    title: "CR-API-01 stops new `labels: null` writes but repairs none, so a row poisoned before the deploy still 500s every list"
  - id: WR-R2-03
    severity: warning
    disposition: fixed
    title: "The app error boundary never resets and offers only a reload, so a render error at a URL is a dead end"
  - id: WR-R2-04
    severity: warning
    disposition: fixed
    title: "The lists now hide valid rows whenever a background refetch fails"
  - id: IN-R2-01
    severity: info
    disposition: deferred
    title: "`untrusted()` also rewrites legitimate text that only looks like a marker"
  - id: IN-R2-02
    severity: info
    disposition: deferred
    title: "Quick open swallows Enter even on a row the user chose with the arrow keys"
  - id: IN-R2-03
    severity: info
    disposition: deferred
    title: "The validation-code map is keyed by field name for every route, and two of its entries are now dead"
  - id: IN-R2-04
    severity: info
    disposition: accepted
    title: "Plan lists have no upper bound before the role check"
  - id: IN-R2-05
    severity: info
    disposition: accepted
    title: "Some malformed plan and close bodies are still 422 before 403"
  - id: IN-R2-06
    severity: info
    disposition: accepted
    title: "`assignees: null` changed from \"clear\" to 422, and the service still handles null"
  - id: IN-R2-07
    severity: info
    disposition: deferred
    title: "A hidden selection comes back when a cached query returns"
  - id: IN-R2-08
    severity: info
    disposition: deferred
    title: "Plan-mode edge cases with no feedback"
  - id: IN-R2-09
    severity: info
    disposition: fixed
    title: "The label caps are invisible in the contract"
  - id: IN-R2-10
    severity: info
    disposition: deferred
    title: "Test gaps around the new mechanisms"
---

# Phase 02 Review Disposition

Two review iterations. Iteration 1 (3 passes merged): 3 critical / 14 warning / 29 info. Iteration 2 (02-REVIEW-R2.md): all 17 confirmed resolved; 1 critical / 4 warning / 10 info new. Every critical and warning finding (22) is fixed with a regression test (02-REVIEW-FIX.md, 02-REVIEW-FIX-R2.md). Info: 2 fixed, 5 accepted, 32 deferred.

| ID | Severity | Disposition | Note |
|---|---|---|---|
| CR-API-01 | critical | fixed | fixed with regression test |
| WR-API-01 | warning | fixed | fixed with regression test |
| WR-API-02 | warning | fixed | fixed with regression test |
| WR-API-03 | warning | fixed | fixed with regression test |
| WR-API-04 | warning | fixed | fixed with regression test |
| WR-API-05 | warning | fixed | fixed with regression test |
| IN-API-01 | info | deferred | deferred: annotation hygiene; no behaviour impact. Revisit with Phase 3 tools. |
| IN-API-02 | info | deferred | deferred: creating next week's row on read is harmless (planned status) and idempotent. |
| IN-API-03 | info | deferred | deferred: badges self-correct on the next read; Monday-morning window only. |
| IN-API-04 | info | partly | partly addressed by WR-API-02 instruction rewrite; lead-only note deferred to Phase 3 MCP pass. |
| IN-API-05 | info | deferred | deferred: guide wording; next MCP-SETUP.md touch (Phase 3). |
| IN-API-06 | info | deferred | deferred: deactivated assignees are rare (9-person team); lead can reassign. Track for Phase 3 dashboard. |
| IN-API-07 | info | deferred | deferred: ticket deletion is rare; cascading history is acceptable until soft-delete is considered. |
| IN-API-08 | info | accepted | accepted: production has 0 tickets (Phase 1 audit), so there is nothing to backfill. |
| IN-API-09 | info | deferred | deferred: known gap in ARCHITECTURE.md (updated_at bump); revisit with Phase 3 activity views. |
| IN-API-10 | info | accepted | accepted: TEAM_TZ is fixed to Europe/Moscow (no DST) for this team; documented. |
| IN-API-11 | info | deferred | deferred: dead code / drift cleanup. |
| CR-UI-01 | critical | fixed | fixed with regression test |
| WR-UI-01 | warning | fixed | fixed with regression test |
| WR-UI-02 | warning | fixed | fixed with regression test |
| WR-UI-03 | warning | fixed | fixed with regression test |
| WR-UI-04 | warning | fixed | fixed with regression test |
| WR-UI-05 | warning | fixed | fixed with regression test |
| WR-UI-06 | warning | fixed | fixed with regression test |
| IN-UI-01 | info | deferred | deferred: over-broad invalidation is a perf nicety at 9 users. |
| IN-UI-02 | info | deferred | deferred to Phase 4 (GitHub refs) where #n semantics are decided. |
| IN-UI-03 | info | deferred | deferred: dead API cleanup. |
| IN-UI-04 | info | deferred | deferred: comment only. |
| IN-UI-05 | info | deferred | deferred: test hygiene. |
| IN-UI-06 | info | deferred | deferred: query/hash loss on the one-time /tickets/42 → UL-42 rewrite is cosmetic. |
| IN-UI-07 | info | deferred | deferred: switching weeks drops picks; low frequency. |
| IN-UI-08 | info | deferred | deferred: a weekly cycle never approaches 200 candidates-to-add on screen (assumption from UI-SPEC). |
| IN-UI-09 | info | fixed | fixed (543e384). |
| IN-UI-10 | info | deferred | deferred: pre-existing feature→feature import (EditTicket→MarkdownEditor); FSD lint ADR 0011. |
| CR-GAP-01 | critical | fixed | fixed with regression test |
| WR-GAP-01 | warning | fixed | fixed with regression test |
| WR-GAP-02 | warning | fixed | fixed with regression test |
| WR-GAP-03 | warning | fixed | fixed with regression test |
| IN-GAP-01 | info | deferred | deferred: UI links always emit canonical values. |
| IN-GAP-02 | info | deferred | deferred: slug cosmetics; branch still contains UL-n which is what Phase 4 matches. |
| IN-GAP-03 | info | deferred | deferred: parser trim parity; both sides reject what they don't accept. |
| IN-GAP-04 | info | deferred | deferred: two cheap cycle fetches per filter bar. |
| IN-GAP-05 | info | deferred | deferred: probes covered it manually this phase; add to migration tests next migration. |
| IN-GAP-06 | info | deferred | deferred: dedupe filter URL parsing in a UI refactor. |
| IN-GAP-07 | info | deferred | deferred: naming/comment drift. |
| IN-GAP-08 | info | deferred | deferred: test hygiene. |
| CR-R2-01 | critical | fixed | fixed with regression test |
| WR-R2-01 | warning | fixed | fixed with regression test |
| WR-R2-02 | warning | fixed | fixed with regression test |
| WR-R2-03 | warning | fixed | fixed with regression test |
| WR-R2-04 | warning | fixed | fixed with regression test |
| IN-R2-01 | info | partly | partly fixed in ab118e0 (<UntrustedDataView/> no longer rewritten); remainder accepted (escaping a lookalike is harmless). |
| IN-R2-02 | info | deferred | deferred: Enter on an arrow-selected row during a pending search; minor. |
| IN-R2-03 | info | deferred | deferred: validation-code map cleanup. |
| IN-R2-04 | info | accepted | accepted: request size is bounded by the server/proxy body limit; members get 403 after parse. |
| IN-R2-05 | info | accepted | accepted: malformed (non-list) bodies 422 before 403 leak nothing. |
| IN-R2-06 | info | accepted | accepted: assignees: null → 422 is stricter and documented; clients send [] to clear. |
| IN-R2-07 | info | deferred | deferred: hidden selection restore on cache return; minor. |
| IN-R2-08 | info | deferred | deferred: plan-mode edge-case feedback. |
| IN-R2-09 | info | fixed | fixed in b8ab8da (contract now documents the caps). |
| IN-R2-10 | info | deferred | deferred: test gaps noted for the next touch. |
