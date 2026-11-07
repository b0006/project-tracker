---
status: complete
phase: 03-friday-report-and-team-dashboard
source: [03-01-SUMMARY.md, 03-02-SUMMARY.md, 03-03-SUMMARY.md, 03-04-SUMMARY.md, 03-05-SUMMARY.md, 03-06-SUMMARY.md, 03-07-SUMMARY.md, 03-REVIEW-DISPOSITION.md]
started: 2026-11-07T23:10:00Z
updated: 2026-11-07T23:40:00Z
---

## Method

YOLO self-verification: the user asked the orchestrator to verify the work itself (no human in the loop).

- **Local stack from cold:** a fresh scratch SQLite DB (session scratchpad) migrated 0001→0011 with real Alembic; `cli seed` (dev fixture users `admin`, `claude`, `qa`), `cli set-role admin lead`, and three extra members created with `cli create-user` (one with a long Russian name: «Александра Константиновна Иванова-Петровская»). API: uvicorn on :8100 with the final code (restarted after the R2 fixes). UI: Vite dev server on :5173.
- **Fixture data over REST** (`fixture.py` in the scratchpad): 25 tickets planned into this week with real STATUS_CHANGE events (DONE, IN_REVIEW, IN_PROGRESS, BLOCKED), `spec:login` / `spec:report` labels, three unassigned cycle tickets, one member with 8 in-progress tickets, two @mention comments. Two tickets' status-change events were backdated 4 and 5 days on the scratch DB to produce stuck tickets; 12 fake closed cycles gave one ticket "Carried ×12".
- **Browsers:** the desktop app's built-in browser (lead `admin`, member `qa`) and the chrome-devtools browser (isolated contexts per user) for popups and animation-dependent checks — the built-in pane was hidden during the run, which stalls `requestAnimationFrame` (measured 0 fps), so AntD enter/leave animations (Mentions dropdown, Drawer close) were verified in chrome-devtools instead. Widths: desktop, 1280, 1024, 768, 375, 320 px.
- **MCP:** `mcp_smoke.py` through the official `mcp` SDK streamable-HTTP client with per-user `skut_` API tokens.
- **Today:** 2026-11-08 02:xx MSK (Sunday of ISO 2026-W45); the W45 window is Mon Nov 2 → Mon Nov 9 MSK.

## Current Test

[testing complete]

## Tests

### 1. Cold start: migration 0011 and the append-only snapshot
expected: 0010 → 0011 runs on an empty DB; the API boots; submissions cannot be changed at the DB level.
result: pass
evidence: Alembic log "Running upgrade 0010 -> 0011, reports and mentions". After a submit, `UPDATE weekly_report_submissions …` and `DELETE FROM weekly_report_submissions` both fail in sqlite3 with "weekly_report_submissions is append-only".

### 2. Member opens a deterministic Friday draft (REP-01)
expected: «Что сделано / Что планируем / Сложности», one line per UL-n; «Сложности» empty with the hint; blocked tickets only as hints.
result: pass
evidence: qa's draft — «Что сделано»: `- UL-6 Форма входа: показать ошибку сети`, `- UL-7 Страница отчёта: автосохранение черновика (на ревью)`; «Что планируем»: UL-2, UL-8, UL-9 (one line each, no duplicates of «Сделано»); «Сложности» empty with «Опишите своими словами…»; "Your blocked tickets, in case they belong here" lists UL-9. The lead's draft listed only the lead's own tickets.

### 3. Edit, autosave, validation, preview → confirm submit (REP-02)
expected: autosave with revision; unknown UL-n rejected; preview shows the channel block; confirm stores a snapshot.
result: pass
evidence: typing in «Сложности» showed "Saved 17:20" after the debounce. Submit with `UL-999` in the text → alert "Some ticket keys in your report don't exist… UL-999" (422 `unknown_ticket_keys`). After fixing the text: the preview modal showed exactly "QA Teammate (@qa) / Что сделано: … / Сложности: …", the textareas were read-only during the flow, and Submit report → "Report submitted for 2026-W45." with the Submitted tag; `weekly_report_submissions` row v1 (360 chars rendered).

### 4. Lead team report: X/Y submitted, missing, create drafts, copy (REP-03, REP-04)
expected: "1/5 submitted" (members only), missing list, Create missing drafts never overwrites, one-click copy in the channel format.
result: pass
evidence: /report/team as admin: "1/5 submitted", Not submitted yet: Claude Code, Александра Константиновна Иванова-Петровская, Владимир Кузнецов, Екатерина Смирнова — each "No draft yet"; channel text "Еженедельный отчёт · 2026-W45 (2–6 ноября)" + qa's block; helper "4 people haven't submitted yet. Copying now leaves them out." Create missing drafts → all four "Draft started". Copy team report → "Team report copied. Paste it into «Еженедельные отчёты»."

### 5. Members cannot see the team report
expected: a member gets a report-specific 403 on /report/team and `forbidden` over MCP.
result: pass
evidence: qa on /report/team: "Leads only — Only a team lead can see the team report. Your own report is under Report. [Go to my report]". MCP `team_report` as qa: "Only a lead can do that. (code: forbidden)".

### 6. The whole loop over MCP (REP-07)
expected: draft → polish → submit from an AI client, preview by default.
result: pass
evidence: `mcp_smoke.py` as claude: tools/list = 23 tools; `draft_weekly_report` → draft_id, revision, sections, problems_hint, rules; `submit_weekly_report` without confirm → `applied: false` with the rendered block; with `confirm: true` → `applied: true, version: 1, revision: 2`.

### 7. Team view: who runs what, Free + suggested next, last active by day (DASH-01, DASH-05)
expected: per person current / in review / blocked, "Free" (never "idle") with a suggested unassigned cycle ticket, day-granularity activity, no per-person counts.
result: pass
evidence: /team listed Admin (You), Claude Code, QA Teammate, Иванова-Петровская, Кузнецов, Смирнова in name order with "Active today" / "No activity yet"; Смирнова "Free" + "Suggested next: UL-13 Unassigned: onboarding checklist" (the HIGH one first); no numbers per person anywhere on the page.

### 8. Stuck tickets, cycle and spec progress (DASH-03, DASH-04)
expected: tickets with no status change for 3+ days flagged on tickets, oldest first; "X of Y tickets done"; spec closed/total.
result: pass
evidence: QA's card: UL-7 "Stuck · 4 days", UL-9 "Stuck · 5 days"; Stuck panel: UL-9 (5 days) then UL-7 (4 days); "2 of 21 tickets done" (no percentage; the bar announces "2 of 21 tickets done"); Specs "spec:login 1 / 4 closed", "spec:report 1 / 4 closed".

### 9. My work (DASH-02)
expected: my cycle tickets, waiting on me (mentions), report status.
result: pass
evidence: admin's / showed This week (In progress UL-2, In review UL-12), My report card (Not started → after opening /report "Draft · last saved"), Waiting on you with the mention rows, Cycle progress, Updates on tickets I watch.

### 10. @mentions ring the bell even without watching (MENT-01)
expected: `@username` in a comment notifies that person (reason mention) and shows in Waiting on you; code spans don't count; mention autocomplete inserts without submitting.
result: pass
evidence: qa typed "Thanks! @ad" → the dropdown offered "Admin @admin"; Enter inserted `@admin ` and did not submit; posted. DB: admin (not a watcher of UL-10) got one `mention` notification with payload `mentions: ["admin"]`; the assignee got `assigned`; admin was not added as a watcher. The earlier "`@admin` in code" comment produced no mention. Admin's bell: "QA Teammate mentioned you" + the excerpt; Waiting on you listed both mentions; the mark-read check removed the UL-11 row.

### 11. REST and MCP parity for the read model (DASH-06)
expected: team status, my work, spec progress over REST and MCP.
result: pass
evidence: the UI used `GET /team/status`, `/me/work`, `/specs/progress` (network log, 200 each); MCP lists `team_status`, `my_work`, `spec_progress` among the 23 tools; the parity tests in `test_team_*` compare both outputs (suite green).

### 12. Responsive layout and the phone shell (UI-SPEC, closes the Phase 1 todo)
expected: no horizontal scroll at 375/320; Sider replaced by a Drawer; long names and 8+ tickets fit.
result: pass
evidence: at 375 and 320 px `scrollWidth == innerWidth` on /, /team, /report, /report/team, /users; no `.ant-layout-sider`; "Open navigation" opens the Drawer (aria-expanded true) and picking Team closes it; Back closes it. At 1280 and 768 px the long Russian name ellipsizes, Кузнецов's 8 tickets need no inner scroll, no card overflows. (A Drawer that stayed open after a Back between two synthetic history entries led to the hardening in `65db09d`.)

### 13. Phase 2 visual backstops (WINDOWS #1–#3)
expected: Plan bar wraps at 768 without covering the first row; Carried ×12 + Mid-cycle wrap inside a card; the board's cycle filter survives a reload.
result: pass
evidence: /cycles?plan=1 at 768 px — the Planning bar wraps to two rows above the table; /board at 1024 px — "Mid-cycle" and "Carried ×12" sit inside UL-8's card (no overflow); /board?cycle=current reload keeps "This week" selected. WINDOWS.md #1–#6 marked fixed.

## Summary

total: 13
passed: 13
issues: 0
pending: 0
skipped: 0

## Gaps

None. Two environment notes (not product defects): the built-in browser pane was hidden, so `requestAnimationFrame` ran at 0 fps and AntD enter/leave animations could not complete there (verified in the chrome-devtools browser instead); scripted logins hit the 5/minute login rate limit once (expected behaviour).
