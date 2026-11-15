---
phase: "11"
slug: "db-schema-view"
status: secured
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
threats_total: 44
threats_closed: 44
accepted: 1
open_non_blocking: 0
asvs_level: 1
block_on: high
created: "2026-11-15"
audited_head: "ff09a9bd"
---

# Phase 11 — Security

> Per-phase security contract. The register was written at plan time: T-11-01..T-11-39 (T-11-17, T-11-26 and T-11-34 are unused numbers, not missing threats), plus one T-11-SC supply-chain row in each of the eight plans. The gsd-security-auditor checked every mitigation in the code on `feat/db-schema-view` (diff base fc16422b, HEAD ff09a9bd), after the review fixes WR-01..WR-04 and IN-01..IN-07 (11-REVIEW-FIX.md). Verdict: **SECURED**, 44/44 closed, 0 open.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Member-written Markdown → mermaid in the browser | Any ticket, comment, daily, agenda or Docs page may carry a ` ```mermaid ` fence | Untrusted diagram source; rendered SVG |
| GitHub (planktonic, public) → worker | Commits-by-path and contents API over `api.github.com`, token optional | `schema.prisma` text (untrusted), commit sha and time |
| Webhook push payload → refresh request | Push fields only compared against the configured repo, branch and path | Ref, file lists (never used as fetch targets) |
| Worker → generated Docs page | One writer, read-only on every app surface | Generated Markdown (erDiagram + tables) |
| Lead → Resync route | `require_lead` first, coalesced, 30 s floor | A request flag; status codes back |

## Threat Register (summary; per-row evidence in the auditor's report)

| Threat ID | Category | Component | Severity | Disposition | Status |
|-----------|----------|-----------|----------|-------------|--------|
| T-11-01 | EoP (XSS via fence) | mermaid strict config, SVG insert, rehype-sanitize | high | mitigate | closed |
| T-11-02 | Tampering (directive loosens config) | 12 `secure` keys incl. `layout`, `look` | high | mitigate | closed |
| T-11-03 | EoP (CSP weakened) | nginx.conf unchanged, lazy bundled chunk, no eval | high | mitigate | closed |
| T-11-04 | DoS (huge diagram) | 50,000 cap before load, debounce, stale-render guard | medium | mitigate | closed |
| T-11-05 | DoS (reload loses edit) | no `importWithRecovery`, code-block fallback | medium | mitigate | closed |
| T-11-06 | Info disclosure (ELK chunk) | `layout: dagre` secured, elk header falls back | low | mitigate | closed (browser check pending) |
| T-11-07 | DoS (parser ReDoS) | 512 KB cap before decode, linear parser | high | mitigate | closed |
| T-11-08 | Tampering (Markdown injection) | `md_cell` / `md_paragraph` / `code_span` escaping | medium | mitigate | closed |
| T-11-09 | Tampering (mermaid source) | quoted entities, pk/fk/uk suffix on names and types | medium | mitigate | closed |
| T-11-10 | Spoofing (header links) | repo + hex sha checked, path quoted | low | mitigate | closed |
| T-11-11 | Tampering (writes to generated page) | `_check_writable` after `require_lead` on REST and MCP | high | mitigate | closed |
| T-11-12 | Spoofing (team page under `generated/`) | `RESERVED_ROOTS` in `check_team_path`; writer refuses foreign pages | medium | mitigate | closed |
| T-11-13 | Tampering (migration 0023) | rebuild of `doc_pages` only, FKs off, rows/ids/links/triggers/FTS kept both ways | high | mitigate | closed |
| T-11-14 | Info disclosure (visibility) | team-only CHECK, `visible_clause`, sweep case | low | mitigate | closed |
| T-11-15 | DoS (oversized body) | `GENERATED_BODY_MAX` → `schema_page_too_long` | low | mitigate | closed |
| T-11-16 | Repudiation (authorless versions) | `Generator` label + commit sha in `source_ref` | low | accept | closed (accepted) |
| T-11-18 | Tampering / SSRF | settings validators, fixed API host, no redirects, `_quote_path`, sha-only ref | high | mitigate | closed |
| T-11-19 | Info disclosure (token) | header only, code-only errors, DEBUG caplog test | high | mitigate | closed |
| T-11-20 | DoS (hostile file) | size checked before decode, strict base64 and UTF-8 | high | mitigate | closed |
| T-11-21 | DoS (anonymous quota) | coalesced requests, fetch on change only, no retry after a rate limit | medium | mitigate | closed |
| T-11-22 | DoS (lock held during network) | claim committed first, session closed before GitHub, zero-sessions test | high | mitigate | closed |
| T-11-23 | Tampering (last good page) | `record_error` touches state only | medium | mitigate | closed |
| T-11-24 | Spoofing (planted page) | `page_path_taken`, reserved root | low | mitigate | closed |
| T-11-25 | EoP (`--file` in production) | refused before DB access | low | mitigate | closed |
| T-11-27 | Spoofing (UI under `generated/`) | `isReservedDocPath` in form, editor and DocView | low | mitigate | closed |
| T-11-28 | Repudiation (credit) | `Generator` + short sha in history and banner | low | mitigate | closed |
| T-11-29 | DoS (unparseable diagram) | goldens parsed by the real mermaid 12.2.0 | medium | mitigate | closed |
| T-11-30 | EoP (non-lead Resync) | `require_lead` first; authz and forced-change matrices | medium | mitigate | closed |
| T-11-31 | DoS (Resync loop) | coalescing, 30 s floor → 429, button disabled while pending | medium | mitigate | closed |
| T-11-32 | Info disclosure (status block) | booleans, public names, literal codes, sha and times only | medium | mitigate | closed |
| T-11-33 | Tampering (contract drift) | OpenAPI + generated client committed; CI contract job | low | mitigate | closed |
| T-11-35 | Info disclosure (docs) | key names only; no secrets in docs | medium | mitigate | closed |
| T-11-36 | Repudiation (no record) | ADR 0029, MIGRATIONS note, ARCHITECTURE deviation | low | mitigate | closed |
| T-11-37 | Tampering (operator `--file`) | runbook + CLI refusal | low | mitigate | closed |
| T-11-38 | Tampering (smoke on dev DB) | temp dir, own DB and attachments, fake secret, empty tokens | low | mitigate | closed |
| T-11-39 | Info disclosure (UAT notes) | commands and key names only; real GitHub check needs the lead's yes | low | mitigate | closed |
| T-11-SC ×8 | Tampering (supply chain) | `mermaid` exact 12.2.0, 116 lock entries all dated ≤ 2026-10-30, no new install scripts, lead approval recorded; no other package change | high | mitigate | closed |

## Accepted Risks Log

| Threat Ref | Rationale | Accepted By |
|---|---|---|
| T-11-16 | Generated versions have no author (`author_id` NULL); the commit sha is in `source_ref`, the UI and MCP credit `Generator`, and the commit in the product repository is the audit record. Only the worker and the dev CLI write the page; `--file` is refused in production. | plan 11-03 threat model, ADR 0029 |

## Notes from the audit (no new threat rows)

1. Three lazy chunks (`cynefin`, `cytoscape.esm`, `graph`) contain lodash's `Function("return this")()` fallback; it never runs in a browser (the `self` check short-circuits). No CSP change; the 11-08 console check confirms at runtime.
2. Mermaid `classDef` / `style` CSS is scoped under the SVG id and at-rules are dropped; `img-src 'self' blob:` blocks `url()` exfiltration.
3. An uncoded refresh failure (WR-01) logs the scheduler's traceback, which may include SQL parameters (public schema text, a sha), never the token. Pre-existing behaviour.
4. Doc drift: `docs/ARCHITECTURE.md` said "seven" error codes; there are nine after the review fixes (corrected after the audit).
5. The smoke script overrides every sensitive key; pydantic-settings may still read other keys from `api/.env`, whose values the script never reads or prints.

## Pending human checks (11-08 runbook, by the lead's choice at the end of the phase)

Check 3 (XSS probes and no CSP violation in the console) and the Network-tab check for T-11-06 add runtime confirmation to closed rows; they are not blocking.

## Audit Trail

| Date | Event | By |
|------|-------|----|
| 2026-11-14 | Register authored at plan time (11-01..11-08) | gsd-planner |
| 2026-11-15 | Review fixes WR-01..WR-04, IN-01..IN-07 | gsd-code-fixer |
| 2026-11-15 | Mitigations verified at ff09a9bd: SECURED, 44/44 closed, 0 open | gsd-security-auditor |
