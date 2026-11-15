---
status: complete
phase: 11-db-schema-view
source: [11-VERIFICATION.md, 11-uat-runbook.md]
started: 2026-11-15T03:00:00Z
updated: 2026-11-15T03:18:27Z
run_by: Claude in the desktop app's built-in browser, with the lead's yes on 2026-11-15 ("Да, проверяй"), on a throwaway local UAT stack (its own SQLite in the session scratchpad, no production, no tokens). Checks 4 and 5 made public anonymous reads of api.github.com (allowed by that yes).
---

## Current Test

[testing complete]

## Tests

### 1. The generated page at 320 px and desktop, light and dark
expected: header names the source; the ER diagram draws in both themes and scrolls only inside its box; the page never scrolls sideways; tables in their boxes; `Generated` tag; the lead sees History but no Edit/More; a member can comment; Show source reveals the text
result: pass
evidence: fixture page (`--file`): header "Generated from the local file planktonic_sample.prisma", 9 models / 3 enums; diagram SVG 1421 px wide inside a 508 px box (desktop) and a 272 px box (320 px) with `overflow-x: auto`; document scroll width = viewport at 320 px; no table overflows the page; light and dark both legible (screenshots); no Edit/More buttons for the lead, History shown; "Show source" present. As uat-member (REST): GET the page 200 (`source: generated`, team), comment 201, PUT 403 `forbidden`.

### 2. The draft-style team page and mermaid in comments and tickets
expected: all four diagrams draw; preview calm; comments and versions work (DBV-05)
result: pass
evidence: `product/db-schema` (Step E body, Cyrillic labels, self relation, `}o--o{`) draws with "пишет", "ответ на", "состоит в" in the SVG; a doc comment flowchart, a ticket description flowchart and a ticket comment flowchart all draw (2 SVGs on the doc page, 2 on the ticket); an edit made a second version. Not checked by hand: the "calm" feel of the editor preview while typing (covered by the 250 ms debounce unit tests).

### 3. The fallbacks and the XSS probes
expected: broken → code + "Diagram could not be rendered."; big → "This diagram is too large to draw." without loading; no alert, no injected element, no CSP violation; no `elk` request
result: pass
evidence: on a ticket with four probe comments: 1 "could not be rendered", 1 "too large to draw"; the `%%{init: securityLevel: loose}%%` + `<img onerror>` label + `click … javascript:` probe and a front-matter probe (`securityLevel: loose`, `layout: elk`, `<img onerror>`) drew 2 plain flowcharts: 0 alerts (window.alert hooked), 0 `img`/`image` elements in any SVG, 0 `on*` or `javascript:` attributes, the clicked node's `<a>` has no href (the label shows as text); no request with `elk` in its name; no CSP message in the console. Caveat: this ran on the Vite dev server, which does not send the nginx CSP header; the production build's no-`eval` grep and the unchanged `ui/nginx.conf` cover CSP.

### 4. The `/github` DB schema line and Resync schema
expected: line shows the last result; one press queues (checking…, button disabled), a second adds nothing; the outcome shows; Scheduled jobs lists "DB schema page"; wraps at 320 px
result: pass
evidence: off variant (`DB_SCHEMA_REPO` empty): "DB schema page: off. Set DB_SCHEMA_REPO on the server to generate it." and the jobs card says "Off". Networked variant: two quick presses → "Schema check queued.", "checking for changes…", button disabled; the worker ran exactly one request (`r:1`) → `unchanged (f9055f3)`; the line then read "up to date with apps/api/prisma/schema.prisma at f9055f3 … Open the page". A third press right after → 429 `rate_limited` (30 s floor); a member → 403 `forbidden`. At 320 px the card wraps with no page overflow.

### 5. One real anonymous check against planktonic
expected: `updated` with planktonic's commit; the page shows the empty state; a second run `unchanged`
result: pass
evidence: the worker's nightly run (`n:2026-11-15`, after 03:00 MSK) fetched planktonic anonymously: `db schema: updated (f9055f3)`; the page title became "Database schema (planktonic)", header links to the file and commit f9055f3, "0 models · 0 enums", and "No models yet in `apps/api/prisma/schema.prisma` at `f9055f3`."; the following Resync run → `unchanged`. (Run by the worker job, not the CLI; same code path.)

### 6. The generated page over MCP
expected: `get_doc` returns `source: generated`, author Generator, body in untrusted markers; `list_docs` lists it; `save_doc` → `doc_read_only`
result: pass
evidence: local MCP (streamable HTTP, a local `skut_` token for uat-lead): 37 tools; `get_doc` not an error, `generated`, `Generator`, `untrusted` all present; `list_docs` includes `generated/db-schema` as `generated`; `save_doc` errors "…the tracker refreshes this page. (code: doc_read_only)".

## Summary

total: 6
passed: 6
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

None for Phase 11.

## Found in passing (not Phase 11)

- `ui/src/widgets/DocView/DocView.tsx:592-593`: `LinkedFromSection` and `CommentsSection` are siblings with the same `key={page.id}`, so React logs "Encountered two children with the same key" on every doc page (since Phase 5, commit 7c1c7506). Harmless today; a one-line fix (distinct keys). Follow-up.
- Rendering in a hidden browser pane is slow (background-tab timer throttling): diagrams appeared after several seconds; not a product issue.
