# Architecture Decision Records

Each ADR records a deviation from `docs/pattern-library/` (or another decision worth keeping), in the pattern library §11 template: front matter `id`, `title`, `status`, `date`, `deciders`, then Context, Options considered, Decision, Consequences, Follow-ups. One page at most, title under 10 words.

New deviations take the **next free number**: one above the last row of the table below. Never reuse or renumber. To replace a decision, add a new ADR and set the old one's status to `superseded by NNNN`. The architecture overview is [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

| # | Title | Status | Link |
|---|---|---|---|
| 0001 | Keep the layer-first backend layout | accepted | [0001](0001-layer-first-backend-layout.md) |
| 0002 | ADRs live in docs/adr | accepted | [0002](0002-adr-location.md) |
| 0003 | Error envelope is {detail, code} | accepted | [0003](0003-error-envelope-detail-code.md) |
| 0004 | Stateless JWTs revoked by token_version | accepted | [0004](0004-stateless-jwt-with-token-version.md) |
| 0005 | Tests build the schema with create_all | accepted | [0005](0005-tests-build-schema-with-create-all.md) |
| 0006 | Migrations run in the api command until Phase 4 | superseded by 0016 | [0006](0006-migrations-in-api-container-command.md) |
| 0007 | Generate the client with @rtk-query/codegen-openapi | accepted | [0007](0007-rtk-query-codegen-openapi.md) |
| 0008 | Keep NNNN_slug migration file names | accepted | [0008](0008-migration-file-naming.md) |
| 0009 | English UI strings without i18n | accepted | [0009](0009-english-ui-without-i18n.md) |
| 0010 | Two fixed roles, no permission catalog | accepted | [0010](0010-two-fixed-roles-no-permission-catalog.md) |
| 0011 | Defer FSD boundary lint | accepted | [0011](0011-fsd-boundary-lint-deferred.md) |
| 0012 | Single-use refresh JWTs with a jti denylist | accepted | [0012](0012-refresh-jwt-denylist.md) |
| 0013 | time-machine instead of freezegun for test time | accepted | [0013](0013-time-machine-instead-of-freezegun.md) |
| 0014 | Reads may close cycles until the Phase 4 worker | accepted | [0014](0014-lazy-cycle-lifecycle-on-read-paths.md) |
| 0015 | AppError carries an additive extra payload | accepted | [0015](0015-app-error-extra-payload.md) |
| 0016 | Worker container and one-shot migrate | accepted (supersedes 0006) | [0016](0016-worker-container-and-migrate-one-shot.md) |
| 0017 | GitHub status by snapshot and recompute | accepted | [0017](0017-github-status-snapshot-recompute.md) |
| 0018 | A github system user marked is_system | accepted | [0018](0018-github-system-user.md) |
| 0019 | MCP tool budget raised to 30 | accepted | [0019](0019-mcp-tool-budget-30.md) |
| 0020 | Features may import the MarkdownEditor feature | accepted | [0020](0020-features-may-import-markdown-editor.md) |
| 0021 | Self-registration at /group12 and email-link sign-in | accepted | [0021](0021-self-registration-and-email-link-sign-in.md) |
| 0022 | MCP tool budget raised to 36 and allocated per phase | accepted | [0022](0022-mcp-tool-budget-36.md) |
| 0023 | Telegram notifications from the bell over long polling | accepted (amended by 0028, 0030) | [0023](0023-telegram-notifications.md) |
| 0024 | Soft WIP limits, async daily and their two MCP tools | accepted | [0024](0024-soft-wip-limits-async-daily.md) |
| 0025 | Meeting calendar: occurrences in the organizer's zone, one notify job, tokenized ICS, MCP cap 37 | accepted | [0025](0025-meeting-calendar.md) |
| 0026 | Sub-leads by a lead-set can_assign flag, not a role | accepted | [0026](0026-sub-lead-can-assign-flag.md) |
| 0027 | Ticket dependency links edited by leads and sub-leads | accepted | [0027](0027-ticket-dependency-links.md) |
| 0028 | Read-only bot queries in the team chat | accepted | [0028](0028-read-only-bot-queries.md) |
| 0029 | DB schema view: mermaid diagrams in Docs and a generated read-only schema page | accepted | [0029](0029-db-schema-view.md) |
| 0030 | PR digest: an org-wide PR store and generic Telegram publications | accepted | [0030](0030-pr-digest-publications.md) |
| 0031 | Phase dates and one on-track rule computed by the server | accepted | [0031](0031-phase-dates-on-track.md) |
| 0032 | What can I take next: available tickets and ranked suggestions (MCP cap 39) | accepted | [0032](0032-what-can-i-take-next.md) |
