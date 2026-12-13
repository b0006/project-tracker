# Phase 13 — deferred items and cross-wave leftovers

Collected by the orchestrator while waves execute. Everything here is routed to plan **13-16**
(the shared/final sweep) unless marked as a lead decision.

| # | Found in | Item | Disposition |
|---|---|---|---|
| 1 | 13-06 | `errorMessage()` / `getErrorCode` copy in `shared/api` — deliberately untouched by report, roadmap and ТЗ alerts | Plan 13-16 owns the error-copy map |
| 2 | 13-09 | Shared weekday / month name tables | Plan 13-16 (date helpers) |
| 3 | 13-10 | `ui/src/features/DocHistory/VersionBanner.tsx` writes the stored `change_note` as `Restored version {n}` in English, while the toast (`docs.restoredToast`) is translated. History rows are rendered back to users, so a Russian restore leaves a permanent English row in Doc history. | **Lead decision** → either localize at write time (the note is app-generated, and team docs are Russian) or declare it data and leave it |
| 4 | 13-10 | Dead `GENERATED_TAG_TOOLTIP` export dropped from `entities/Doc/index.ts` during the sweep | Done in `4598e324`, no follow-up |

## Human (UAT) checks owed by the completed waves

Automated tests pin the language to `en` and assert exact English, so the Russian rendering is
verified by a person only (`human_judgment` rows in each SUMMARY's coverage):

- Shell (header + sidebar) and the RU default + switcher persistence
- My Work, notifications, Settings, Team
- Board + lists + Quick open + Create/Take/Copy-branch/Bulk
- Ticket page, comments, attachments, activity
- Report (my + team), Roadmap + Phase + timeline, ТЗ coverage, Meetings
- Docs (tree, view, editor, history, comments)
