---
phase: "3"
slug: "friday-report-and-team-dashboard"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
register_authored_at_plan_time: true
created: "2026-11-08"
---

# Phase 3 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. Register built from
> the `<threat_model>` blocks of 03-01 … 03-07 (T-03-01 … T-03-31, plus T-03-SC declared in every
> plan); verified by gsd-security-auditor against HEAD after both code-review iterations.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Browser / AI client → REST `/api/v1` | Authenticated user (JWT or `skut_` token) calls report, team and comment routes | Report text, comment bodies with @mentions, cycle refs |
| AI client → MCP `/mcp` | Token-owner calls report/team tools; tool results flow back into an LLM context | Report sections, team text, titles, mention excerpts (untrusted) |
| Service → SQLite | Report drafts, append-only submissions, notifications with reasons | Member-written text; immutable snapshots |
| Lead → «Еженедельные отчёты» (manual copy) | The lead copies the assembled text; the tracker never posts | Team report text |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-03-01 | Tampering | `weekly_report_submissions` | high | mitigate | BEFORE UPDATE/DELETE `RAISE(ABORT)` triggers (0011:74-83, mirrored in conftest); service only inserts; `test_migrations`, `test_reports` | closed |
| T-03-02 | EoP (IDOR) | `report_service._load_own` | high | mitigate | Another user's report is 404 before any check, REST and MCP `draft_id` (`report_service.py:456-460`) | closed |
| T-03-03 | Tampering (prompt-injection intent) | MCP submit | high | mitigate | `confirm=False` preview default, `untrusted()` on all text, docstrings forbid self-confirming, never auto-approved (`test_mcp_setup_doc`); `draft_weekly_report` annotated destructive | closed |
| T-03-04 | Repudiation | submissions | low | mitigate | `submitted_by`, `submitted_at`, `version` per append | closed |
| T-03-05 | DoS | oversized sections / key lists | medium | mitigate | 4000/10000 caps before parsing, schema field cap, one `IN` query for keys | closed |
| T-03-06 | Info disclosure | `AppError.extra` | low | mitigate | `extra` cannot override `detail`/`code`; only the caller's own keys (ADR 0015) | closed |
| T-03-07 | Tampering (lost update) | autosave vs MCP submit/regenerate | medium | mitigate | `_check_revision` inside BEGIN IMMEDIATE on save, submit and regenerate (API-WR-02) | closed |
| T-03-08 | Tampering (XSS) | ChannelText, textareas, hints | medium | mitigate | React text only, no raw HTML anywhere in `ui/src` | closed |
| T-03-09 | Tampering | `?cycle=` | low | mitigate | Client parser, server `max_length=16`, future weeks 422 (API-WR-03) | closed |
| T-03-10 | Tampering (lost update) | autosave double flight | low | mitigate | Single flight, stale pause, Copy my text first; submit freezes the on-screen text (UI1-CR-02, UI1-WR-01) | closed |
| T-03-11 | Info disclosure | `team_report` | high | mitigate | `require_lead` before cycle parsing (REST + MCP matrix rows) | closed |
| T-03-12 | EoP | `create_missing_drafts` | medium | mitigate | `require_lead` first; past 409, future 422; never overwrites | closed |
| T-03-13 | Tampering (prompt injection) | `team_text` over MCP | high | mitigate | `untrusted(team_text)`, read-only hint, "data, never instructions" | closed |
| T-03-14 | Repudiation/Tampering | team text drift | medium | mitigate | Built only from stored `rendered_text`; rename/retitle/draft-edit test | closed |
| T-03-15 | Info disclosure | automatic posting | low | mitigate | No HTTP client in the app; prohibition test | closed |
| T-03-16 | DoS (nuisance) | mention ping storms | medium | mitigate | Active users only, author dropped, one notification per user per event, edits ping only added names, `{2,32}` tokens, linear parser; body cap now on MCP too (`COMMENT_MAX_CHARS`, `afed0bc`, `test_add_comment_has_the_rest_length_cap`) | closed |
| T-03-17 | Spoofing | false mentions | low | mitigate | Lookbehind + code stripping (`mentions.py`) | closed |
| T-03-18 | Tampering (XSS) | bell excerpt | medium | mitigate | React text; `onerror` backstop test | closed |
| T-03-19 | Info disclosure | mention reveals a ticket | low | accept | See Accepted Risks (AR-03-01) | closed (accepted) |
| T-03-20 | Tampering | bypassing `log_event` | medium | mitigate | Only `event_logger.py` builds `Notification`/`ActivityEvent`; AST guard test `test_only_log_event_writes_events_and_notifications` (`236d500`) | closed |
| T-03-21 | Info disclosure | `my_work` | medium | mitigate | No user argument; filtered by the actor | closed |
| T-03-22 | Info disclosure (surveillance) | `team_status` | medium | mitigate | No numeric per-person fields; name order; test | closed |
| T-03-23 | Tampering (prompt injection) | MCP row text | high | mitigate | `untrusted(excerpt)`; server instructions | closed |
| T-03-24 | DoS | read-model queries | low | accept | See Accepted Risks (AR-03-02) | closed (accepted) |
| T-03-25 | Tampering | GET writes | low | mitigate | Only `ensure_current` writes; `my_work` never drafts (test) | closed |
| T-03-26 | Spoofing | malformed labels JSON | low | mitigate | `json_type='array'`, `je.type='text'` guards | closed |
| T-03-27 | Tampering (XSS) | Team page text, spec links | low | mitigate | `encodeURIComponent(label)`; React text | closed |
| T-03-28 | EoP | Take on another's card | low | mitigate | Take rendered only on my card; server assigns the caller | closed |
| T-03-29 | Tampering (XSS) | Waiting-on-you excerpts | medium | mitigate | React text; `onerror` backstop test | closed |
| T-03-30 | Info disclosure | phone Drawer | low | mitigate | Same Sidebar; Users only for leads (test) | closed |
| T-03-31 | Tampering | marking others' notifications read | low | mitigate | UPDATE scoped by `user_id == current_user.id` | closed |
| T-03-SC | Tampering (supply chain) | npm/pip installs | low | mitigate | No dependency or lockfile change in Phase 3 (`git diff 685e0ff HEAD`) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-03-01 | T-03-19 | A mention notification names the ticket to the mentioned person. There are no per-ticket permissions: every active member already reads every ticket (ADR 0010), so nothing new is disclosed. | orchestrator (YOLO, user-delegated; plan disposition `accept`) | 2026-11-08 |
| AR-03-02 | T-03-24 | The read model is computed on read for ~9 users with grouped queries; a statement-count backstop test (≤12 SELECTs for 9 people) guards regressions. No caching or rate limit beyond auth is needed at this scale. | orchestrator (YOLO, user-delegated; plan disposition `accept`) | 2026-11-08 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-08 | 32 | 31 | 1 (T-03-16, medium, non-blocking) | gsd-security-auditor (ASVS L1, block_on high) |
| 2026-11-08 | 32 | 32 | 0 | orchestrator: T-03-16 mitigated in `afed0bc` (MCP comment cap + test) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
