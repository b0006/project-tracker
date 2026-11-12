---
phase: "8"
slug: "sub-lead-ticket-assignment"
status: secured
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
threats_total: 36
threats_closed: 36
accepted: 2
open_non_blocking: 0
asvs_level: 1
block_on: high
created: "2026-11-12"
audited_head: "0c9921df"
---

# Phase 8 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. The register was written at plan time (T-08-01..T-08-28, plus the T-08-SC supply-chain row that each of the five plans carries). The gsd-security-auditor checked every mitigation in the code on `feat/sub-lead-assign` (diff base 4744b2ef, HEAD 0c9921df), including the code that WR-01, WR-02, IN-01, IN-04, IN-05 and IN-08 changed after the plans (08-REVIEW.md fix status). Seven extra rows (T-08-A1..A7) cover surface the plans did not register.

Counts: 29 register rows (27 mitigate, 2 accept), all CLOSED. 7 audit rows: 6 CLOSED, 1 OPEN and non-blocking (low, below `block_on: high`). `threats_closed` (35) includes the 2 accepted rows. `threats_open` (0) counts only open rows at or above `high`.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| REST client → `ticket_service` | A signed-in member sends any `assignees` list in a create, patch or bulk body (`get_current_user`, forced-change gate) | user ids |
| MCP client → `ticket_service` | An AI client using a member's token sends usernames that resolve to ids. MCP bypasses FastAPI dependencies; `_actor(db)` comes first | usernames |
| REST client → `user_service.update_profile` | Any signed-in user may PATCH their own row. Self-edits skip `require_lead` unless the body has a lead-only key | `can_assign` |
| server → client (`UserResponse`, `whoami`) | The flag is shown to the team and to AI clients | `can_assign`, `can_assign_others` |
| browser → REST (Users page, ticket pickers, bulk bar) | The UI builds `PATCH /users/{id}` and `assignees` lists from its cache. The UI is not trusted for authorization | ids |
| deploy → DB | Migration 0021 runs while the 0020 release still serves | schema |
| repo docs → in-app Docs and AI clients | `docs/ARCHITECTURE.md`, `docs/adr/` and `_docs/MCP-SETUP.md` are bundled and synced | text |

---

## Threat Register

### Plans 08-01 .. 08-05 (register at plan time)

| threat_id | category | severity | disposition | status | evidence |
|-----------|----------|----------|-------------|--------|----------|
| T-08-01 | Elevation of privilege | high | mitigate | CLOSED | Rule `api/src/services/authz.py:58-68` (`ensure_assignment_allowed`: symmetric set difference minus `actor.id`, 403 `forbidden`) with `can_assign_others` :48-55. Called only in services: `api/src/services/ticket_service.py:191` (create) and :401-404 (update, when `"assignees" in patch`). Every REST and MCP adapter reaches it: REST create/patch/bulk `api/src/api/v1/tickets.py:163,201,244`; MCP `api/src/mcp_server/tools/tickets.py:544,635`. The only `TicketAssignee` writers are `ticket_service.py:93,218` (grep). Tests: `test_authz_matrix.py:706` `test_assignment_rule` (45 cases: rest_create, rest_patch, rest_bulk, mcp_create and mcp_update × member, sub-lead and lead); `test_sub_lead.py:66` (tracer), :174 |
| T-08-02 | Tampering | medium | mitigate | CLOSED | Create: the rule is the first statement, `ticket_service.py:191`, before `check_labels` :193 and `_next_ticket_id` :198. Update: :401-404 runs before labels, phase, tz, `ensure_current` (:422) and any write. A refusal raises before any flush, and the adapters do not commit (`get_db` closes without a commit; `core/db.py:71-73`). Tests: `test_sub_lead.py:174` (no row, and the next id is the very next one), `test_sub_lead.py:66` (no ASSIGNEE_CHANGE event, notification count unchanged), `test_authz_matrix.py:706` (`_ticket_total` unchanged on a refused create) |
| T-08-03 | Denial of service | medium | mitigate | CLOSED | The check runs only when `"assignees" in patch` (`ticket_service.py:401`). The D-04 caller audit is recorded in `08-01-SUMMARY.md:141-160`: GitHub, cycle carry-over, the ТЗ importer and remove send no `assignees`; the roadmap importer sends `[]`; `take_ticket` sends `[actor.id]` only on an unowned ticket (`cycle_service.py:676-681`). Tests: `test_authz_matrix.py:875` (a member still takes), :833 (SYSTEM sets anyone). Full suite: 5652 passed plus the one fixed `test_wip.py` case (08-REVIEW fix-status run) |
| T-08-04 | Elevation of privilege | low | mitigate | CLOSED | `authz.py:55` (`is_lead(actor) or bool(actor.is_active and actor.can_assign)`); `is_lead` requires `is_active` (`authz.py:36-37`). Deactivated users cannot authenticate (`mcp_server/auth.py:72`). Tests: `test_sub_lead.py:128` (an inactive flagged member and an inactive lead are refused), :138 (IN-04: the rule uses `is_lead` itself) |
| T-08-05 | Tampering | medium | mitigate | CLOSED | `api/src/tests/conftest.py:296` (`_mk_user(..., can_assign: bool = False)`). Sub-leads only through the opt-in `sub_lead` fixture or `_make_sub_lead`. Tests that act as a plain member keep asserting refusals (`test_authz_matrix.py:706`) |
| T-08-06 | Denial of service | medium | mitigate | CLOSED | `api/alembic/versions/0021_sub_lead.py:33-42`: a plain `op.add_column("users", ...)` with `server_default=sa.false()`, no batch mode, `tickets` and `comments` untouched; the downgrade is a `drop_column`. Model `api/src/models/user.py:42-45` has the same server default. Test: `test_migrations.py::test_sub_lead_migration_adds_and_drops_can_assign` (existing row is 0, triggers and FTS kept, downgrade/upgrade round trip) |
| T-08-07 | Elevation of privilege | high | mitigate | CLOSED | `api/src/services/user_service.py:65` (`LEAD_ONLY_KEYS` includes `can_assign`). `:554-555`: `require_lead` runs whenever the body has a lead-only key, even on your own row, before the lookup (:556). Write at :615-617. Tests: `test_authz_matrix.py:558` (IN-08: a member granting and a sub-lead clearing their own flag are 403, DB unchanged); `test_sub_lead.py:263,272` |
| T-08-08 | Elevation of privilege | high | mitigate | CLOSED | `require_lead` is unchanged in `set_role` and every lead-only service. Tests: `test_authz_matrix.py:534` (every `LEAD_ONLY_REST` case as a sub-lead, the `can_assign` row included), :542 (`LEAD_ONLY_REST_BY_ID`), :550 (every `LEAD_ONLY_MCP` tool), :575 (a sub-lead's own role over REST and MCP) |
| T-08-09 | Elevation of privilege | high | mitigate | CLOSED | The rule is in `ticket_service` (T-08-01), so MCP `create_ticket` and `update_ticket` reach it (`tools/tickets.py:544,635`). No MCP or CLI writer of the flag: `can_assign` appears in no file under `api/src/mcp_server/tools/users.py` or `api/src/cli.py` (grep), and `meeting_service.py:1868`'s `setattr` is restricted to `PREF_COLUMNS` (:1826-1830). Tests: `test_authz_matrix.py:706` (mcp_create and mcp_update cases), `test_sub_lead.py:356` |
| T-08-10 | Tampering | medium | mitigate | CLOSED | `api/src/api/v1/tickets.py:185-204`: one transaction, `update_ticket` per item (the rule per item), one `commit` at :203. A refusal propagates and the session closes without a commit. Tests: `test_authz_matrix.py:850` (the first item alone is allowed, the second is refused, nothing written), :863 |
| T-08-11 | Elevation of privilege | medium | mitigate | CLOSED | `UserCreateRequest` has no `can_assign` (`schemas/user.py`; the only request field is `UserPatchRequest.can_assign` at :86). The model default is false. Registration does not set it (grep). Test: `test_sub_lead.py:291`. The silent drop of the extra key is IN-03 (accepted, not a security gap: the default is the safe direction) |
| T-08-12 | Tampering | low | mitigate | CLOSED | `api/src/schemas/user.py:86` (`can_assign: bool = Field(default=None)`: absent leaves it out under `exclude_unset`, `api/v1/users.py:179`; an explicit null fails bool validation). Test: `test_sub_lead.py:285` (422, flag unchanged) |
| T-08-13 | Repudiation | low | mitigate | CLOSED | `user_service.py:626` `log.info("user %s can_assign set to %s by %s", target.id, target.can_assign, actor.id)`, only on an effective change (:615-618): ids and a boolean, no names. Test gap (non-blocking): no test asserts the line (no `caplog` case) |
| T-08-14 | Information disclosure | low | accept | CLOSED (accepted) | AR-01 below. Verified: `whoami` adds the fields to `me` only (`tools/tickets.py:187-194`), and teammates stay `{id, username, name}` (`test_sub_lead.py:353`) |
| T-08-15 | Elevation of privilege | low | mitigate | CLOSED | The user row is read from the DB on every request: JWT `core/deps.py:135`, API token `deps.py:100`, MCP `mcp_server/auth.py:70`. Test: `test_sub_lead.py:233` (same access token: the next request after the grant is allowed, the next after the removal is 403) |
| T-08-16 | Elevation of privilege | medium | mitigate | CLOSED | The Users page route is wrapped in `<RequireLead>` (`ui/src/app/providers/router/AppRouter.tsx:155-161`). The server gate `LEAD_ONLY_KEYS` (T-08-07) refuses any non-lead whatever the UI does (`test_authz_matrix.py:534,558`) |
| T-08-17 | Tampering | low | mitigate | CLOSED | `ui/src/features/UserAdminActions/UserAdminActions.tsx:281` (an inactive row gets only Reactivate), :290 (your own row: no toggle), :307 (`...(isLead ? [] : [subLeadItem])`, never on a lead row). Tests: `UserAdminActions.test.tsx:310` (lead row), :318 (own row), :328 (deactivated row) |
| T-08-18 | Information disclosure / XSS | low | mitigate | CLOSED | Names go into JSX text and template strings passed to antd `modal.confirm` / `message` (`UserAdminActions.tsx:199-220`; `TicketSidebar.tsx` Tag children). There is no `dangerouslySetInnerHTML` or `innerHTML` in any changed UI file (grep over UserAdminActions, EditTicket, CreateTicket, BulkActions, entities/User, entities/Ticket/lib, Header, UsersPage, SettingsPage). Existing literal-text test `UsersPage.test.tsx:448` |
| T-08-19 | Spoofing | low | accept | CLOSED (accepted) | AR-02 below. Verified: the flag is re-read on every request (T-08-15), and the UI refetches `/auth/me` on a picker-path `forbidden` (T-08-24) |
| T-08-20 | Elevation of privilege | medium | mitigate | CLOSED | The server rule is the guard on every surface (T-08-01, T-08-09). The UI only hides controls, through `selectCanAssignOthers` (`ui/src/entities/User/model/selectors.ts:16-25`): `TicketSidebar.tsx:391`, `CreateTicketModal.tsx:94,144`, `BulkActions.tsx` picker. Tests: `selectors.test.ts:21-51` |
| T-08-21 | Tampering | low | mitigate | CLOSED | Since WR-02 a member's body is the server's fresh list plus or minus only the viewer: `TicketSidebar.tsx:314`, `BulkActions.tsx:109-113`, `entities/Ticket/api/ticketApi.ts` `useReadFreshTickets` (`forceRefetch`). If it is still stale, the server answers 403 and writes nothing (T-08-01/02), and the UI reloads the ticket and list with the stale copy (`TicketSidebar.tsx:255-266`, `BulkActions.tsx:73-80`). Change from the plan: the member path no longer refetches `/auth/me`; the refetch stays on the picker path (T-08-24). Tests: `TicketSidebar.test.tsx:721,735,747,775`; `BulkActions.test.tsx:173,198` |
| T-08-22 | Tampering | medium | mitigate | CLOSED | `BulkActions.tsx:95-96` (only tickets the member is not on, or is on, are sent; unchanged tickets are left out), :109-113 (per-ticket body = fresh list ± me). The server keeps the batch all-or-nothing (T-08-10). Tests: `BulkActions.test.tsx:116,129,138,149,173` |
| T-08-23 | Repudiation | low | mitigate | CLOSED | `BulkActions.tsx:62-88` (`send`: every bulk patch in try/catch with a mapped toast, `onDone` only on success, selection kept). Tests: `BulkActions.test.tsx:198,224,257,276` |
| T-08-24 | Spoofing | low | mitigate | CLOSED | A `forbidden` on the picker path refetches `/auth/me`: `BulkActions.tsx:81-83`, `TicketSidebar.tsx:268-275`, `CreateTicketModal.tsx:105-110`. Tests: `BulkActions.test.tsx:257` (once, no fresh read), `TicketSidebar.test.tsx:757` (a sub-lead whose flag was removed drops to the member controls), `CreateTicketModal.test.tsx:170` |
| T-08-25 | Tampering / misuse | low | mitigate | CLOSED | The rule and `(code: forbidden)` are in `_docs/MCP-SETUP.md:107,217-218`, and in the server instructions (`mcp_server/server.py:80-83`) and tool docstrings (`tools/tickets.py:515-517,586-589`). The autoApprove list (`MCP-SETUP.md:29`) is unchanged and read-only. Tests: `test_mcp_setup_doc.py:61,69` (ran green) |
| T-08-26 | Information disclosure | medium | mitigate | CLOSED | A scan of the Phase 8 diff over `docs`, `_docs`, `CHANGELOG.md`, `CLAUDE.md`, `api/src` and `ui/src` finds no secrets or token values, and no teammate names (the sub-leads are not named). The ADR's `deciders: Andrew (lead), Claude` follows the convention of 26 of 27 ADRs |
| T-08-27 | Denial of service | medium | mitigate | CLOSED | `ui/src/shared/lib/docAnchor.cases.json` gains the ADR 0026 case. Tests run in this audit: `test_doc_outline.py`, `test_docs_bundle.py`, `test_docs_sync.py` (145 passed), UI `docAnchor` (77 passed) |
| T-08-28 | Repudiation | low | mitigate | CLOSED | `docs/adr/0026-sub-lead-can-assign-flag.md` (Decision, the order D-13, "amends ADR 0010"); `docs/adr/README.md` index row; `docs/ARCHITECTURE.md:376` (the row-dependent exception), :408 (rule 34), :489 (Deviations line names ADR 0026) |
| T-08-SC (08-01..08-05) | Tampering | high | mitigate | CLOSED | `git diff --name-only 4744b2ef..HEAD` lists no `api/pyproject.toml`, `api/uv.lock`, `ui/package.json`, `ui/package-lock.json`, Dockerfile or compose file. Only installed exports are used (`TeamOutlined`, `UserAddOutlined`, `UserDeleteOutlined`, antd `Checkbox`/`Flex`) |

### Audit-found surface (not in the plan register)

This surface arrived with the post-review fixes (WR-01, WR-02, IN-01) or the CLI seed change, after the plans were written. Each row is an `unregistered_flag`.

| threat_id | category | severity | disposition | status | evidence |
|-----------|----------|----------|-------------|--------|----------|
| T-08-A1 | Elevation of privilege / Tampering: `_check_assignable` checks only the ids a patch adds, so an inactive or system id already on the ticket stays; could one be re-added? | low | mitigate | CLOSED | `ticket_service.py:97-120` filters `is_active` and `is_system`. Update passes `after - current` (:404), and create passes every id (:192). The rule runs first (:191, :403), so a plain member's added set can only be `{self}`. Removing and re-adding in one request is impossible (set semantics), and a re-add in a later request is an addition and is checked. `current` is the relationship loaded in the same BEGIN IMMEDIATE transaction, with no active filter (`models/ticket.py:51-55`); bulk refreshes it after each item (`ticket_service.py:472`). Tests: `test_authz_matrix.py:782` (adding a deactivated person: REST patch, bulk and create 400; MCP update and create "Unknown user"), :770 (keeping one is fine), `test_github_system_user.py:306` (the system id is 400 for a lead, 403 for a member). Keeping an inactive id is the WR-01 design |
| T-08-A2 | Information disclosure / Elevation of privilege: MCP `update_ticket` resolves a deactivated username when its id is on the ticket | low | mitigate | CLOSED | `tools/tickets.py:134-136`: the fallback accepts a match only when `kept.id in keep_ids` (the ticket's current assignees, :618). `get_user_by_username_ci` keeps `exclude_system=True` (`user_service.py:118,129-130`), so the `github` account never resolves. Usernames are unique case-insensitively, so there are no collisions. It discloses nothing new: `get_ticket` already returns every assignee's username (`mcp_server/serializers.py:233`). Tests: `test_authz_matrix.py:770` (mcp_update keep), :782 (mcp_update add refused), `test_github_system_user.py:343`. Availability residual, not a security gap: a legacy `github` assignment row cannot be sent back over MCP (REST can). No current path writes such a row (D-18) |
| T-08-A3 | Denial of service: the WR-02 member path sends one forced `GET /tickets/{id}` per selected ticket before the write (each GET runs `ensure_current` and commits under BEGIN IMMEDIATE) | low | mitigate | CLOSED | Bounded to the rows on screen (`ui/src/widgets/TicketList/TicketList.tsx:146`, page size 50) and to one request in flight (`BulkActions.tsx:103`, `TicketSidebar.tsx:306-310`). The reads are authorized like any ticket GET (every member reads every ticket), and if a read fails the cached list is used, so the server stays the guard (`ticketApi.ts` `useReadFreshTickets`). Test: `BulkActions.test.tsx:157` (a double click sends one request) |
| T-08-A4 | Information disclosure: content of the flag audit log line | low | mitigate | CLOSED | `user_service.py:626`: target id, boolean and actor id only; no name, email or body. It is the only log line the phase adds (diff grep). No test asserts it (same gap as T-08-13) |
| T-08-A5 | Information disclosure / Denial of service: the `/auth/me` refetch after a refusal | low | mitigate | CLOSED | Only on a picker-path `forbidden`, once per refusal (`BulkActions.tsx:81-83`, `TicketSidebar.tsx:268-275`, `CreateTicketModal.tsx:105-110`). It returns the caller's own record, so no new data, and there is no retry loop. The member path does not refetch (WR-02). Tests: `BulkActions.test.tsx:257` and `CreateTicketModal.test.tsx:170` ("rereads /auth/me once"), `TicketSidebar.test.tsx:747` (member path leaves it alone) |
| T-08-A6 | Information disclosure: error messages on the assignment paths | low | mitigate | CLOSED | The 403 detail is a static sentence (`authz.py:18-21`), with no ids or names. Since IN-01 the rule runs before the assignee lookup on create (`ticket_service.py:191-192`) and update (:403-404), so a plain member never receives the 400 `invalid_assignees` for another id and cannot probe whether an account is unknown or inactive. That 400 also merges "unknown" and "inactive" into one message. Test: `test_authz_matrix.py:815` (a missing id and a deactivated id: member 403, lead 400). Residual (informational, from the 08-REVIEW IN-01 note): MCP `create_ticket` resolves usernames before the rule, so a member naming an unknown username gets "Unknown user … Valid usernames: …". That list is the active roster `whoami` already returns |
| T-08-A7 | Elevation of privilege: the dev `seed` now creates the published-password `admin` (`Admin123!`) as a **lead**, with no forced password change (`api/src/cli.py:712-726`) | low | — (no disposition yet) | **OPEN (non-blocking, below `high`)** | The class is guarded: `cli.py:827` refuses `seed` when `ENVIRONMENT == "production"`, `deploy/compose.yml:22` sets it, and `core/config.py:53` allows only `development` or `production`, so any non-production box is `development`. Nothing addresses the new uplift itself: on a development instance where `seed` ran, the published password now opens a lead account (account admin, sign-in links, roadmap, meetings) where it used to open a member. 08-REVIEW records IN-02 as "Accepted (Info, not fixed)" without a security rationale. To close: the lead accepts it explicitly (drafted rationale under Pending Acceptance), or a fix keeps `admin` a member and creates the demo tickets as `SYSTEM` with an explicit `reporter_id`, or makes a lead opt-in (`seed --lead`) |

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-01 | T-08-14 | `can_assign` is team-visible by design, like `role` (D-10). It is a capability bit, not contact data, and the team needs it to know who may hand out work. `whoami` puts the raw and effective fields on `me` only; teammates stay `{id, username, name}` (verified, `test_sub_lead.py:353`) | plan threat model (08-02) / CONTEXT D-07, D-10 | 2026-11-12 |
| AR-02 | T-08-19 | A stale `can_assign` in the cached `/auth/me` only changes which controls and tags the browser shows. The server re-reads the flag on every request (`deps.py:100,135`, `mcp_server/auth.py:70`; tracer `test_sub_lead.py:233`), so a stale "sub-lead" UI is refused at the first write and then refetches `/auth/me` (T-08-24). The opposite staleness, a newly granted sub-lead still seeing member controls until a reload (08-REVIEW IN-06), is the restrictive direction and grants nothing | plan threat model (08-03); IN-06 accepted in 08-REVIEW | 2026-11-12 |

### Pending acceptance (not counted as accepted)

| Threat Ref | Drafted rationale for the lead | Recorded so far |
|------------|--------------------------------|-----------------|
| T-08-A7 | `seed` is dev-only and refused in production (`cli.py:827`, `compose.yml:22`, `config.py:53`). Development instances are not internet-facing, and their published demo passwords already gave full member access before Phase 8. The demo tickets need an assigner, which is why `admin` became a lead | 08-REVIEW IN-02 "Accepted (Info, not fixed)": a review acceptance, not a security acceptance |

Review findings accepted in 08-REVIEW that are not security risks: IN-03 (`POST /users` drops `can_assign` silently, so new accounts are always plain members, the safe default), IN-07 (a lead or sub-lead's own bulk "Set assignees…" requests can land out of order; each still passes the rule, so this is not a trust-boundary issue).

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open (blocking) | Open (non-blocking) | Run By |
|------------|---------------|--------|-----------------|---------------------|--------|
| 2026-11-12 | 36 (29 register + 7 audit-found) | 35 (incl. 2 accepted) | 0 | 1 (T-08-A7, low) | gsd-security-auditor (HEAD 0c9921df, base 4744b2ef, ASVS L1, block_on high) |

Targeted test runs during this audit (all green; the full suites were not re-run here because one was already running):
- `api`: `test_sub_lead.py`, `test_authz_matrix.py`, `test_github_system_user.py`, `test_mcp_setup_doc.py` and `test_migrations.py::test_sub_lead_migration_adds_and_drops_can_assign`: 312 passed.
- `api`: `test_doc_outline.py`, `test_docs_bundle.py`, `test_docs_sync.py`: 145 passed.
- `ui` vitest: BulkActions, TicketSidebar, CreateTicketModal, UserAdminActions, selectors, UsersPage, RoleTag: 215 passed (7 files); `docAnchor`: 77 passed.

Advisory (non-blocking):
- T-08-13 / T-08-A4: the flag audit line has no test. A `caplog` case for grant, clear and the no-op would lock its content (ids only).
- T-08-A2 residual: a legacy `github`-account assignment cannot be returned through MCP `update_ticket`. This is an availability edge only; no current code path can write such a row.

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept), except T-08-A7 (audit-found, awaiting the lead's accept-or-fix decision)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed (blocking gate, `block_on: high`)


## T-08-A7 closed (orchestrator, 2026-11-12)

The dev seed creates the known-password `admin` as a **member with `can_assign`** (a sub-lead), not a lead, so its demo tickets still assign `claude` and `qa` and no known-password account holds lead rights. Proven by `api/src/tests/test_sub_lead.py::test_the_dev_seed_creates_the_demo_admin_as_a_sub_lead_not_a_lead` (role `member`, flags `{admin: 1, claude: 0, qa: 0}`). Production still refuses `seed`.
