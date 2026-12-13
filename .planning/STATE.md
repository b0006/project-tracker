---
gsd_state_version: "1.0"
current_phase: 13
current_phase_name: UI Localization (RU/EN)
status: executing
stopped_at: Completed 13-16-PLAN.md (Phase 13, all 16 waves executed; phase verification pending)
last_updated: "2026-12-13T21:48:00.000Z"
state_head: 6b4a0850
progress:
  total_phases: 16
  completed_phases: 14
  total_plans: 207
  completed_plans: 206
  percent: 88
last_activity: 2026-12-13
last_activity_desc: Phase 13 executed — 16/16 plans, UI localized RU/EN (2307 dictionary keys, 3414 UI tests green)
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-11-08 after Phase 3)

**Core value:** The board must reflect reality with near-zero effort, so the lead can run the team and produce the Friday report «Что сделано / Что планируем / Сложности» without chasing anyone or clicking through Jira-style ceremony.
**Current focus:** Phase 7 (Meeting Calendar and Time Zones) is live on release 20261110-114314-6c1afadd: per-user time zones, the /meetings calendar with recurrence and RSVP, meeting notices and reminders over the bell and Telegram, the tokenized ICS feed and MCP `upcoming_meetings`. The lead skipped the five hands-on checks (the «Созвоны» doc note, real calendar subscriptions, a Telegram meeting DM, the AI client, the edge log redaction).

## Current Position

Phase 13 (UI Localization RU/EN) — **all 16 plans executed on `main` 2026-12-13**; phase verification (gsd-verifier + UAT) pending. Foundation from quick task 261213-1l3 (RU default, header switcher, AntD locale, flat `en.ts`/`ru.ts` + `translate()`, `useLanguageContext`). Two locked patterns: components render `t()`; pure string helpers take a trailing `language: Language = 'en'` and call `translate(language, key, params)`, so an unmigrated caller never breaks. 13-01: My Work + notifications + `describeEvent` (222 tests). 13-02: Settings, WIP and time-zone entities (+ language-context mocks in 11 out-of-scope test files). 13-03: Team entity/page/widgets + `entities/Team/lib/words.ts` (день/дня/дней, тикета/тикетов). 13-04: Board, shared list view + filter bar, Quick open, Create/Take/Copy-branch/Bulk + `shared/lib/i18n/plural.ts` `counted()` (128 tests, tsc, eslint green). 13-05: Ticket entity helpers/badges, the ticket page and its sidebars, comments, attachments, activity and development (`ticket.*`, `ticketDeps.*`, `ticketTz.*`, `comment.*`, `attachment.*`; 198 tests, tsc, eslint green; also repaired 13-04 mock gaps in `DevelopmentPanel.test`/`TicketPage.test`). 13-06: `reportStatusCopy(status, language)` + `ReportStatusTag`, ReportPage/editor/submit modal, TeamReportPage + post/copy/drafts/week selector with `counted()` (130 tests, tsc, eslint green; the `shared/api` error-map copy in report alerts stays for plan 13-16, which owns it). 13-07: `statusWord`/`track`/`timelineLines`/`phaseForm`/`markDoneConfirm`/`importReport` take a `language`, Phase tags and progress via `t()`, RoadmapPage + overview + timeline + phase page + graph, PhaseEditor and the Import roadmap dialog (256 tests, tsc, eslint green; mocks added to `ItemsCard`/`TzCoverage`, which render the entity `OptionalTag`). Next: 13-16 (Shared + final sweep). 13-16: `error.<code>` map (118 codes unchanged, `hasErrorCopy()` replacing 13 `GENERIC_ERROR` equality checks), shared chrome (AppErrorBoundary, `RequireLead`, `AppRouter`, `HealthPage`, `OneTimeSecret`), date/age/plural helpers on one `ruForm()` rule with `WEEKDAYS_RU`/`MONTHS_RU` (ledger #1, #2 closed), and the markdown sweep (ledger #3 deliberately untouched — lead decision). Independent re-check: 3414/3414 UI tests, `tsc -b` 0, `eslint .` 0, `vite build` 0, dictionaries 2307/2307 with 0 orphans and 0 duplicates, and no file outside `ui/` touched (no OpenAPI/codegen/contract change). 13-15: `formatCycleRange`/`formatCycleDate`/`planSkipReasonCopy` language-aware, the Cycles page + ticket table + history + unassigned panel, and PlanCycle bar/candidates/review modal + CloseCycle (82 tests on the plan gates, tsc, eslint green; parity 2165/2165; one `1 ticket added` EN drift caught by the pinned tests and fixed before commit). The lead's own docs commit `e874a7d2` (README + `_docs/DEPLOYMENT.md` + `_docs/MIGRATIONS.md` into Russian) landed mid-wave — outside Phase 13's UI-only scope, no UI source touched, confirmed by the lead 2026-12-13. 13-14: login (credentials + email link + code), sign-in link, registration, verify-email, change-password and the account banners on 87 `auth.*` keys — the anti-enumeration hedge is preserved in both languages (`auth.sentHedgedBefore/After`: “Если аккаунт использует …, мы отправили…” mirrors the EN conditional), error CODES and the `errorMessage()` map stay for deferred #1; 115 tests + 101 cross-consumers, tsc, eslint green; parity 2063/2063, zero orphan keys. 13-13: `DailyPostBody`/`DailyStatusLine` via `t()`, `formatDayShort(day, today?, language)` with en/ru Intl locales, the Daily page + post form and the feed widgets (day view, history, navigator) on 58 `daily.*` keys with zero orphans (141 tests, tsc, eslint green; the `errorMessage()` validation lines deliberately stay for deferred #1). 13-12: `RoleTag` (`lead`/`sub-lead`/`member` words only, values verbatim), `buildLoginMessage(username, password, language)` (prose translated, app name/origin/username/temp password verbatim), the Users page and its row actions, the create-user form and the admin modals; +1 mock in `UserAdminActions.store.test.tsx` (Rule 3); 178 tests, tsc, eslint green; dictionaries now 1918 keys with exact en/ru parity. 13-11: `github.*` (174 keys) over PR badges/rows/tags, the invite alert, the `/github` status/jobs/deliveries/resync cards, the unmapped panel and map/resync actions; `jobCopy.ts` became the pure `jobCopy(language)` and the `widgets/GitHubStatus` barrel moved `JOB_COPY → jobCopy` (no leftovers); `GitHubPage.tsx` itself has no UI copy (verified); 176 tests, tsc, eslint green. 13-10: Doc entity tags, Docs page + tree + view (comments, outline, search, linked-from), editor, history and the Markdown editor via `docs.*` (`buildTree.ts` and `docForm.ts` joined as Rule 3; 237 tests, tsc, eslint green). Doc titles, bodies, headings/slugs, change notes and `Generator`/`Repo` labels stay verbatim. `deferred-items.md` now tracks the leftovers for 13-16, incl. one lead decision: `VersionBanner` stores the English `Restored version {n}` change note while only the toast is translated. 13-09: `formatMeetingTime`/`describeRepeat`/`formatDuration`/`kindLabel` take a trailing `language` and translate only the words around the wall clocks (`Thu 20:00 (ваше время) · 20:00 MSK`; dates, IANA zones and `MSK`/`EST` verbatim), ~205 `meetings.*` keys across the page, lists, drawer, form, move modal and RSVP; `meetingForm.ts`/`occurrenceActions.ts`/`pastAnswer.ts` joined task 3 (244 tests, tsc, eslint green; shared weekday/month tables left for 13-16). 13-08: `tzStatusWord(status, language)` + `tz.*` across the ТЗ page, coverage cards, tiles, Sections/Uncovered/Items, the status Select and the Import ТЗ dialog (which reuses `roadmap.import.*`); count lines built from translated parts with `counted()`; `statusChange.ts` and `importTzReport.ts` joined task 3 (Rule 2); 189 tests, tsc, eslint green.

Phase 12 (PR Digest) — executing on `feat/pr-digest` (stacked on `feat/db-schema-view`), plans 7 of 7 executed (12-07: `12-uat-smoke.sh` + `12-uat-smoke.py`, a no-network smoke on a temp DB with the real migrations, CLI, worker tick and send step on the fake Bot API: one digest to the lead only, nothing the next hour, one more after a second PR, rows checked in SQLite, `uat smoke: ok`; a `--real` mode behind `PR_DIGEST_REAL_YES=yes` that refuses the production bot; `12-uat-runbook.md` with two human checks; **the real dev-bot DM check is pending the lead's yes, batched with Phase 10's 10-07**. 12-05: the delivery rules: the `user_dm` quiet-hours hold (state untouched, one 09:00 digest for the night), one digest in flight (pending/sending before `expires_at` holds; sent or pruned commits; failed, skipped or expired-pending is dropped and its PRs come back), the undeliverable advance (no backlog after relinking), demotion and deactivation turn the subscription off (`off` `not_eligible`) and re-promotion turns it on with a fresh baseline, `_stale_publications` skips a waiting topic row `unsubscribed` at claim, one counts-only `pr digest:` log line; layering locks: one writer each for `github_pull_requests`, `telegram_destinations`, `telegram_subscriptions`, no chat destination or `pub` row, the pure modules and the two services' imports; next 12-06. 12-04: the digest content: own PRs by id then login, bots out (`INCLUDE_BOTS`), `draft` / `merged` / `closed` / `waiting for review` tags, `<1h` / `Nh` / `Nd` ages, 10 rows a section and a plain `…and N more`, the UTF-16 budget, org-only links; next 12-05). 12-01: migration `0024_pr_digest` (`github_pull_requests`, one row per org PR, no body; `telegram_destinations` (user_dm | team_chat | channel, chat id only on a channel) and `telegram_subscriptions` (topic with no CHECK); one `outbound_telegram` batch rebuild: kind gains `pub`, `destination_id` FK SET NULL and `topic`), the models, ORM constraint tests and data-preserving migration tests both ways and against the 0023 release's rows; alembic check clean, one head 0024. Next: 12-02 (the tracer: webhook PR to one digest DM).

Phase 11 (DB Schema View) — executed on `feat/db-schema-view` (stacked on PR #4), plans 8 of 8 executed (11-01: mermaid 12.2.0 exact pin, lead-approved and age-checked, `MermaidBlock` + `mermaidLoader` behind `MdPre` in every Markdown mode, strict config, dark mode, fallbacks, 320 px box, build with no eval and nginx.conf unchanged; its browser check is for UAT 11-08. 11-02: pure `core/prisma_schema` parser, `core/schema_doc` page generator with goldens, `db-schema-preview --file`. 11-03: migration `0023_db_schema` (`doc_pages` rebuilt for `source = 'generated'`, VARCHAR(16); one-row `db_schema_state`; data-preserving downgrade, proven both ways), `docs_service.write_generated_page`, read-only on every REST and MCP write path, reserved `generated/` root, MCP `Generator` label, visibility sweep case. 11-04: `DB_SCHEMA_REPO`/`_BRANCH`/`_PATH` settings, token-optional `GitHubClient.public` reads (commits then contents), `db_schema_service`, the network job `db_schema_refresh` (nightly `n:<date>` + `r:<request_seq>`), seven failure codes with the last good page kept, the push trigger in the inbox transaction, `db-schema-refresh [--file]`. 11-05: the Docs UI shows the generated page with a `Generated` tag, `Generated from the schema {time}`, History only and its own `Generated` tree group; the UI reserves `generated/` (`RESERVED_ROOTS`); history and the version banner credit `Generator` with the short sha; both generator goldens parse with the real mermaid 12.2.0 unchanged. 11-06: lead-only `POST /github/schema/resync` (202, asks the worker only; 409 `db_schema_off`; pending coalesces; 429 `rate_limited` under 30 s after the last request), the `db_schema` block on `GET /github/status`, OpenAPI + codegen, the `/github` `DB schema page:` line with Resync schema and the jobs copy; its 320 px check is for UAT 11-08). 11-07: ADR 0029 (accepted, indexed, anchor case), ARCHITECTURE (DB schema page component, `db_schema_state`, flow 32, rule 37, security, gaps, deviations), CLAUDE.md (DB schema page bullet, generated-page invariant, 0023/next 0024, the `doc_pages` batch note), deploy/README "GitHub" → "DB schema page" runbook (keys, anonymous quota, triggers, status, CLI, failure codes, the `product/db-schema` paste note), MIGRATIONS 0023 row and batch note, MCP-SETUP line, CHANGELOG, .env.example; the full gate: ruff, alembic (one head 0023, no drift), ui 3322/3322 (161 files, `--maxWorkers=4`), tsc, eslint, build (no eval, nginx.conf unchanged), contract no diff, MCP 37; api final run 6871 passed + 1 failed (the pre-existing minute-59 wall-clock test `test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes`, in deferred-items.md; the first run caught a missed `db_schema_refresh` in a Phase 7 job-list test, fixed 3e1ac0bf). 11-08: `11-uat-smoke.sh` (a no-network smoke: fresh temp DB, real migrations, `db-schema-preview --file` and `db-schema-refresh --file` with the fixture, `generated/db-schema` checked in SQLite, a second run `unchanged`; green locally) and `11-uat-runbook.md` (a local UAT stack on its own DB with `DB_SCHEMA_REPO` empty, and six human checks, all pending: the generated page at 320 px and dark mode, the `product/db-schema` draft page and mermaid in comments and tickets, the fallbacks and XSS probes, the `/github` line and Resync, the real planktonic check, MCP; checks 4 and 5 only with the lead's yes because they read api.github.com). Review 0C/4W/7I, all 11 fixed (11-REVIEW-FIX.md); security SECURED 44/44 (11-SECURITY.md); verification human_needed 4/6 (11-VERIFICATION.md); full suites green at ff09a9bd after the fixes (api 6886, ui 3332, ruff, tsc, eslint, build). UAT 6/6 passed on 2026-11-15 (11-UAT.md, with the lead's yes; checks 4-5 read planktonic anonymously: commit f9055f3, empty state). Phase 11 complete; PR #5 open, not merged, not deployed.

Phase: 10 (Telegram Bot Queries) — executed 6 of 7 plans on `feat/telegram-queries`, PR #4 open (not merged, not deployed). Review 0C/4W/9I fixed or accepted (10-REVIEW-FIX.md); security SECURED 37/37 (10-SECURITY.md); verification human_needed 5/7 (10-VERIFICATION.md); full suites green at the final head (api 6415, ui 3256). **10-07 (dev-bot walk-through and the D-24 entity probe) deferred by the lead on 2026-11-14 until after Phase 11** — 10-UAT.md holds the three pending items; Phase 10 must not be deployed before the probe passes (T-10-36).

Phase 7 (complete 2026-11-10):
- 20 plans / 20 serial waves on `lane-7/calendar`; rebased onto main 38cfbc99 (no renumber needed): migration `0020_calendar` (users timezone + 3 meeting switches; meetings, meeting_attendees, meeting_exceptions, meeting_rsvps, meeting_occurrence_notes, append-only meeting_changes, meeting_notify_cursors, meeting_notices ledger, calendar_feeds; notifications rebuilt with the five meeting reasons, meeting_id, payload_json; outbound_telegram expires_at + quiet_bypass), ADR 0025 (MCP cap 37; + `upcoming_meetings`), MCP 37/37; ARCHITECTURE flows 27–29, rules 31–33
- code review: R1 1C/25W → R2 0C/9W (2 High) → R3 0C/3H/3M → R4 0C/0H/1M, all fixed; security 88/88 closed (68 threats + 20 SC rows), threats_open 0, 7 accepted risks (AR-07: the shared Caddy edge still logs `/api/v1/calendar/` paths until its owner adds the redaction)
- tests on main: api 5478 (+3 load), ui 3053; CI green on 6c1afadd
- UAT (07-UAT.md): production public routes and /group12 at 320 px; the signed-in walk-through on a local copy of the same commit with seeded demo users (no production account): create a weekly sync, the display rule "11:00–12:00 (your time) · 20:00 MSK", RSVP with the kept reason, Drawer, Create notes, skip/restore, cancel, the minute job's notices (one per person, actor excluded, skip+restore coalesced), the ICS feed, Settings → Meetings, /github Meeting notices, 320 px
- **Skipped by the lead (2026-11-10), not done:** run `$DC exec api python -m src.cli meetings-doc-note --as soadap` on the box (adds the «Созвоны» note, creates meetings/template; the agent's box shell is refused); subscribe a real Google/Apple/Outlook calendar; check a meeting Telegram DM and the 15-minute bypass on your own account; ask the AI client "what calls do I have this week?"; add `/api/v1/calendar/` to the edge's log redaction
- follow-up outside Phase 7: /settings scrolls sideways at 320 px (Avatar color, API tokens cards; pre-existing, also noted in Phase 6)

Phase: 5.4 (WIP Limits and Async Daily) — complete 2026-11-09 (Lane C): release 20261109-121517-4eefeb88, live UAT 10/12 pass, 2 skipped (midnight, 2,000-char text; covered by tests)
Phase: 6 (Telegram Notifications) — complete 2026-11-09 (Lane A)
Merged: Phase 5.3 (ТЗ Coverage, Lane B) after Phase 6, then Phase 5.4 (WIP Limits and Async Daily, Lane C) last (merge of `lane-c/5.4-flow`: migration 0019_daily, ADR 0024, MCP 36/36; 19/19 plans, review R1–R4, security 60/60, verification human_needed → 05.4-UAT.md after the deploy).

Phase 5.3 (complete 2026-11-09; shipped in the combined release 20261109-121112-4eefeb88; UAT 10/10 in 05.3-UAT.md):
- 9 plans / 5 waves on `lane-b/5.3-tz`; merged with main after Phase 6: migration `0017_tz_coverage` → `0018_tz_coverage` (tz_items, ticket_tz_links, tz_link_imports; create_table only, tickets untouched), no new ADR (ADR 0022 slot), MCP 34 of 36 (+ `tz_coverage`; `tz_refs`/`tz_items` on the ticket tools); ARCHITECTURE flow 24, rules 29–30
- code review: R1 3C/10W → R2 0C/3W → R3 0C/1W, all fixed (incl. the pre-existing sidebar Assignees/Labels quick-pick loss); security 36/36 closed, threats_open 0 (5 accepted); verification human_needed 148/153 (10 items in 05.3-UAT.md)
- tests on main after the merge: api 3954 (+3 load), ui 2273
- UAT 10/10 on the released code (main 4eefeb88) with a local dev DB and the real file, in the built-in browser at 320/375/1280 px plus REST and MCP: the import end to end through the UI (191 items, 283 links, 110 tickets; re-run nothing new), dialog and page at 320 px, 191 lead rows in ~0.5 s, the newer-wins ticket card and status Select against a second lead, the sidebar one-PATCH-at-a-time labels, `tz_coverage` = REST, no per-person numbers
- found and fixed in UAT (daedf8e4, ships with the next deploy): the ticket ТЗ picker popup sat 5 px off a 320 px screen; two picks inside the save gap sent two whole-list PATCHes and the second unlinked the first (a synchronous in-flight guard now ignores the second pick)
- follow-up outside 5.3: the ticket title header (`features/EditTicket/TitleAndBody.tsx`, unchanged since Phase 2) squeezes a long title to one character wide at 320 px next to Copy branch / Edit (the imported Russian titles make it visible on phones)
- **Production ТЗ import DONE 2026-11-09** by the lead via the CLI in the api container (`--as soadap`, release 20261109-121112-4eefeb88): preview 191 items / 283 links / 110 tickets / 0 warnings → applied → re-preview 191 unchanged, 283 already linked, 0 to create (idempotent). The agent's own ssh run had been refused by the permission classifier.
- **Lead-pending:** deploy main to ship daedf8e4 (the two UAT fixes)

Phase 6 (complete 2026-11-09; live on the combined release 20261109-121517-4eefeb88, Telegram token installed by the main session with the lead's approval):
- live UAT (06-UAT.md): 6 pass / 6 skipped / 0 issues — `telegram: on`; the lead linked @soadap from Settings; a real `telegram-test` DM arrived; the runbook leak check printed worker/api/migrate/redacted all 0; 320/375 px fine on the Phase 6 surfaces; /github "Telegram: on. 1 person linked"
- **Lead-pending (when they choose):** bind the team chat on /report/team (a test group first; «Еженедельные отчёты» must be a group/supergroup, not a channel, and the `/bindchat@ulbi12_bot <token>` is sent as themselves) and the first real post (tests 4-6). Minor follow-ups: the Profile card's Telegram handle field reads like the connect card (link it to #telegram); /settings scrolls sideways at 320/375 px (Avatar color, API tokens cards; pre-existing)
- Cloudflare Web Analytics never reaches ulbi: the SPA shell sends `Cache-Control: no-store, no-transform` (1f5b5924; the zone's lite RUM ruleset cannot exclude one host); verified live (beacon count 0)
- 15 plans / 8 waves on `lane-a/6-telegram`; merged with main after 5.2: migration `0016_telegram` → `0017_telegram` (users Telegram columns, `telegram_link_tokens`, `telegram_state`, `outbound_telegram`, `notifications` rebuilt with AUTOINCREMENT), ADR 0022 → ADR 0023 (Telegram notifications from the bell over long polling), MCP 33 of 36 (+ `post_team_report`)
- code review: R1 0C/7H/26W → R2 0C/0H/6W → R3 0C/0H/0W/6I, all H/W fixed; security 44/44 closed, threats_open 0 (10 accepted risks); verification human_needed 127/131 (4 visual + live items in 06-UAT.md)
- also: CSP `script-src 'self'` only (Cloudflare RUM beacon blocked, 5.1 UAT #6)
- production bot @ulbi12_bot (privacy mode on); token file `~/.ulbi/telegram-key` → box env `TELEGRAM_BOT_TOKEN`


Phase 5.2 (complete, on main 6e58ab4; deployed 2026-11-09, current release 20261109-002254-6e58ab4 incl. fix a9903ce):
- 11 plans / 11 waves on `lane-b/5.2-roadmap`; migration `0016_roadmap` (phases, phase_links, phase_imports, ticket_imports, tickets.phase_id), ADR 0022 (MCP cap 36; 32 used: + roadmap, list_phases, get_phase)
- code review: R1 0C/16W → R2 1C/7W → R3 0C/0W, all fixed; security 40/40 closed, threats_open 0; verification 9/9
- UAT 8/8 locally on the real file (dev DB, 320 px); bug found + fixed: import result lost when the first import fills an empty roadmap (a9903ce)
- tests: api 3035 (+3 load), ui 1885
- **Lead-pending (05.2-UAT.md "Pending the lead"):** (1) ~~deploy main to ship a9903ce~~ done — release 20261109-002254-6e58ab4; (2) ~~production roadmap import~~ done 2026-11-09 via CLI `--as soadap`: created UL-3..UL-120 (15 phases, 13 backlog, 23 dependencies, 118 tickets: 44 TODO / 74 BACKLOG), re-preview all unchanged, D-18a verified on production; (3) 2-minute live look (lead). The agent's deploy and ssh import were refused by the permission classifier; it has no production sign-in.

Phase 5.1 (complete, on main; deployed 2026-11-08, release 20261108-173128-123fd1e):
- Phase 5.1 complete — main at the 5.1 merge, CI green, deployed, alembic 0015, Resend domain verified, the lead signed in by email link on production; UAT 6/9 pass, 1 non-blocking issue (RUM beacon keeps the fragment in the navigation timing entry → CSP follow-up), 2 skipped (phone OTP, two-tab banner)
- 21 plans in 10 waves; code review rounds 1–3 fixed
- security: 74/74 threats closed, threats_open 0
- verification human_needed 157/166 automated; UAT items left for the post-deploy check
- merged with main: migration `0014_signin` → `0015_signin` (on main's `0014_docs_search_dual_index`), ADR 0020 → ADR 0021 (main keeps ADR 0019 and 0020), MCP stays at 29 tools

Phase 5 (complete, on main):
- 14 plans; 3 code-review rounds (2/2 critical, 34/35 warnings fixed, 1 Medium UX deferred)
- security: 64/64 threats closed, threats_open 0
- verified 133/139 automated + UAT 14/14
- deployed release 20261108-133559-24c5743 (alembic 0014, MCP 29 tools)
- D-20 seed pages created in production (8 pages, temporary token revoked)

Progress: [█████████░] 88% (11/11 phases incl. inserted 5.1–5.4 and 7 complete)

## Execution Lanes (after Phase 5)

Decided 2026-11-08 (lead): phases 5.1–5.4 inserted (5.1 = sign-in and registration; Phase 6 keeps its scope and dependencies, no Telegram sign-in).

- **Lane A:** 5.1 → 6, in its own worktree branch, in parallel with Lane B.
- **Lane B:** 5.2 → 5.3 → 5.4, after Phase 5, each on its own branch (`lane-b/5.2-roadmap` in `~/worktrees/ulbi-tracker-lane-b`), merged to `main` one at a time.
  - 5.2 Roadmap: complete 2026-11-09 (merged a8bbb62 + fix/close-out, deployed 20261108-234046-a8bbb62). Production import pending the lead.
  - 5.3 ТЗ Coverage: next.
- Merges and deploys go one at a time, coordinated by the main session.

## Performance Metrics

**Velocity:**

- Total plans completed: 60
- Average duration: -
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 9 | - | - |
| 2 | 7 | - | - |
| 3 | 7 | - | - |
| 4 | 24 | - | - |
| 8 | 5 | - | - |
| 9 | 8 | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 1 P01 | 7 min | 3 tasks | 52 files |
| Phase 1 P02 | 10 min | 3 tasks | 16 files |
| Phase 1 P03 | 6 min | 2 tasks | 16 files |
| Phase 1 P04 | 10 min | 3 tasks | 16 files |
| Phase 1 P05 | 8 min | 3 tasks | 21 files |
| Phase 01 P06 | 8 min | 3 tasks | 28 files |
| Phase 01 P07 | 8 min | 3 tasks | 25 files |
| Phase 01 P08 | 8 min | 2 tasks | 17 files |
| Phase 01 P09 | 7 min | 3 tasks | 15 files |
| Phase 02 P01 | 25min | 3 tasks | 23 files |
| Phase 02 P02 | 15min | 3 tasks | 36 files |
| Phase 02 P03 | 25min | 4 tasks | 44 files |
| Phase 02 P04 | 25min | 4 tasks | 28 files |
| Phase 02 P05 | 19min | 4 tasks | 40 files |
| Phase 02 P06 | 16min | 3 tasks | 38 files |
| Phase 02 P07 | 5min | 2 tasks | 11 files |
| Phase 03 P01 | 22 min | 3 tasks | 36 files |
| Phase 03 P02 | 14 min | 3 tasks | 32 files |
| Phase 03 P03 | 15 min | 3 tasks | 36 files |
| Phase 03 P04 | 12 min | 3 tasks | 19 files |
| Phase 03 P05 | 16 min | 3 tasks | 27 files |
| Phase 03 P06 | 10 min | 3 tasks | 26 files |
| Phase 03 P07 | 16 min | 3 tasks | 26 files |
| Phase 04 P01 | 10 min | 2 tasks | 15 files |
| Phase 04 P02 | 6min | 2 tasks | 13 files |
| Phase 04 P03 | 11min | 3 tasks | 13 files |
| Phase 04 P04 | 6 min | 2 tasks | 11 files |
| Phase 04 P05 | 12 min | 2 tasks | 9 files |
| Phase 04 P06 | 20 min | 2 tasks | 66 files |
| Phase 04 P07 | 8min | 2 tasks | 11 files |
| Phase 04 P08 | 8min | 2 tasks | 8 files |
| Phase 04 P09 | 11min | 2 tasks | 12 files |
| Phase 04 P10 | 15 min | 3 tasks | 16 files |
| Phase 04 P11 | 11 min | 2 tasks | 9 files |
| Phase 04 P12 | 17min | 2 tasks | 13 files |
| Phase 04 P13 | 8min | 2 tasks | 16 files |
| Phase 04 P14 | 15min | 3 tasks | 13 files |
| Phase 04 P15 | 8min | 2 tasks | 14 files |
| Phase 04 P16 | 13min | 2 tasks | 12 files |
| Phase 04 P17 | 14min | 3 tasks | 18 files |
| Phase 04 P18 | 12min | 3 tasks | 10 files |
| Phase 04 P19 | 6min | 2 tasks | 13 files |
| Phase 04 P20 | 25min | 2 tasks | 11 files |
| Phase 04 P21 | 9 min | 2 tasks | 12 files |
| Phase 04 P22 | 12 min | 2 tasks | 13 files |
| Phase 04 P23 | 8 min | 2 tasks | 10 files |
| Phase 04 P24 | 9min | 2 tasks | 10 files |
| Phase 08 P01 | 20min | 3 tasks | 25 files |
| Phase 8 P02 | 15min | 3 tasks | 9 files |
| Phase 08 P03 | 14min | 2 tasks | 13 files |
| Phase 08 P04 | 15min | 3 tasks | 11 files |
| Phase 08 P05 | 12min | 2 tasks | 8 files |
| Phase 09 P01 | 18min | 3 tasks | 18 files |
| Phase 9 P02 | 18min | 3 tasks | 13 files |
| Phase 09 P03 | 17min | 3 tasks | 7 files |
| Phase 09 P04 | 16min | 3 tasks | 7 files |
| Phase 9 P05 | 6min | 3 tasks | 20 files |
| Phase 09 P06 | 14min | 3 tasks | 21 files |
| Phase 9 P07 | 8min | 3 tasks | 9 files |
| Phase 09 P08 | 16min | 2 tasks | 8 files |
| Phase 10 P01 | 15min | 3 tasks | 12 files |
| Phase 10 P02 | 8min | 3 tasks | 4 files |
| Phase 10 P03 | 15min | 3 tasks | 4 files |
| Phase 10 P04 | 25min | 3 tasks | 6 files |
| Phase 10 P05 | 21min | 3 tasks | 8 files |
| Phase 10 P06 | 35min | 3 tasks | 11 files |
| Phase 11 P02 | 10min | 3 tasks | 11 files |
| Phase 11 P01 | 9min | 3 tasks | 9 files |
| Phase 11 P03 | 11 min | 3 tasks | 12 files |
| Phase 11 P04 | 20 min | 3 tasks | 19 files |
| Phase 11 P05 | 8 min | 3 tasks | 16 files |
| Phase 11 P06 | 11 min | 3 tasks | 19 files |
| Phase 11 P07 | 60 min | 3 tasks | 13 files |
| Phase 11 P08 | 10 min | 2 tasks | 2 files |
| Phase 12 P01 | 8min | 2 tasks | 7 files |
| Phase 12 P02 | 15min | 3 tasks | 14 files |
| Phase 12 P03 | 10min | 3 tasks | 3 files |
| Phase 12 P04 | 5min | 2 tasks | 5 files |

## Accumulated Context

### Roadmap Evolution

- Phase 13 added (2026-12-13): UI Localization (RU/EN) — the whole web UI in Russian by default with an English option, building on the quick-task 261213-1l3 i18n foundation (LanguageProvider, dictionaries, header switcher, translated shell)
- Phase 12 added (2026-11-25): PR Digest — an hourly Telegram DM to the lead with the org's new PRs and PRs waiting for review (lead decisions: lead only, private, new + waiting), stacked on feat/db-schema-view
- Phase 8 added (2026-11-12): Sub-lead Ticket Assignment, a lead-set per-user `can_assign` flag for the FE/BE sub-leads (not planned yet)
- Phase 9 added (2026-11-12): Ticket Dependencies — real "needs" links between tickets, ready/blocked status, a dependency graph, and a backfill from the `**Зависимости.**` body lines
- Phase 11 added (2026-11-14): DB Schema View — mermaid in Docs + a read-only page generated from planktonic schema.prisma (A + B in one phase, the lead), stacked on feat/telegram-queries
- Phase 10 added (2026-11-13): Telegram Bot Queries — read-only bot commands (ticket card, who/me/week/free/stuck/blocked/review/daily/meetings/phase/roadmap/tz/find) in the bound team chat and linked private chats; the lead approved the full set

### Decisions

Decisions are logged in the PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Roadmap]: Six coarse vertical-MVP phases. Security, accounts and roles form one invite gate (Phase 1). Phases 1–3 are the first real team week and need no external services.
- [Roadmap]: Background work runs in a separate `worker` container (one replica) with a one-shot `migrate` step, not in the FastAPI lifespan. It lands in Phase 4.
- [Roadmap]: Cycles keep `tickets.cycle_id` as the current pointer, plus a `cycle_tickets` history table (Phase 2).
- [Roadmap]: GitHub status uses snapshot + recompute. The branch name and PR title drive status; the body and commits only link, unless next to a closing keyword (Phase 4).
- [Roadmap]: Telegram inbound uses `getUpdates` long polling from the worker. There is no webhook (Phase 6).
- [Phase 1 close]: CSP enforced in production after the Report-Only bake; script-src also allows https://static.cloudflareinsights.com (edge-injected beacon). Migrations at 0008 (refresh-JWT denylist + successor_jti, ADR 0012). Two code-review rounds: 32/32 critical+warning fixed; Info items deferred in 01-REVIEW-DISPOSITION.md.
- [Phase 1]: 01-01: ruff isort treats alembic as third-party (local api/alembic/ dir would make it first-party)
- [Phase 1]: 01-01: User.must_change_password/token_version carry server_default too, so create_all test DBs match migration 0006
- [Phase 1]: 01-02: Settings uses hide_input_in_errors=True so the production guard's ValidationError never echoes JWT_SECRET
- [Phase 1]: 01-02: read-only streaming routes call db.rollback() before returning the response (BEGIN IMMEDIATE holds the write lock until the yield dependency exits)
- [Phase 1]: 01-02: api image installs the hash-pinned uv export of uv.lock (no project install); CSP ships Report-Only, enforcement flip is a post-bake orchestrator commit
- [Phase 1]: 01-03: FastAPI 0.161 nests included routers (_IncludedRouter); enumerate routes with fastapi.routing.iter_route_contexts(app.routes)
- [Phase 1]: 01-03: AppError {detail, code} is the REST error contract; get_current_user refuses must_change_password, only /auth/me and /auth/change-password use get_current_user_allow_pending
- [Phase 1]: 01-03: do not deploy until 01-07/01-08 ship the UI for temp passwords and /auth/change-password (old UI create/password flows are broken by the new API contract)
- [Phase 1]: 01-04: decode_token requires an integer tv; check_session reports account_deactivated before session_revoked and is shared by access JWTs and /auth/refresh
- [Phase 1]: 01-04: last_lead 409 is unreachable over REST DELETE (self refused first); guard proven on the SYSTEM route; 01-05 demotion must call _ensure_not_last_active_lead
- [Phase 1]: 01-04: deactivate bumps token_version (old JWTs stay dead after reactivate); reactivate does not, so API tokens work again
- [Phase 1]: 01-04: CLI create-user/reset-password print a one-time temp password, no --password; deploy.sh bootstrap captures it into the access file
- [Phase 1]: 01-05: generated auth/users hooks are named after FastAPI handler names (generate_unique_id_function=route.name); after any auth/users route change run export_openapi + npm run codegen and commit both, or the CI contract job fails
- [Phase 1]: 01-05: generated endpoints tag by OpenAPI tag ('auth','users'); cache-tag tweaks go in entities/User/api/cacheTags.ts via enhanceEndpoints (patchUser invalidates users+auth), never in the generated file
- [Phase 1]: 01-05: the UI must store the access token returned by /auth/change-password (tv bump kills the old one)
- [Phase 01]: 01-06: RoleChangeRequest.role is str with a schema enum (TS type stays 'lead'|'member'); set_role validates after require_lead so members get 403 forbidden, not 422, matching MCP (ROLE-02 ordering)
- [Phase 01]: 01-06: authorization before existence everywhere for lead-only ops (update_profile, MCP user tools): a member gets forbidden for a missing user, a lead gets not_found
- [Phase 01]: 01-06: MCP is the src/mcp_server/ package; _actor raises AppErrors and mcp_adapter is the single ToolError translation; tests patch src.mcp_server.auth._token_user_id
- [Phase 01]: 01-06: search_service has search (REST snippet hits) and search_ticket_ids (MCP dedup best-first) to keep both outputs identical
- [Phase 01]: Base query invalidates 'auth' on a forbidden 403 and the auth slice adopts any fulfilled /auth/me while signed in, so a role change reaches the nav without a reload
- [Phase 01]: AuthGuard's flag-false redirect off /change-password targets state.from or dashboard, the same as the page's success navigation, so the two cannot race
- [Phase 01]: getErrorCode folds 429, network errors and schema 422s (username, new_password) into codes; errorMessage is the only source of user-facing error copy
- [Phase 01]: 01-08: temporary passwords live only in component state; mutation reset() runs right after unwrap() so the RTK mutation cache never keeps them
- [Phase 01]: 01-08: buildLoginMessage lives in entities/User so UserForm and UserAdminActions share it without a feature-to-feature import
- [Phase 1]: 01-09: root CLAUDE.md is the current brief; .claude/CLAUDE.md stays GSD-generated until /gsd-map-codebase; root CLAUDE.md and docs/ARCHITECTURE.md win on conflict
- [Phase 1]: 01-09: pattern-library deviations are ADRs in docs/adr/ (0001-0011 so far); the next deviation takes 0012; docs/ARCHITECTURE.md is updated by every phase that changes a seam
- [Phase 02]: invalid_ticket_key is 422 via UnprocessableError (not 400 BadRequestError); invalid_cycle_key reuses it
- [Phase 02]: untrusted() always returns a wrapper; None/empty give an empty wrapper, never null
- [Phase 02]: Untrusted marker regex also neutralises tags with attributes
- [Phase 02]: ticket_to_response in api/v1/ticket_responses.py is the one REST ticket mapper; cycle fields go there in 02-03
- [Phase 02]: UI ticket keys: TicketKey takes {id, ticketKey?}; links use getRouteTicket(t.key || t.id); events use ticket_key || formatTicketKey(ticket_id)
- [Phase 02]: TicketPage reads currentData so the /tickets/42 -> /tickets/UL-42 replace can never target the previous ticket
- [Phase 02]: Markdown ticket autolinks use a lookbehind guard plus parseTicketRef instead of \b, so abc#42 and #0 stay text
- [Phase 02]: Cmd/Ctrl+K toggles Quick open via useQuickOpenShortcut (widgets/QuickOpen), which also returns focus after close; New ticket stays the default first row
- [Phase 02]: Cycles: lazy ensure_current on every cycle-aware request; adapters commit (GETs too); successor never creates past weeks (ADR 0014)
- [Phase 02]: Carry-over goes through update_ticket(cycle_reason=carry_over) with log_event(notify=False); lazy carries are SYSTEM (NULL actor), early-close carries are the lead
- [Phase 02]: test _truncate deletes cycles after tickets: PRAGMA foreign_keys=OFF is a no-op inside BEGIN IMMEDIATE
- [Phase 02]: plan_cycle is one service call for preview and apply (require_lead first, refs validated before DB work, only current/next, skip reasons ticket_closed/already_in_cycle/not_in_cycle/in_current_cycle/not_found)
- [Phase 02]: take_ticket reads assignees inside BEGIN IMMEDIATE: exactly-the-caller is a no-op, any other owner 409 already_taken, closed 409 ticket_closed
- [Phase 02]: IN_PROGRESS auto-add lives in ticket_service via a function-level cycle_service import (ensure_current before the patch, auto_add after)
- [Phase 02]: Ticket reads (GET /tickets, /tickets/{ref}, /dashboard, MCP read tools) run ensure_current and commit; badges come from one ticket_cycle_info call per list (MCP field name: cycle)
- [Phase 02]: cycle_filter: none also matches closed cycles; next/unknown week never creates a row and matches nothing
- [Phase 02]: 02-05: Cycles page renders from RTK currentData; a 404, invalid_cycle_key or codeless 422 key shows the Cycle not found Result
- [Phase 02]: 02-05: Plan mode lives in ?plan=1&add=&remove= (usePlanMode, lead-only via selectIsLead); valid refs normalize to UL-n, invalid refs go to the server so invalid_ticket_key shows
- [Phase 02]: 02-05: Unassigned card shows only on the active week with tickets and hides in Plan mode; PlanCandidates uses rowKey=key with preserved controlled selection (AntD 6 deprecates onSelectAll and List)
- [Phase 02]: 02-05: marked CYC-02 and CYC-03 complete; CYC-06 waits for the Carried xN badge in 02-06
- [Phase 02]: 02-06: an out-of-options Segmented value ('') shows no selection in AntD 6.3.6; unrecognised ?cycle= values get a closable tag
- [Phase 02]: 02-06: the board auto-add toast needs a real cycle_key change into the current week; 'mid-cycle work' only when added_mid_cycle
- [Phase 02]: 02-06: describeEvent in entities/Notification is the one event summary; system actor is Tracker; drawer and dashboard now show the actor
- [Phase 02]: 02-06: the ticket page fills TicketSidebar cycleSlot/takeSlot and TitleAndBody meta; EditTicket imports no other feature
- [Phase 02]: 02-07: Cycles table Title floor via scroll.x = 260 + fixed column widths (table-layout fixed ignores minWidth) (G-02-14)
- [Phase 02]: 02-07: row-selection checkboxes named via getCheckboxProps with a local LabelledCheckbox type (G-02-18)

- [Phase 2 close]: Deployed release 20261107-064958-7e50a5a (pre-deploy snapshot at 0008; production now at alembic 0010). 7 plans incl. gap closure 02-07; two code-review iterations (22/22 critical+warning fixed); 02-SECURITY threats_open 0; 02-VERIFICATION passed 99/99; UAT 19/19 (3 minor gaps closed). MCP surface is 18 tools. Next migration 0011.
- [Phase 03]: 03-01: ADR 0015, AppError.extra is an additive payload merged into the REST body (never overrides detail/code); unknown_ticket_keys returns keys
- [Phase 03]: 03-01: report writes check ownership (404), then editable week (409 cycle_read_only), then revision (409 stale_draft), then validation (422); saves never validate content
- [Phase 03]: 03-01: prev_week(2026,1) is (2025,52), the plan's (2025,1) was wrong; a key for any other existing week resolves as week=past (read-only)
- [Phase 03]: 03-02: the report editor owns its text between loads; refetches never overwrite typing, and Reload draft / Regenerate / an applied submit replace text and revision explicitly
- [Phase 03]: 03-02: saveReport invalidates no tags; submitReport invalidates 'reports' only when applied; the page title tag follows the editor's newest ReportResponse
- [Phase 03]: 03-02: cycle_read_only on autosave pauses saving, toasts and refetches so the page re-renders read-only; not_found on an older ?cycle=<key> shows 'No report for <key>.'
- [Phase 03]: 03-03: Team report roster = today's active members ordered by name (case-insensitive) then id; leads' latest blocks follow the members' and are never counted or listed as missing; team_text uses only each user's latest stored rendered_text
- [Phase 03]: 03-03: team_report and create_missing_drafts run require_lead before parsing the cycle, so members get 403 forbidden on REST and MCP even for an invalid cycle; RequireLead gains subTitle/action props for the report-specific 403
- [Phase 03]: 03-03: MCP has 21 tools; team_report is read-only and lead-only and may be auto-approved in the guide; create_missing_drafts never overwrites and is reused by the Phase 4 Friday job as SYSTEM
- [Phase 03]: Mentions go through log_event(extra_recipients={uid: mention}); every notification has a reason ranked mention > review_requested > assigned > watching (unknown reasons rank last); a mention never subscribes a watcher
- [Phase 03]: Mention parser strips inline code and fences, MENTION_RE rejects tokens over 32 chars via a lookahead, an exact username wins before the trailing . - _ retry, and an edit pings only names it adds
- [Phase 03]: Team read model: REST and MCP parity by construction; MCP returns the REST model's JSON dump from shared converters in schemas/team.py
- [Phase 03]: Stuck = IN_PROGRESS/IN_REVIEW/BLOCKED with latest STATUS_CHANGE (or creation) >= STUCK_AFTER_DAYS (default 3, 1-60) TEAM_TZ days ago, inclusive; flag on tickets only
- [Phase 03]: My work this_week lists only non-empty groups; waiting_on_you = unread mention notifications <= 14 days; report via read-only report_service.report_summary
- [Phase 03]: 03-06: Progress bar fill lives in entities/Team/lib/progressFill (spread into Progress); progress components never carry a percentage token or text
- [Phase 03]: 03-06: CycleProgressCard takes progress | undefined and draws its own skeleton, shared with My work
- [Phase 03]: 03-06: Take on the Team page reaches PersonCard only through renderTake for the current user's card; already_taken also refetches via onConflict
- [Phase 03]: 03-07: Home (/) is My work over GET /me/work; /dashboard redirects to / (replace); RequireLead's default action is Go to my work; AuthGuard/login keep targeting /dashboard and reach My work through the redirect
- [Phase 03]: 03-07: My work layout is chosen by Grid.useBreakpoint (lg === false -> one column, My report first in DOM order); CycleProgressCard has an optional title (Cycle progress on My work)
- [Phase 03]: 03-07: markRead/markAllRead and the applied submit, regenerate and created drafts invalidate 'team'; My work also refetches on every visit (refetchOnMountOrArgChange) because opening /report creates the draft without touching 'team'
- [Phase 03]: 03-07: Phone shell below md (screens.md === false): no fixed Sider, Sidebar variant="drawer" in a left Drawer (closable false, own Close navigation button) that closes on navigation; Content padding 16; header title hidden below sm

- [Phase 3 close]: Deployed release 20261107-180253-d7217cc (pre-deploy snapshot at 0010; production now at alembic 0011). 7 plans (report backend+UI, team report, mentions, read model, Team page, My work + phone shell); code review 3 parallel passes scoped from the git diff (Phase 2's SUMMARY-scope miss avoided) + R2 re-review: 18/18 critical+warning fixed; UI audit 17/24 (top 3 fixed); 03-SECURITY threats_open 0 (32 threats, T-03-16 fixed, 2 accepted); 03-VERIFICATION passed 15/15 (re-verified after fixes); UAT 13/13 in the browser and over MCP. MCP surface is 23 tools. Next migration 0012. Tests: api 1072, ui 636.
- [Phase 04]: 04-01: migration 0012 re-adopts a downgraded system-user row (unusable hash) instead of creating a second github account
- [Phase 04]: 04-01: first-run banner ignores is_system users
- [Phase 04]: 04-01: all 0012 CHECKs named and mirrored in the models so create_all test DBs enforce them
- [Phase 04]: github system user refused by login (invalid_credentials, dummy hash), JWT/API token/MCP (account_deactivated / None / not_authenticated), lead admin and CLI (409 system_user)
- [Phase 04]: get_user_by_username_ci hides is_system by default; uniqueness checks and the CLI pass exclude_system=False
- [Phase 04]: GET /users/{id} raises NotFoundError (404 code not_found) for unknown ids and the system user
- [Phase 04]: 04-03: friday_periods passes the previous week's cycle to the claim every tick (done skips, failed<3 retries, absent catches up) and checks Friday 15:00 for both cycles (early close)
- [Phase 04]: 04-03: worker jobs return string period keys and reload rows in the claim session; network-kind jobs are skipped by run_due until 04-12
- [Phase 04]: 04-03: compose x-api-base anchor shared by migrate/api/worker; migrate and worker use pull_policy never; .env.example lists worker keys commented out
- [Phase 04]: 04-04: the webhook 202 body is queued / ignored / duplicate (payload-less rows answer ignored, edge row 3)
- [Phase 04]: 04-04: InvalidDeliveryError (400 invalid_delivery) lives in github_service so the pure inbox_row and the route share one code
- [Phase 04]: 04-04: .env.example keeps GITHUB_ORG commented out; an empty value would ignore every delivery
- [Phase 04]: 04-05: IN_REVIEW -> IN_PROGRESS needs closed_unmerged_now and a closed driving PR among the links; Pattern 3's 'not open_prs' gate dropped
- [Phase 04]: 04-05: fork and Bot-authored PRs are link-only already in apply_pr_snapshot (D-13)
- [Phase 04]: 04-05: stored/logged delivery errors carry no payload text (describe_error: pydantic loc+type only, SQL driver message only), one line, <= 500 chars
- [Phase 04]: 04-06: a deleted driving branch still targets IN_PROGRESS (a delete proves the push), so statuses are order-independent
- [Phase 04]: 04-06: branch staleness uses repository.pushed_at for push, create and delete; PR staleness is per PR (an older snapshot neither inserts nor deletes)
- [Phase 04]: 04-06: CI/review facts arriving before their PR link or for an unseen head sha are dropped; reconcile (04-12) restores them
- [Phase 04]: 04-06: resolve_actor binds by numeric id, then case-insensitive login for users with no id; unknown non-bot accounts go to github_unmapped_accounts, deactivated teammates are credited as github
- [Phase 04]: 04-07: Development order — PRs driving first (ready, draft, merged, closed; newest first; ties by PR number), branches by name (Edge 13 wins over UI-SPEC U3); PR-head branches not repeated
- [Phase 04]: 04-07: PrSummary ranks driving non-revert PRs in a known state (merged > open ready > draft > closed); merge into develop shows merged on the badge, merged_into_default reuses the desired_status test
- [Phase 04]: 04-07: Development authors map by bound github_user_id, else unbound case-insensitive login (mirrors resolve_actor); branch URLs are built server-side and escaped
- [Phase 04]: 04-08: pr_snapshot_from_rest sets sender=None; a REST read has no delivery actor, all other fields equal the webhook snapshot
- [Phase 04]: 04-08: GitHubForbidden (non-rate-limit 403) maps to 502 github_token_rejected; 403 with retry-after or x-ratelimit-remaining 0 is github_rate_limited
- [Phase 04]: 04-08: check_suites returns None only on GitHubForbidden (A3); ci_facts_from_rest skips non-completed suites like the webhook path
- [Phase 04]: 04-08: review_facts_from_rest takes the PR snapshot as keyword pr= because ReviewFact.pr is required
- [Phase 04]: 04-09: requested_reviewers_json stores requested_at (first sighting kept); legacy entries fall back to the snapshot day
- [Phase 04]: 04-09: review requests match by bound id, else github_login ignoring case when unbound; no handle = no reviews; drafts included
- [Phase 04]: 04-09: prs_waiting_review = open, ready, review_required, oldest ready first; waiting_days clamped at 0, created_at fallback
- [Phase 04]: 04-09: UserResponse exposes github_login + derived github_linked, never github_user_id
- [Phase 04]: 04-10: the «Что сделано» PR suffix lists driving, non-revert merged PRs in number order; IN_REVIEW lines get none
- [Phase 04]: 04-10: review hint = ready review_required PR waiting >= STUCK_AFTER_DAYS team days (ready_at, else created_at); CI hint = any own open PR with ci_state failure; review hints oldest first, then CI by number
- [Phase 04]: 04-10: github_hints computed per view like blocked_hints, editable weeks only; ReportResponse.github_hints is required
- [Phase 04]: 04-10: safeGithubUrl (shared/lib) allows only https with host exactly github.com, no credentials or port
- [Phase 04]: 04-11: resync fetches the whole scope before any write; a one-ticket resync raises its first GitHub error (502) with nothing written; resync all counts failed tickets, a rejected token aborts it
- [Phase 04]: 04-11: reconcile moves are credited to the driving link's author (never the lead), labelled via: reconcile; held = protected status whose unguarded target differs
- [Phase 04]: 04-11: LEAD_ONLY_REST entry for POST /github/resync uses {} (UL-1 would be 404 on the empty matrix DB)
- [Phase 04]: 04-12: resync all budget is projected (now + slowest ticket > deadline stops starting tickets); CLI and nightly use 600 s, REST 40 s
- [Phase 04]: 04-12: resync all lists every known repo's open PRs first and applies uncovered ones via apply_discovered after the tickets; tickets count once; DONE/WONTFIX not reported
- [Phase 04]: 04-12: network scheduled jobs claim running + commit, work with no session, finish done/failed; stale running reclaimed after 30 min while attempts < 3; heartbeat keepalive every 15 s
- [Phase 04]: 04-12: delivery sweep redelivers oldest first through the guid's newest attempt id, max 20; 401/403/rate limit ends the run, other refusals are counted
- [Phase 04]: 04-13: entities/GitHub owns the GitHub tags (outlined, icon + word, aria-label) and re-exports safeGithubUrl; DevelopmentPanel reads currentData with refetchOnFocus, no polling
- [Phase 04]: 04-13: resyncGithub invalidates TicketDevelopment (all), Ticket, TicketList LIST and team on success only; github_rate_limited copy 'GitHub is rate-limiting the tracker. Try again in a few minutes.'
- [Phase 04]: 04-13: linked-only branches get a branch-specific tooltip; a PR in state unknown shows a neutral 'PR' tag; a deleted branch keeps its name without a link
- [Phase 04]: 04-14: MCP final at 25 tools; ticket_dev_status wraps title/head_ref/base_ref/default_branch/branch ref/author.login and is auto-approvable; link_pr never is
- [Phase 04]: 04-14: link_pr = session 1 (_actor, ticket, parse_pr_url) -> runners.fetch_pr with no session -> session 2 (_actor, github_service.link_pr); no token: state unknown, ref '', canonical URL; revert/fork/bot snapshot: drives false; no recompute
- [Phase 04]: 04-14: apply_pr_snapshot turns a manual link's drives off once the PR proves a revert, fork or Bot PR; MCP rows built without pr_summaries carry no pr key
- [Phase 04]: 04-15: PrBadge = one outlined state tag; compact Changes requested / CI failing only while the PR is open (ReviewTag/CiTag compact); review word in the aria-label only for an open PR; tooltip and aria-label built from the summary only
- [Phase 04]: 04-15: describeEvent credits source github + useUsersById '#id' miss to 'GitHub'; STATUS_CHANGE suffix only for source github (PR wins over branch); GIT_LINK covers linked/revert_linked/unlinked/review_changed/ci_changed/linked_manually, else 'GitHub update'
- [Phase 04]: 04-15: bell report_reminder row opens n.link only when it matches ^/report(?:[?/]|$), else /report; event-less rows of unknown reasons are skipped
- [Phase 04]: 04-16: a case-only GitHub handle change keeps the bound github_user_id (GitHub logins are case-insensitive); any other change clears it
- [Phase 04]: 04-16: invite 401 and non-rate-limit 403 both report reason forbidden (the remedy is the server token); 302 membership counts as not a member
- [Phase 04]: 04-16: github_login and send_invite are lead-only whenever present in the request, even false, even on self
- [Phase 04]: 04-17: PrRow takes caller slots (leading/keySlot/trailing) so entities/GitHub never imports entities/Team, entities/Ticket or the router
- [Phase 04]: 04-17: TicketKeyLinks in entities/Ticket is the one linked-key slot for Team and My work PR rows
- [Phase 04]: 04-17: Waiting age and requested day come from the server (waiting_days, requested_on); the browser does no date math; PR list lengths only gate rendering
- [Phase 04]: 04-18: job prerequisites live on the scheduler registry as Job.needs (token / token_and_hook); off_reason and the status flags share token_configured / sweep_configured
- [Phase 04]: 04-18: map_unmapped deletes the row before set_github_login, then binds the account's numeric id; an id another user holds is 409 github_login_taken; past events never rewritten
- [Phase 04]: 04-18: suggestion tiers exact token, then prefix/substring or a 4-letter shared prefix, then Levenshtein <= 2 on 4+ letter tokens; active non-system only; ties by name then id
- [Phase 04]: 04-18: lead-only writes on a row id go in LEAD_ONLY_REST_BY_ID (member 403 before lookup, lead 404 with the row code)
- [Phase 04]: 04-19: the GitHub Status card shows its error Alert whenever the latest status poll failed, even with cached data, so a frozen 'last seen 4 s ago' never stays on screen
- [Phase 04]: 04-19: formatAge reads a negative age as '0 s ago' and NaN/Infinity as 'a while ago'; units round down, 60 s is '1 min ago' and still healthy
- [Phase 04]: 04-20: the load test paces writers (0.1 s per commit) and readers (0.2 s per request); unpaced (~290 commits/s) SQLite's unfair busy handler starved a waiter past busy_timeout with no transaction over 0.25 s
- [Phase 04]: 04-20: Compose v5 recreates (stops) api, worker and ui before migrate runs: each deploy is a short outage and a failed migration leaves the tracker down until rollback (RESEARCH A5 does not hold); remote-install catches the up error and dies with the migrate logs
- [Phase 04]: 04-20: GITHUB_WEBHOOK_SECRET / GITHUB_ORG are append-only on the box (an existing line, even empty, is never touched); the runbook pipes the secret from the box into gh api -F 'secret=@-'
- [Phase 04]: 04-21: JOB_COPY lives in widgets/GitHubStatus/jobCopy.ts (react-refresh lint); unknown jobs such as prune are not rendered; Off wins over an older run
- [Phase 04]: 04-21: Resync all result counts already-up-to-date as checked - moved - failed; a failed run toasts and still closes the confirm; incomplete gets no extra copy
- [Phase 04]: 04-21: Jobs and deliveries cards fail on their own with 'Couldn't load the scheduled jobs.' / 'Couldn't load recent deliveries.' and their own reload buttons
- [Phase 04]: 04-22: handle rule, @-stripping (normalizeGithubHandle / isValidGithubHandle / githubProfileUrl) and the invite outcome copy (InviteOutcomeAlert) live in entities/GitHub, shared by UserForm and UserAdminActions
- [Phase 04]: 04-22: the invite checkbox and the no-token line share one condition (valid handle in the field); a loading or failed GitHub status shows neither and sends no send_invite
- [Phase 04]: 04-22: GitHub handle is the first row-menu item for every active user, own row included; after an invite the edit modal shows only the outcome Alert with a Close footer
- [Phase 04]: 04-23: createUser and patchUser also invalidate GitHubUnmapped and GitHubStatus (entities/User cacheTags), so a handle save that binds an unmapped account refreshes the card and the unmapped count
- [Phase 04]: 04-23: map and dismiss invalidate their tags on failure too, so a stale row (unmapped_account_not_found) leaves on the refetch
- [Phase 04]: 04-23: unmapped 'last seen {day}' uses the browser's local day for the timestamp and today; per-row busy state lives in the row and each control reports through onBusyChange
- [Phase 04]: 04-24: Compose v5.6.1 recreate-before-migrate outage recorded as current behaviour (ADR 0016 follow-up: run migrate before up); no deploy script changed
- [Phase 04]: 04-24: _docs/MIGRATIONS.md is English, updated in English; SkuTickr-era ops sections left alone

- [Phase 4 close]: Deployed release 20261108-042812-42b4405 (pre-deploy snapshot at 0011; migrate ran as its own step before `up`; production now at alembic 0012; worker container healthy, heartbeat + friday_drafts catch-up for 2026-W45). 24 plans in 17 waves (8 planned, split after plan-checker scope blocker); code review 4 lanes + R2: 1/1 critical, 27/27 warning fixed; 04-SECURITY 58 threats, threats_open 0 (2 accepted); 04-VERIFICATION passed 150/150 (re-verified after UI-audit fixes); UAT 18/18 with live GitHub deliveries in production (sandbox repo hook, now deleted; sandbox archived); UI audit 21/24 (top 3 fixed). MCP surface is 25 tools. Next migration 0013. Tests: api 2002 (+3 load), ui 937. No GitHub hook is live and no GITHUB_TOKEN is on the box (least privilege) — see Blockers.
- [Phase 08]: 08-01: ensure_assignment_allowed compares sets minus the actor; first statement of create_ticket (no id consumed) and of update_ticket when 'assignees' is in the patch
- [Phase 08]: 08-01: tests grant the sub-lead flag opt-in via conftest _make_sub_lead(user); conftest defaults stay plain members
- [Phase 8]: Phase 8 08-02: LEAD_ONLY_KEYS (github_login, send_invite, can_assign) forces require_lead before the lookup on any row, own included; the flag write sits in the profile savepoint with an ids-only audit line
- [Phase 8]: Phase 8 08-02: whoami me.can_assign_others uses authz.can_assign_others(me), the same predicate as the service rule; teammates stay {id, username, name}
- [Phase 8]: Phase 8 08-03: canAssignOthers = is_active && (lead || can_assign === true); isSubLead = !lead && can_assign === true (display only); a missing can_assign counts as false. Components ask selectCanAssignOthers / isSubLead, never can_assign
- [Phase 8]: Phase 8 08-03: the sub-lead toggle is one Users row item (active, non-lead, non-self rows) sending PATCH /users/{id} {can_assign: !user.can_assign}; no optimistic update, the Users tag invalidation refetches
- [Phase 08]: Phase 8 08-04: ASSIGNEES_FORBIDDEN plus withAssignee/withoutAssignee live in entities/Ticket, shared by the sidebar, New ticket and the bulk bar (no feature-to-feature import)
- [Phase 08]: Phase 8 08-04: a member's assignee write is always the cached list plus or minus only the viewer; the bulk member path skips tickets with nothing to change
- [Phase 08]: Phase 8 08-04: every bulk patch catches failures (selection kept, onDone skipped); any assignee forbidden toasts ASSIGNEES_FORBIDDEN and rereads /auth/me once via useLazyMeQuery
- [Phase 08]: Phase 8 08-05: ADR 0026 amends ADR 0010 (two roles, no catalog, plus one lead-set capability flag); 0010 stays accepted and unedited
- [Phase 08]: Phase 8 08-05: the assignment check is the one row-dependent exception to authorization-before-existence (404 before 403), recorded in ADR 0026, ARCHITECTURE rule 2/34 and CLAUDE.md
- [Phase 09]: Phase 9 links: update order is parse, equal-set no-op, rights (403), self, cap 30, existence, loop; create checks rights before any id is taken
- [Phase 09]: DEPENDENCY_CHANGE is always notify=False; core/dep_graph.find_cycle is shared by roadmap and ticket links
- [Phase 09]: Migration tests are pinned to their own revisions (CAL_REV, SUB_REV) so HEAD moves never break table-set asserts
- [Phase 9]: 09-02: dependency_service is the read-only model (row_summaries, ticket_block, tree, phase_graph); ticket_service never imports it; two ticket_links statements per list response
- [Phase 9]: 09-02: dependency tree caps 30 levels / 200 nodes (repeats count), expand-once BFS with a truncated flag
- [Phase 9]: 09-02: DependencyTree types are only in openapi.json (tickets tag not generated); 09-05 hand-writes them
- [Phase 09]: Backfill links only plain UL-n items of the Нужны clause; every other shape is reported with suggested keys (dry run: 423 links on 163 tickets, 16 ambiguous findings)
- [Phase 09]: backfill-dependencies --from-json is preview only and opens no database; --apply goes through update_ticket(notify=False) per ticket in a savepoint, one commit
- [Phase 09]: 09-04: MCP depends_on keeps null as unchanged and [] clears (tz_refs pattern); dependency rows carry only key, wrapped title, status, closed
- [Phase 9]: 09-05: the hand-written TicketReadiness keeps the generated optional fields; readinessView treats missing fields as nothing open
- [Phase 9]: 09-05: Ready derives from an empty blocked_by plus IDEA/BACKLOG/TODO, not from readiness.ready, so tag and keys cannot disagree
- [Phase 9]: 09-05: describeEvent's 3-shown helper is renamed shortList and shared by the ТЗ and dependency lines
- [Phase 09]: 09-06: the barrel exports the tree answer type as DependencyTreeAnswer; the component takes the name DependencyTree
- [Phase 09]: 09-06: the dependency tree is max-content wide and scrolls in its region; titles ellipsize at 240px (no DocsTree shrink rules)
- [Phase 09]: 09-06: codes with a global line keep it on the Dependencies card; only unknown codes read the generic dependency line
- [Phase 9]: 09-07: only the exact ?view=graph picks the phase graph; switches write the URL with replace
- [Phase 9]: 09-07: the graph widget mounts (and fetches) only while Graph is selected; its cache tags are [Phase num, TicketDeps]
- [Phase 9]: 09-07: a Needs chip focuses its target with preventScroll so scrollIntoView (smooth unless reduced motion) is the only scroll
- [Phase 09]: ADR 0027 amends ADR 0026's scope (can_assign also covers dependency links) without editing 0026
- [Phase 09]: Phase 9 is green locally: 6066 api tests, 3245 UI tests, empty contract diff; backfill apply waits for the lead's yes
- [Phase 10]: apply_updates returns ApplyResult(replies, intents); query intents leave the poll transaction as plain data and are answered in one committed session per batch (ensure_current first, savepoint per query)
- [Phase 10]: Bot answers are plain text; every title and display name goes through telegram_cards.safe (full-width at sign and solidus, controls and bidi stripped)
- [Phase 10]: The /t handler reads the batch's team_status before cycle info so the week key reflects the lazy week close
- [Phase 10]: Private intents carry user_id (the linked account) and asker (the sender id); still_allowed re-checks both in the answers' session
- [Phase 10]: Linked private chats get help_text(private) at RANK_HELP for unknown text and a bare /start (D-20); unlinked chats keep HELP_TEXT for every text
- [Phase 10]: 10-03: fit_lines takes (header, rows, cap, link, budget); the /t card's old fitter is renamed fit_text
- [Phase 10]: 10-03: list answers cap at 15 rows, end with '…and N more → link' or the bare link, headings are not rows; empty lists answer one sentence plus the link
- [Phase 10]: 10-03: /daily passes only names and Blocker texts to the renderer (never Progress or Help); /review never shows a PR number, repo or URL
- [Phase 10]: 10-04: meeting_service.team_upcoming filters audience == team itself and returns TeamOccurrenceView with no call link, doc or notes path, RSVP or id; the group never uses visible_clause(SYSTEM)
- [Phase 10]: 10-04: /me shows mentions (key and title only) and the Friday report status only in a linked private chat; the team chat gets the week and the reviews
- [Phase 10]: 10-04: /find lists tickets only, each row with its own ticket link (no search link, D-21), never echoes the query
- [Phase 10]: 10-05: bot query limits live in the one worker's memory (windows count admissions; a dropped question takes no window place); take_due runs only when the answers' session has room, so a question waits rather than being lost
- [Phase 10]: 10-05: the menu is the 15 query commands plus stop (default scope) and the 15 (all_group_chats), published after every ok getMe; a scope failure is logged by code and the next scope still tried
- [Phase 10]: 10-06: ADR 0023 keeps frontmatter status accepted (docs_sync fails closed on unknown statuses); the amendment shows as 'accepted (amended by 0028)' in the index and a blockquote
- [Phase 10]: 10-06: the Settings → Telegram command hint shows whenever Telegram is on, including the link waiting/expired states
- [Phase 11]: 11-02: views and composite types live in Schema.models with Model.kind; the page header counts models only and adds views/composite types when present
- [Phase 11]: 11-02: an entity without scalar fields (and every entity of the entities-only diagram) is a bare quoted name line; 11-05 must confirm it and }o--o{ with the real mermaid
- [Phase 11]: 11-01: mermaid 12.2.0 exact pin (lead-approved, --before=2026-10-31, 116 lock entries all <= 2026-10-31, no install scripts); one lazy import('mermaid'), strict + htmlLabels off + dagre + classic + ten-key secure list; CSP unchanged
- [Phase 11]: 11-03: the generated root is reserved through doc_outline.RESERVED_ROOTS (repo roots plus generated/); REPO_ROOTS unchanged
- [Phase 11]: 11-03: write_generated_page compares only title and body; an equal body with a new sha writes nothing, so 11-04 keeps shas and GENERATOR_VERSION in db_schema_state
- [Phase 11]: 11-03: migration 0023 rebuilds doc_pages (batch, recreate always) and the downgrade parks generated pages as archived repo pages; the re-upgrade brings them back
- [Phase 11]: 11-04: the schema refresh needs no token (GitHubClient.public, anonymous without GITHUB_TOKEN); a request period r:<seq> already handled by an earlier run makes no GitHub call, so the nightly run and a pending request cost one check
- [Phase 11]: 11-04: a failed check records only db_schema_state (code from ERROR_CODES) and raises DbSchemaRefreshError whose text is the code; the page and the last good commit facts stay
- [Phase 11]: 11-05: the generator's goldens parse with mermaid 12.2.0 unchanged; the UI reserves generated/ via RESERVED_ROOTS (mirror of doc_outline); history credits Generator with the short sha
- [Phase 11]: 11-06: the lead's DB schema Resync only bumps the worker's request counter (never GitHub); pending coalesces, a 30 s floor after the last request (Resync or push) is 429 rate_limited; the status block nulls repo/path/branch and pending while off
- [Phase 11]: 11-07: ADR 0029 records the doc_pages rebuild (a table others reference) as a deviation from MIGRATIONS' rebuild rule; a later rebuild of a referenced table repeats its three checks and the migration proof and gets its own ADR
- [Phase 11]: 11-08: the UAT stack runs with DB_SCHEMA_REPO empty; checks 4 and 5 (the worker with the default repo, the real planktonic read) run last and only with the lead's yes, since they read api.github.com and replace the fixture page
- [Phase 12]: 12-01: telegram_destinations stores a chat id only on a channel row (ck_telegram_destinations_chat); user DM and team chat ids stay in users / telegram_state and are read at claim time
- [Phase 12]: 12-01: a user_dm publication is a dm outbox row with destination_id and topic; kind pub is reserved for chat destinations and no code writes it yet
- [Phase 12]: 12-02: a user_dm publication is a dm outbox row with destination_id and topic, claimed alone; subscriptions baselined at the current store
- [Phase 12]: 12-03: record_pr_snapshot writes nothing (updated_at included) when a snapshot changes no field; record_pr_review keeps the newest review per reviewer for every org PR
- [Phase 12]: 12-04: waiting_ids (the header count and the committed waiting set) holds only the waiting PRs the recipient may see; own PRs go by the numeric id when both sides have one, else the login ignoring case
- [Phase 12]: 12-04: a repo outside the org is shown in full with no link; under a tight budget the two sections take turns adding rows, and a row that does not fit stops its section

### Pending Todos

None yet.

### Blockers/Concerns

- [Before invites — user action]: measure Cloudflare ~16 KB throttling from teammates' Russian connections (the main JS bundle is 1.6 MB raw / ~534 KB compressed; if it stalls, code-split or revisit serving through Cloudflare). The production `users` audit was done on 2026-11-07: only `andrew`, id 1, no case duplicates, now `lead`.
- [UI backlog]: `.planning/todos/pending/` has 1 low-priority item from Phase 1 UAT (stale "temp password" tag in the Users list); the phone-width app shell todo was closed by 03-07.
- [After Phase 4 — user action]: no GitHub hook is live. To turn automation on for every org repo: `gh auth refresh -h github.com -s admin:org_hook`, then create the org hook with the box secret piped from the env file (recipe in deploy/README.md "GitHub"); then set `GITHUB_HOOK_SCOPE=org` / `GITHUB_HOOK_ID` if a token is added.
- [After Phase 4 — user action, optional]: add a fine-grained `GITHUB_TOKEN` (org-owned; read Contents/Metadata/Pull requests/Commit statuses, Webhooks R/W, Members R/W) to enable the fetched resync, nightly reconcile, missed-delivery sweep and org invites. Without it, resync recomputes from stored snapshots.
- [After Phase 4]: production ticket ids start at UL-3 (UL-1/UL-2 were the deleted smoke-test tickets; ids are never reused).
- [Phase 6]: It is unknown whether «Еженедельные отчёты» is a Telegram group, a supergroup topic or a channel. Resolve this in research.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 261213-1l3 | Language switcher (ru/en, Russian default) in the header | 2026-12-13 | 89a16ad9 | [261213-1l3-add-a-language-switcher-to-the-header-ne](./quick/261213-1l3-add-a-language-switcher-to-the-header-ne/) |

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-11-26T01:17:08.000Z
Stopped at: Completed 12-04-PLAN.md
Resume file: None
