# Phase 5.3 deferred items

Out-of-scope discoveries logged during execution (not fixed in the plan that found them).

## From 05.3-02

- **`updated_at` / `created_at` serialise two ways (pre-existing).** `POST /api/v1/tickets` answers
  with the in-memory tz-aware value (`…Z`), while every answer built from a row read back from
  SQLite (`GET`, `PATCH`) has the naive value (no `Z`). The instant is the same; only the string
  differs, so a client comparing timestamps as strings across a create and a read sees a change
  that is not there. `test_ticket_tz.py::test_a_links_only_change_leaves_updated_at` compares GET
  values for that reason. Not caused by the ТЗ work; a fix belongs with `TimestampMixin` /
  `ticket_to_response` (for example, always emit UTC with `Z`).
- **MCP `tz_refs` over 200 elements.** The REST schema cap maps to `invalid_tz_refs`, but over MCP
  a list longer than `TZ_REFS_HARD_MAX` fails `TicketPatch` / `TicketCreate` validation and comes
  back as the generic validation `ToolError` without `(code: invalid_tz_refs)`. 31 to 200 codes do
  return `(code: invalid_tz_refs)` from the service. Harmless (the write is refused either way);
  a one-line mapping in the MCP tools if wanted.
