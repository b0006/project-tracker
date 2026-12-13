# Phase 13 — deferred items and cross-wave leftovers

Collected by the orchestrator while waves execute. Everything here is routed to plan **13-16**
(the shared/final sweep) unless marked as a lead decision.

| # | Found in | Item | Disposition |
|---|---|---|---|
| 1 | 13-06 | `errorMessage()` / `getErrorCode` copy in `shared/api` — deliberately untouched by report, roadmap and ТЗ alerts | **Closed by 13-16** (`110a531a`): 118 codes → `error.<code>` keys, code set unchanged, `hasErrorCopy()` replaces 13 `GENERIC_ERROR` equality checks |
| 2 | 13-09 | Shared weekday / month name tables | **Closed by 13-16** (`bbb6ccaa`): `WEEKDAYS_RU`/`MONTHS_RU`, one `ruForm()` rule for plural agreement |
| 3 | 13-10 | `ui/src/features/DocHistory/VersionBanner.tsx` writes the stored `change_note` as `Restored version {n}` in English, while the toast (`docs.restoredToast`) is translated. History rows are rendered back to users, so a Russian restore leaves a permanent English row in Doc history. | **Lead decision** → either localize at write time (the note is app-generated, and team docs are Russian) or declare it data and leave it |
| 4 | 13-10 | Dead `GENERATED_TAG_TOOLTIP` export dropped from `entities/Doc/index.ts` during the sweep | Done in `4598e324`, no follow-up |
| 5 | 13-15 | `e874a7d2` (README + `_docs/DEPLOYMENT.md` + `_docs/MIGRATIONS.md` into Russian) is the **lead's own commit**, made concurrently with wave 15 (confirmed 2026-12-13); outside Phase 13's UI-only scope, no UI source touched. Now stale line: `React 19 … (FSD, англоязычный UI)` — the UI is RU-by-default bilingual once Phase 13 lands | After the phase: update that line in both the EN and RU README; not Phase 13 work |
| 6 | 13-15 | Same commit translates the pre-existing English error «There is no self-signup» → «Самостоятельная регистрация отключена», which contradicts ADR 0021 (`/group12` self-registration exists) | Pre-existing doc bug (was wrong in English first), fix separately from Phase 13 |

## Human (UAT) checks owed by the completed waves

Automated tests pin the language to `en` and assert exact English, so the Russian rendering is
verified by a person only (`human_judgment` rows in each SUMMARY's coverage):

- Shell (header + sidebar) and the RU default + switcher persistence
- My Work, notifications, Settings, Team
- Board + lists + Quick open + Create/Take/Copy-branch/Bulk
- Ticket page, comments, attachments, activity
- Report (my + team), Roadmap + Phase + timeline, ТЗ coverage, Meetings
- Docs (tree, view, editor, history, comments)
