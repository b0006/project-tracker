---
phase: "2"
slug: "weekly-cycles-and-ticket-keys"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-11-07"
---

# Phase 2 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. The register text is copied from the six PLAN.md `<threat_model>` blocks. Mitigations that changed during code review are marked **Post-review**. File:line evidence and the covering tests for each threat are in the gsd-security-auditor verdict (2026-11-07, verdict SECURED). Three threats found by code review were added as T-02-R1..R3.

---

## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| client → REST path params | `ticket_ref` and query strings are attacker-controlled text |
| ticket/comment authors → AI client | user-authored text reaches a model through MCP results and can carry instructions |
| MCP guide → team's clients | the guide's autoApprove lists decide which tools run without a human prompt |
| server search snippets → DOM | FTS snippets embed user-authored ticket and comment text with `<b>` markers |
| URL `:ref` → page | any string can be typed into `/tickets/:ref` |
| server branch_name → clipboard → shell | the copied command is pasted into a terminal |
| member → lead-only close (REST and MCP) | MCP bypasses FastAPI dependencies, so authorization must sit in the service |
| any GET → lazy write | reads can now close cycles and move tickets |
| migration → production DB | 0009 alters `tickets`, which carries the FTS triggers |
| PyPI → CI/image | two new pinned packages |
| member → lead-only plan (REST and MCP) | MCP bypasses FastAPI dependencies |
| two members → one ticket | concurrent takes on the same row |
| AI client → plan/take/update with model-supplied flags | prompt-injected text could push a model to pass `apply=true` |
| query string → list filter | `?cycle=` is user input |
| URL params → Plan mode | `?plan=1&add=…&remove=…` can be pasted by anyone |
| UI role gate → server | hidden lead controls are a convenience; the server decides |
| server ticket and cycle text → DOM | titles and keys render in tables and modals |
| URL `?cycle=` → API | any value can be typed into the filter |
| event payloads → DOM | payload strings (cycle keys, titles in older kinds) render in three lists |
| UI lead links → Plan mode | links are visible only to leads; the server decides |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-02-01 | Denial of service | `parse_ticket_ref` on REST paths and MCP args | medium | mitigate | ASCII `[0-9]{1,9}`, prefix and trim only, `Path(max_length=32)`; a 20-digit or Unicode ref is a 422 `invalid_ticket_key`, never an `OverflowError` 500 (parametrized tests) **Post-review:** Path max_length removed (WR-API-01); the parser's 1–9 ASCII digit cap is the guard. | closed |
| T-02-02 | Tampering | prompt injection in ticket bodies, comments, titles, filenames and history payloads | high | mitigate | `untrusted()` wraps every user-authored long text in MCP results, neutralises opening and closing marker variants in any case or spacing; the instructions say the content is data; tested with an injection string **Post-review:** linear-time scan (CR-R2-01), NFKC lookalikes (WR-API-03), label caps (WR-R2-01); instructions cover all people-written text (WR-API-02). | closed |
| T-02-03 | Elevation of privilege | guide autoApprove lists | high | mitigate | `test_mcp_setup_doc.py` fails if any write tool appears in an autoApprove/alwaysAllow array; the guide says write tools are never auto-approved | closed |
| T-02-04 | Tampering | `branch_name` copied into a shell | medium | mitigate | the slug is restricted to `[a-z0-9-]` server-side; a property test asserts the whole value matches `^(feat | closed |
| T-02-05 | Information disclosure | search exact hit | low | accept | Same audience as the ticket itself (every authenticated member); no new data is exposed | closed (accepted) |
| T-02-06 | Spoofing | MCP identity when parsing args | medium | mitigate | `_actor(db)` stays the first statement of every tool; the forced-change matrix (`test_forced_change.py`) covers every tool automatically | closed |
| T-02-07 | Tampering (XSS) | `widgets/QuickOpen` snippet rendering | high | mitigate | Snippets are split on the `<b>`/`</b>` markers into React text and `<Text strong>` nodes, never set as HTML; a held-out test with `<img src=x onerror=…>` asserts no img element; the enforced CSP stays the second layer | closed |
| T-02-08 | Tampering | `CopyBranchButton` clipboard command | medium | mitigate | The UI copies the server's `branch_name` unchanged; 02-01 restricts it to `[a-z0-9/-]` and tests that; the UI never concatenates a title | closed |
| T-02-09 | Spoofing | `/tickets/:ref` URL rewrite | low | mitigate | `parseTicketRef` rejects anything but a key or number before any request; the replace target is the server's `key` for the loaded ticket, so the rewrite can only point at `/tickets/UL-{n}` | closed |
| T-02-10 | Elevation of privilege | `cycle_service.close_cycle` via REST and MCP | high | mitigate | `require_lead(actor)` is the first statement, before key parsing and lookup; `LEAD_ONLY_REST` (Task 3) and `LEAD_ONLY_MCP` (Task 4) rows; a member gets `forbidden` even for `abc` | closed |
| T-02-11 | Denial of service | lazy close inside any cycle-aware GET | medium | mitigate | The loop is bounded by the number of stale cycles; each due cycle closes once and commits; when nothing is due it costs two indexed queries; BEGIN IMMEDIATE + busy_timeout serialise first requests; the repeat test proves there is no second close | closed |
| T-02-12 | Tampering | migration 0009 on production `tickets` | high | mitigate | Raw `ALTER TABLE … ADD COLUMN … REFERENCES` (no table rebuild), no batch mode; the 0009 test proves the triggers, rows and MATCH survive; tested downgrade; deploy backup | closed |
| T-02-13 | Repudiation | system-actor carry events | low | mitigate | Lazy carry events record `actor_id` NULL and show as "Tracker"; a manual early close records the lead as actor; the payload `reason` says why | closed |
| T-02-14 | Information disclosure | cycle history and lists | low | accept | Same audience as the tickets (every authenticated member); no per-person metrics are computed | closed (accepted) |
| T-02-15 | Tampering | concurrent first requests creating two active cycles | medium | mitigate | Partial unique index `uq_cycles_one_active` plus `uq_cycles_iso_week`; close is flushed before activate; file-DB concurrency test | closed |
| T-02-16 | Elevation of privilege | `cycle_service.plan_cycle` | high | mitigate | `require_lead(actor)` first; authz matrix rows on REST and MCP; a member gets `forbidden` even for a bad key or a missing ticket | closed |
| T-02-17 | Tampering | concurrent take, or taking someone's ticket | high | mitigate | BEGIN IMMEDIATE serialises writers and the service re-reads assignees inside the transaction; `already_taken` for any existing owner; take assigns only the caller; file-DB race test with one winner | closed |
| T-02-18 | Denial of service | bulk plan payloads | medium | mitigate | `max_length=200` per list (Pydantic and the service for MCP), dedup, one short transaction; malformed refs fail fast with 422 **Post-review:** cap enforced in cycle_service after require_lead (WR-API-01); body bounded by nginx. | closed |
| T-02-19 | Tampering (intent spoofing) | prompt injection pushing `plan_cycle(apply=true)` / `take_ticket` | high | mitigate | Preview is the default; the untrusted-data wrapping and instructions from 02-01; lead-only scope; the guide forbids auto-approving `plan_cycle`, `close_cycle`, `take_ticket` and `update_ticket` (doc test) | closed |
| T-02-20 | Tampering | auto-add moving tickets implicitly | medium | mitigate | Only a transition into IN_PROGRESS triggers it; tested negative transitions; every move is a CYCLE_CHANGE event with reason `auto_add` in the ticket history | closed |
| T-02-21 | Information disclosure | `?cycle=` filter | low | accept | Filters the same tickets every member can already list | closed (accepted) |
| T-02-22 | Elevation of privilege | Plan / Close controls | medium | mitigate | `selectIsLead` hides them, `usePlanMode` ignores `?plan=1` for members, and the server's `require_lead` returns `forbidden` (02-03/02-04 authz matrix); a demoted lead's toast and re-render are tested | closed |
| T-02-23 | Tampering | crafted `add`/`remove` URL params | low | mitigate | The UI sends them as refs only; the server parses each with `parse_ticket_ref` (422 on malformed) and the review modal shows exactly what the server will do before anything applies **Post-review:** invalid/conflicting URL picks dropped client-side with a warning (WR-UI-03); Apply sends the stored previewed request (WR-UI-01). | closed |
| T-02-24 | Tampering (XSS) | titles and keys in tables, modals and history | low | mitigate | Rendered as React text (no raw HTML); the enforced CSP from Phase 1 stays | closed |
| T-02-25 | Tampering | `?cycle=` filter value | low | mitigate | Passed through as a query param; the server validates it (422 `invalid_cycle_key`) and the UI shows the warning Alert with "Show all tickets" | closed |
| T-02-26 | Tampering (XSS) | `describeEvent` payload text | low | mitigate | Summaries are plain strings rendered as React text, never HTML; cycle keys come from the server | closed |
| T-02-27 | Elevation of privilege | ticket-page lead plan links | low | mitigate | Hidden unless `selectIsLead`; Plan mode itself is lead-gated and the plan endpoint is `require_lead` on the server | closed |
| T-02-SC | Tampering | npm/pip installs | low | mitigate | No package is added in this plan; `uv lock --check` stays green and `ui/package-lock.json` is untouched | closed |
| T-02-R1 | Tampering / spoofing | `/cycles/:key` route param → API path (found by code review, CR-UI-01) | high | mitigate | `parseCycleRef` validates before any query; generated paths encode keys; app error boundary (`AppErrorBoundary`, resets on navigation). Tests: `CyclesPage.test.tsx`, `AppErrorBoundary.test.tsx`; browser UAT test 16 | closed |
| T-02-R2 | Spoofing / integrity | `UL-n` key reuse after deleting the newest ticket (found by code review, CR-GAP-01) | high | mitigate | Migration 0010 `ticket_key_watermark` + explicit id assignment in `ticket_service.create_ticket` (UPSERT … RETURNING inside BEGIN IMMEDIATE). Tests: `test_ticket_key_watermark.py`, `test_migrations.py` | closed |
| T-02-R3 | Denial of service | `untrusted()` regex on 100k-char bodies (found by review iteration 2, CR-R2-01) | high | mitigate | Linear scan with a 64-char window; 12 adversarial inputs < 200 ms in `test_mcp_untrusted.py`; measured 0.2–22 ms locally | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low. Only open threats at or above workflow.security_block_on (high) count toward threats_open.*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-02-01 | T-02-05 | The search exact-hit for a `UL-n` key returns only fields any authenticated member can already list; search requires auth (REST `get_current_user`, MCP `_actor`). | orchestrator (YOLO, plan-time disposition; auditor verified the premise) | 2026-11-07 |
| AR-02-02 | T-02-14 | Cycle routes are authenticated and summaries hold aggregate counts only, with no per-person metrics. The audience is the same 9-person team. | orchestrator (YOLO; premise verified) | 2026-11-07 |
| AR-02-03 | T-02-21 | `?cycle=` only narrows the auth-gated `/tickets` list and is validated by `parse_cycle_key`; it reveals no new data. | orchestrator (YOLO; premise verified) | 2026-11-07 |

Residual limits, informational and outside the declared mitigations:
- `untrusted()` does not catch lookalikes outside NFKC (`‹`, `〈`, a Cyrillic `а`), nor more than about 60 characters of spacing inside a marker. The server instructions declare every piece of people-written text as data either way.
- List-row titles, labels and names reach the model unwrapped by design.
- A plan body whose `add`/`remove` is not a list is rejected with 422 before the role check. Nothing is disclosed.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-07 | 31 | 31 | 0 | gsd-security-auditor (ASVS L1, block_on high), verdict SECURED; T-02-R1..R3 added by the orchestrator from code review |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-07
