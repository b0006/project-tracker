# Phase 9: Ticket Dependencies - Pattern Map

**Mapped:** 2026-11-12
**Files analyzed:** 34 (new + modified)
**Analogs found:** 32 / 34 (graph widget and backfill parser have only partial analogs)

Guiding rule (RESEARCH "Key insight"): copy two shipped halves literally. **Data/graph half** = roadmap `phase_links` (`PhaseLink`, `_find_cycle`, `_cycle_error`, `_check_links`). **Per-ticket write half** = ТЗ links `tz_refs` (`_resolve_tz_refs`, `_set_tz_links`, `TZ_CHANGE`, `items_for_tickets`, `EditTicketTz`). Rights = Phase 8 `authz.can_assign_others`.

All analog paths below are git-tracked source (`api/src/...`, `ui/src/...`, `api/alembic/versions/...`).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/alembic/versions/0022_ticket_links.py` (new) | migration | DDL | `api/alembic/versions/0016_roadmap.py:80-96` + `0018_tz_coverage.py:67-84` | exact |
| `api/src/models/ticket_link.py` (new, or in `models/ticket.py`) + `models/__init__.py` export | model | CRUD | `api/src/models/roadmap.py:80-95` (`PhaseLink`) + `api/src/models/tz.py:72-86` (`TicketTzLink`) | exact |
| `api/src/core/dep_graph.py` (new) | utility (pure) | transform | `api/src/services/roadmap_service.py:495-516` (`_find_cycle`, lifted) | exact (find_cycle); role-match (layer_depths, capped_tree) |
| `api/src/core/dependency_lines.py` (new) | utility (pure parser) | transform | `api/src/core/tz_codes.py` (pure module shape) | partial |
| `api/src/core/enums.py` (mod) | config | — | existing `TZ_CHANGE` entry + comment (`enums.py:63-65`) | exact |
| `api/src/core/errors.py` (mod, docstring catalogue) | config | — | existing code list | exact |
| `api/src/services/authz.py` (mod) | service (rule) | request-response | `ensure_assignment_allowed` `authz.py:58-68` | exact |
| `api/src/services/ticket_service.py` (mod) | service | CRUD | its own `tz_refs` path (`:185-253`, `:295-356`, `:395-412`, `:529-539`) | exact |
| `api/src/services/roadmap_service.py` (mod) | service | — | import `find_cycle` from `core/dep_graph` (3 call sites `:546`, `:967`, `:1168`) | exact |
| `api/src/services/dependency_service.py` (new) | service (read model) | request-response, batch reads | `api/src/services/tz_service.py:322-357` (`items_for_tickets`) + `roadmap_service._views` | role-match |
| `api/src/schemas/ticket.py` (mod) | schema | — | `TzCodeInput`/`TZ_REFS_HARD_MAX`/`tz_refs` fields `ticket.py:32-43, 115-150`; reuse `TicketRefInput` `:16-18` | exact |
| `api/src/main.py` (mod, validation code map) | config | — | `main.py:177-180` (`tz_refs` too_long → `invalid_tz_refs`) | exact |
| `api/src/api/v1/ticket_responses.py` (mod) | adapter (mapper) | batch | its own `tz_service.items_for_tickets` call `:65-100` | exact |
| `api/src/api/v1/tickets.py` (mod: create passes `depends_on`; POST/DELETE single link; GET tree) | controller | request-response | `create_ticket_endpoint :156-180`; `watch`/`unwatch` pair `:327-354` | exact |
| `api/src/api/v1/roadmap.py` (mod: `GET /phases/{num}/graph`) | controller | request-response | `get_phase :85-93`, `_detail_response :50-57` | exact |
| `api/src/mcp_server/tools/tickets.py` (mod) | MCP adapter | request-response | `tz_refs` arg on `create_ticket :540-600` / `update_ticket :613-668`; `get_ticket :372-430` | exact |
| `api/src/mcp_server/serializers.py` (mod) | MCP serializer | transform | `_ticket_full(..., tz_items=_UNSET)` `:247-281` | exact |
| `api/src/mcp_server/tools/roadmap.py` (mod, `get_phase` rows readiness) | MCP adapter | request-response | same file's row builder | role-match |
| `api/src/mcp_server/server.py` (mod, instructions text) | config | — | `server.py:70-140` | exact |
| `api/src/cli.py` (mod: `backfill-dependencies`) | CLI | batch | `import-roadmap` `cli.py:461-528` (`_import_roadmap`, `_import_lines`, command) | role-match |
| `api/src/tests/test_ticket_dependencies.py` (new) | test | — | `api/src/tests/test_ticket_tz.py` | exact |
| `api/src/tests/test_dep_graph.py`, `test_dependency_lines.py` (new) | test (pure) | — | `api/src/tests/test_tz_codes.py` | exact |
| `api/src/tests/test_layering.py` (mod) | test | — | `_tz_link_writes` + 4 tests `:309-430` | exact |
| `api/src/tests/test_migrations.py` (mod) | test | — | `_sub_lead_migration :45-56`; tz up/down tests `:1592-1694` | exact |
| `api/src/tests/test_mcp*.py` (mod / new `test_mcp_dependencies.py`) | test | — | `api/src/tests/test_mcp_tz.py` | exact |
| `ui/src/entities/Ticket/model/types.ts`, `api/ticketApi.ts`, `index.ts` (mod) | entity / RTK | request-response | `patchTicket` `ticketApi.ts:149-188`, `searchTickets :253` | exact |
| `ui/src/entities/Ticket/ui/ReadinessTag.tsx`, `ui/DependencyTree.tsx` (new) | component | — | `ui/src/entities/Phase/ui/PhaseReadiness.tsx`; `ui/src/widgets/DocsTree/DocsTree.tsx` (AntD Tree) | role-match |
| `ui/src/shared/api/rtkApi.ts` (mod: `'TicketDeps'` tag) | config | — | `tagTypes` `rtkApi.ts:169-` | exact |
| `ui/src/entities/Phase/api/cacheTags.ts` (mod: `getPhaseGraph`) | config | — | `getPhase` entry | exact |
| `ui/src/entities/Notification/model/types.ts`, `lib/describeEvent.ts` (mod) | utility | transform | `TZ_CHANGE` / `describeTzChange` `describeEvent.ts:27, 79-89, 164` | exact |
| `ui/src/features/EditTicketDependencies/` (new) | feature component | request-response | `ui/src/features/EditTicketTz/EditTicketTz.tsx` | exact |
| `ui/src/pages/TicketPage/TicketPage.tsx` (mod) | page | — | `<EditTicketTz ticket={data} />` at `:136` | exact |
| `ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx`, `sortTickets.ts` (mod) | widget | — | Difficulty column `:129-137` (commit `55ce1b3e`), `CycleTableTicket` `sortTickets.ts:5-18` | exact |
| `ui/src/widgets/PhaseDependencyGraph/` (new) | widget | request-response | none (columns-by-depth layout); data via generated hook | **no analog** |
| `ui/src/pages/PhasePage/PhasePage.tsx` (mod: Segmented Table/Graph) | page | — | `ticketsSlot` at `PhasePage.tsx:107-111`; `Segmented` in `CyclesPage`/`TzPage` | exact |
| Docs: `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/adr/0027-*.md` + README + `ui/src/shared/lib/docAnchor.cases.json`, `_docs/MIGRATIONS.md`, `_docs/MCP-SETUP.md`, `CHANGELOG.md` | docs | — | ADR 0026 commit `aa74029f` | exact |
| Contract: `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts` | generated | — | export + codegen (never hand-edit) | n/a |

---

## Pattern Assignments

### `api/alembic/versions/0022_ticket_links.py` (migration)

**Analog:** `api/alembic/versions/0016_roadmap.py:80-96` (phase_links) with the timestamp/creator columns of `0018_tz_coverage.py:67-84`.

```python
# 0016_roadmap.py:80-96
op.create_table(
    "phase_links",
    sa.Column("phase_id", sa.Integer(), sa.ForeignKey("phases.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("depends_on_id", sa.Integer(), sa.ForeignKey("phases.id", ondelete="CASCADE"), primary_key=True),
    sa.CheckConstraint("phase_id <> depends_on_id", name="ck_phase_links_not_self"),
)
op.create_index("ix_phase_links_depends_on_id", "phase_links", ["depends_on_id"])
```
```python
# 0018_tz_coverage.py:81-82 (columns to add)
sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
```
Rules: `op.create_table` only (table-level FKs reflect, `alembic check` clean); no change to `tickets`, no batch mode; revision `"0022"`, down_revision `"0021"`; no app imports; downgrade = `drop_index` + `drop_table`.

---

### `api/src/models/ticket_link.py` (model)

**Analog:** `api/src/models/roadmap.py:80-95` + `api/src/models/tz.py:72-86`.

```python
# models/tz.py:72-86
class TicketTzLink(Base):
    """A ticket implements a ТЗ item. Deleting either drops the link."""
    __tablename__ = "ticket_tz_links"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True)
    tz_item_id: Mapped[int] = mapped_column(ForeignKey("tz_items.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    __table_args__ = (Index("ix_ticket_tz_links_tz_item_id", "tz_item_id"),)
```
```python
# models/roadmap.py:92-95 (CHECK form)
__table_args__ = (
    CheckConstraint("phase_id <> depends_on_id", name="ck_phase_links_not_self"),
    Index("ix_phase_links_depends_on_id", "depends_on_id"),
)
```
Module docstring like `models/tz.py:1-14` (no relationships: "async lazy loads go stale…"). Export from `models/__init__.py` (conftest `create_all`). No `relationship()` on `Ticket` (RESEARCH anti-pattern).

---

### `api/src/core/dep_graph.py` (pure utility)

**Analog:** `roadmap_service._find_cycle` `roadmap_service.py:495-516` — move verbatim as `find_cycle`, import it back into `roadmap_service` (3 call sites).

```python
def _find_cycle[N](edges: dict[N, list[N]], start: N) -> list[N] | None:
    visited = {start}
    path = [start]
    stack = [iter(edges.get(start, ()))]
    while stack:
        nxt = next(stack[-1], None)
        if nxt is None:
            stack.pop(); path.pop(); continue
        if nxt == start:
            return [*path, start]
        if nxt in visited:
            continue
        visited.add(nxt); path.append(nxt)
        stack.append(iter(edges.get(nxt, ())))
    return None
```
Add `layer_depths(nodes, edges)` (longest-path, visited guard) and `capped_tree(root, edges, *, max_depth=30, max_nodes=200) -> (tree, truncated)` (BFS, each node expanded once, repeats as leaves with `repeat: True`). Pure module header convention: `core/tz_codes.py:1-24` (docstring "Pure: no I/O and no service import", `from __future__ import annotations`).

---

### `api/src/core/dependency_lines.py` (pure backfill parser)

**Analog (shape only):** `api/src/core/tz_codes.py` (pure, regex at module level, raises nothing for data, returns classified results). Rule content comes from RESEARCH §"Backfill: parse rule" (anchor `^\s*(?:[-*]\s+)?\*\*Зависимости\.\*\*\s*(.*)$`, `Нужн[ыао]|Нужен`, depth-0 `;`/`,` splitting, parentheticals never link). Tests mirror `test_tz_codes.py` (parametrised pure cases).

---

### `api/src/services/authz.py` (add `ensure_dependency_change_allowed`)

**Analog:** `authz.py:48-68`.
```python
def can_assign_others(actor: Actor) -> bool:
    if isinstance(actor, SystemActor):
        return True
    return is_lead(actor) or bool(actor.is_active and actor.can_assign)

def ensure_assignment_allowed(actor: Actor, before: Iterable[int], after: Iterable[int]) -> None:
    if can_assign_others(actor):
        return
    changed = set(before) ^ set(after)
    changed.discard(actor.id)
    if changed:
        raise ForbiddenError("forbidden", ASSIGN_OTHERS_DETAIL)
```
New helper: `if set(before) != set(after) and not can_assign_others(actor): raise ForbiddenError("forbidden", DEPENDENCY_DETAIL)`.

---

### `api/src/services/ticket_service.py` (depends_on write path)

**Analog:** the file's own `tz_refs` path.

**Create — check before id is taken** (`:191-197`):
```python
ensure_assignment_allowed(actor, (), assignees)
...
# Before the insert, so a refused list writes no ticket and takes no id (D-10).
tz_items = await _resolve_tz_refs(db, tz_refs or [])
ticket = Ticket(id=await _next_ticket_id(db), ...)
```
→ `if depends_on: ensure_dependency_change_allowed(actor, (), ids)`, then cap + existence, all before `_next_ticket_id`.

**Create — event after CREATE** (`:244-253`):
```python
if tz_items:
    added, removed = await _set_tz_links(db, ticket=ticket, items=tz_items, actor_id=actor.id)
    await log_event(db, ticket=ticket, actor_id=actor.id, kind="TZ_CHANGE",
                    payload={"added": added, "removed": removed}, notify=False)
```

**Update — placement** (`:399-412`, before `ensure_current` at `:418-422`):
```python
if "assignees" in patch:
    current = {a.id for a in (ticket.assignees or [])}
    ensure_assignment_allowed(actor, current, patch["assignees"] or [])
    ...
tz_items: list[TzItem] | None = None
if "tz_refs" in patch:  # likewise
    tz_items = await _resolve_tz_refs(db, patch["tz_refs"])
    patch = {k: v for k, v in patch.items() if k != "tz_refs"}
```
Insert the `depends_on` block here (parse → set compare → rights → self → cap → existence → loop), strip the key from `patch`.

**Update — event** (`:529-539`): `if added or removed: await log_event(..., kind="DEPENDENCY_CHANGE", payload=..., notify=False)` (always `False`, D-04, not `notify=notify`).

**Validator** `_resolve_tz_refs` (`:295-317`): dedupe with `dict.fromkeys`, cap → 422, `select ... in_(...)`, missing sorted → `UnprocessableError("unknown_tz_items", ..., extra={"codes": missing})`. Copy with `parse_ticket_ref` and `unknown_ticket_keys` / `extra={"keys": [...]}`.

**Writer** `_set_tz_links` (`:321-355`): read current, diff, `delete(...).where(ticket_id == ..., X.in_(removed_ids))`, `db.add(Link(..., created_at=now, created_by=actor_id))`, flush, return sorted added/removed. Copy as `_set_dependency_links` (keys sorted by id). Also `add_dependency` / `remove_dependency` helpers that compute the new list and call the same path.

**Loop check** — copy `roadmap_service._check_links` (`:527-548`): load all edges once, replace this ticket's edges with the new list, sort adjacency by id, `find_cycle(edges, ticket.id)`, map ids → keys. Error shape from `_cycle_error` (`:519-524`):
```python
return UnprocessableError("phase_cycle", f"That makes phases wait on each other in a loop: {' → '.join(path)}.", extra={"path": path})
```
→ `"dependency_cycle"`. Do not import `dependency_service` from here (ticket_service docstring `:31-32` precedent).

---

### `api/src/services/dependency_service.py` (read model)

**Analog:** `tz_service.items_for_tickets` (`tz_service.py:322-357`).
```python
async def items_for_tickets(db, ticket_ids) -> dict[int, list[TicketTzView]]:
    """... One statement for the whole response (D-17), none for an empty list."""
    ids = list(dict.fromkeys(ticket_ids))
    if not ids:
        return {}
    stmt = (select(TicketTzLink.ticket_id, TzItem.code, ...)
            .join(TzItem, TzItem.id == TicketTzLink.tz_item_id)
            .where(TicketTzLink.ticket_id.in_(ids)))
    rows = (await db.execute(stmt)).all()
    out = {}
    for r in rows:
        out.setdefault(r.ticket_id, []).append(TicketTzView(...))
    return out
```
Functions: `row_summaries(db, ids)` (2 statements: needs⋈Ticket.status, blocks count group_by), `ticket_block`, `tree` (all edges once + `core.dep_graph.capped_tree` + one titles query), `phase_graph`. Readiness via `CLOSED_STATUSES` (`core/enums.py:31`). Model-only imports.

---

### `api/src/schemas/ticket.py`

**Analog:** `ticket.py:32-43` and the `tz_refs` fields.
```python
TZ_REFS_HARD_MAX = 200
class TicketCreate(TicketBase):
    tz_refs: list[TzCodeInput] = Field(default_factory=list, max_length=TZ_REFS_HARD_MAX, description=_TZ_REFS_DESCRIPTION)
class TicketPatch(BaseModel):
    tz_refs: list[TzCodeInput] = Field(default=None, max_length=TZ_REFS_HARD_MAX, description=_TZ_REFS_DESCRIPTION)
```
→ `depends_on: list[TicketRefInput]` (reuse `TicketRefInput` `:16-18`), `DEPENDS_ON_HARD_MAX = 200`. `BulkPatchItem(TicketPatch)` inherits. Add `DependencyRef`, `TicketReadiness`, `TicketDependencies`, tree node and phase graph models (RESEARCH "REST shapes").

### `api/src/main.py`
```python
# main.py:177-180
if "tz_refs" in loc[1:] and err.get("type") == "too_long":
    return "invalid_tz_refs"
```
→ same for `depends_on` → `too_many_dependencies`.

---

### `api/src/api/v1/ticket_responses.py`

**Analog:** own lines 65-100.
```python
# One ТЗ links query per response, skipped for an empty list.
tz = await tz_service.items_for_tickets(db, [t.id for t in tickets])
responses = [ticket_to_response(t, info.get(t.id), prs.get(t.id), phases..., tz.get(t.id)) for t in tickets]
```
Add `deps = await dependency_service.row_summaries(db, ids)` and a `deps` param on `ticket_to_response` (`depends_on`, `readiness`); `ticket_response` (single) adds `response.dependencies = await dependency_service.ticket_block(...)` like `response.tz_items`. Update module docstring.

---

### `api/src/api/v1/tickets.py` (create arg + single-link pair + tree)

**Create analog** (`:156-180`): add `depends_on=data.depends_on` beside `tz_refs=data.tz_refs`; `await db.commit()` then `ticket_response`.

**Pair analog** — watch/unwatch (`:327-354`):
```python
@router.post("/{ticket_ref}/watch", status_code=status.HTTP_204_NO_CONTENT)
async def watch_ticket(ticket_ref: str = TicketRef, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> None:
    ticket = await get_ticket_by_ref(db, ticket_ref)
    ...
    await db.commit()
```
New routes call `ticket_service.add_dependency` / `remove_dependency` (never name `TicketLink` in this module — `test_layering` session_delete rule would flag `db.delete(ticket)` at `:266`). `GET /{ticket_ref}/dependencies/tree?direction=` → `dependency_service.tree`. Always `get_current_user`.

### `api/src/api/v1/roadmap.py` (`GET /phases/{num}/graph`)
```python
@router.get("/phases/{num}", response_model=PhaseDetail)
async def get_phase(num: str = _PHASE_NUM, _: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> PhaseDetail:
    return await _detail_response(db, num)
```
Read-only; resolve phase by `normalise_num` path like `_detail_response :50-57`, then `dependency_service.phase_graph`.

---

### `api/src/mcp_server/tools/tickets.py` + `serializers.py`

**update_ticket** (`:613-668`): add `depends_on: list[TicketRefInput] | None = None`, docstring line like the `tz_refs` one, and
```python
if tz_refs is not None:  # null is "unchanged"; [] clears
    raw["tz_refs"] = tz_refs
```
**create_ticket** (`:540-600`): `tz_refs=tz_refs or []` pattern.
**get_ticket** (`:372-400`): after `tz = await tz_service.items_for_tickets(db, [t.id])`, fetch `dependency_service.ticket_block` and pass to `_ticket_full`.
**serializers `_ticket_full`** (`:247-281`): add `dependencies: Any | _Unset = _UNSET`; when set, emit `needs`/`blocks` rows with `"title": untrusted(r.title)`, plain keys/status, `ready`, `blocked_by`. Keep `_ticket_brief` list rows unchanged (D-17). Tool count stays 37; update `server.py:70-140` instructions and `_docs/MCP-SETUP.md`.

---

### `api/src/cli.py` (`backfill-dependencies`)

**Analog:** `import-roadmap` (`cli.py:461-528`).
```python
async def _import_roadmap(path, username, apply):
    async with SessionLocal() as db:
        user = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if user is None: raise NotFoundError("not_found", ...)
        if user.is_system: raise ConflictError("system_user", ...)
        if not is_lead(user): raise ForbiddenError("forbidden", ...)
        report = await roadmap_service.import_roadmap(db, actor=SYSTEM, ..., apply=apply, ...)
        if apply:
            await db.commit()
        return report, user.username

@app.command("import-roadmap")
def import_roadmap(file: Path = typer.Option(...), as_username: str = typer.Option(..., "--as"),
                   apply: bool = typer.Option(False, "--apply", help="... (default: preview)")) -> None:
    try:
        report, username = asyncio.run(_import_roadmap(file, as_username, apply))
    except AppError as e:
        raise _import_failure(e, "invalid_roadmap_file") from None
    for line in _import_lines(report, username):
        typer.echo(line)
```
Last line of a preview: `"Preview only: nothing was written. Run again with --apply to import."` (`:509`). Options: `--apply`, `--as` (optional; default SYSTEM), `--report <path>`, `--from-json <file>` (D-14, never writes). Apply via `ticket_service.update_ticket(..., notify=False)` per ticket (the ТЗ importer precedent). Parsing lives in `core/dependency_lines.py`.

---

### Tests

- **`test_layering.py`** `:309-430`: generalise `_tz_link_writes(tree)` / `_mentions_tz_link` to take `(model, table)`; add `TicketLink`/`ticket_links` versions of `test_the_tz_link_rule_catches_every_write_form`, `..._lets_reads_and_other_writes_pass`, `test_only_ticket_service_writes_tz_links`, `test_the_tz_link_rule_sees_the_writer`.
- **`test_migrations.py`** `:40-56`: add `_deps_migration()` via `_load_migration("ticket_links", ...)`, `HEAD = _DEPS.revision`, pin `SUB_REV`; up/down tests copied from `:1592-1694` (set `PRAGMA foreign_keys=ON` before asserting cascade).
- **`test_ticket_dependencies.py`**: model on `test_ticket_tz.py` (REST create/patch/bulk, codes, one event, equal set no event) + Phase 8 rights cases (`test_authz_matrix.py`), refused patch leaves no cycle change.
- **MCP**: model on `test_mcp_tz.py`; `test_mcp.py:342-358` name/cap lock unchanged (37).
- **Docs**: `test_doc_outline.py:61-66` needs a `docAnchor.cases.json` case for ADR 0027.

---

### `ui/src/features/EditTicketDependencies/` (new card)

**Analog:** `ui/src/features/EditTicketTz/EditTicketTz.tsx` (+ `index.ts`, test).

Imports pattern (`:1-9`):
```tsx
import { useMemo, useRef, type ReactNode } from 'react'
import { App, Button, Card, Flex, Grid, Select, Space, Typography, theme } from 'antd'
import { CloseOutlined, FileDoneOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { usePatchTicketMutation, type Ticket, type TicketTzItem } from '@/entities/Ticket'
import { GENERIC_ERROR, errorMessage, getErrorCode, getErrorExtra } from '@/shared/api'
```
Error toast with server-named keys (`:25-38`, `patchErrorContent` — swap `unknown_tz_items`/`codes` for `unknown_ticket_keys`/`keys`, plus `dependency_cycle`/`path`).
In-flight guard (`:127-138`):
```tsx
const inFlight = useRef(false)
const send = async (...) => {
  if (inFlight.current) return
  inFlight.current = true
  try { await mutate(...).unwrap() } catch (e) { message.error(patchErrorContent(e)) } finally { inFlight.current = false }
}
```
Picker Select (`:190-222`): `value={null}`, `popupMatchSelectWidth={false}`, `styles={{ popup: { root: { maxWidth: 'min(480px, calc(100vw - 48px))' } } }}`, `style={{ width: '100%' }}`, ellipsis `optionRender`. Data from `useSearchTicketsQuery` with 250 ms debounce (`widgets/QuickOpen/QuickOpen.tsx` `DEBOUNCE_MS`, `useDebounced`); filter `kind === 'ticket'`, drop self/linked. Card title pattern `:160-171`. Hide controls via `selectCanAssignOthers` (`entities/User/model/selectors.ts:24-25`). Mutations: new single-link `addDependency`/`removeDependency` (not whole-list PATCH).

Mount at `ui/src/pages/TicketPage/TicketPage.tsx:136` beside `<EditTicketTz ticket={data} />`.

### `ui/src/entities/Ticket/ui/DependencyTree.tsx`
**Analog:** `ui/src/widgets/DocsTree/DocsTree.tsx:1-50` (`Tree`, `TreeDataNode` extension, `toTreeData`, `DocsTree.css` ellipsis). Path keys (`UL-12/UL-9`), controlled `expandedKeys`, no `height`, wrapper `overflowX: 'auto'`.

### `ui/src/entities/Ticket/ui/ReadinessTag.tsx`
**Analog:** `ui/src/entities/Phase/ui/PhaseReadiness.tsx` (returns null for a closed item; "Waiting on …" wording). Distinct colour/icon from BLOCKED status tag (D-16).

### `ui/src/entities/Ticket/api/ticketApi.ts`
**Analog:** `patchTicket` `:149-188` invalidations:
```ts
invalidatesTags: (_r, _e, { id }) => [
  { type: 'Ticket', id }, { type: 'Ticket', id: `EVENTS-${id}` }, { type: 'TicketList', id: 'LIST' },
  { type: 'Dashboard', id: 'ME' }, { type: 'Notification', id: 'LIST' },
  'cycles', 'team', 'Roadmap', 'PhaseList', 'Phase', 'TzOverview', 'TzItems', 'Wip',
],
```
New `addDependency`/`removeDependency` invalidate both ticket ids + `EVENTS-<needing>` + `'TicketDeps'` + `'Phase'` + `'cycles'` + LIST; add `'TicketDeps'` to create/patch/delete/bulk. `getDependencyTree` query `providesTags: ['TicketDeps', {type:'Ticket', id}]`. Add `'TicketDeps'` to `shared/api/rtkApi.ts` `tagTypes` (`:169`). Export hooks via `entities/Ticket/index.ts`.

### `ui/src/entities/Phase/api/cacheTags.ts`
```ts
getPhase: { providesTags: (_r, _e, { num }) => [{ type: 'Phase', id: num }] },
```
→ `getPhaseGraph: { providesTags: (_r,_e,{num}) => [{ type: 'Phase', id: num }, 'TicketDeps'] }` (file comment: "a new roadmap query must get its own entry below").

### `ui/src/entities/Notification/lib/describeEvent.ts` + `model/types.ts`
```ts
// types.ts:11
| 'TZ_CHANGE'   // payload {added, removed}: ТЗ codes (D-10)
// describeEvent.ts:79-89
const describeTzChange = (p) => {
  const added = stringList(p.added ?? []); const removed = stringList(p.removed ?? [])
  if (!added || !removed || added.length + removed.length === 0) return KIND_LABEL.TZ_CHANGE
  const parts = [...(added.length ? [`linked ${tzCodeList(added)}`] : []), ...(removed.length ? [`unlinked ${tzCodeList(removed)}`] : [])]
  const cut = added.length > TZ_CODES_SHOWN || removed.length > TZ_CODES_SHOWN
  return parts.join(cut ? '; ' : ' and ')
}
// :164
case 'TZ_CHANGE': return describeTzChange(p)
```
→ `DEPENDENCY_CHANGE: 'dependencies'` in `KIND_LABEL`, `describeDependencyChange` ("needs UL-7, UL-8" / "no longer needs UL-9").

### `ui/src/widgets/CycleTicketTable/` (Readiness column)
**Analog:** Difficulty column `CycleTicketTable.tsx:129-137` and `CycleTableTicket` `sortTickets.ts:5-18`.
```tsx
{
  key: 'difficulty', title: 'Difficulty', width: 104,
  render: (_, t) => { const d = difficultyOf(t.labels); return d ? <Tag color={DIFFICULTY_COLOR[d]}>{d}</Tag> : <Text type="secondary">—</Text> },
},
```
Add optional `readiness?: { ready: boolean; blocked_by: string[]; blocks_count: number }` (and `depends_on?`) to `CycleTableTicket`; the width counts into `scrollX` (`:158-160`) automatically. Render `ReadinessTag` from `@/entities/Ticket`. Update `CycleTicketTable.test.tsx`, `PhasePage.test.tsx`, `CyclesPage.test.tsx` fixtures.

### `ui/src/pages/PhasePage/PhasePage.tsx`
```tsx
// :107-111
const detail = (
  <PhaseDetail phase={currentData} isLead={isLead} ticketsSlot={<CycleTicketTable tickets={currentData.tickets} />} />
)
```
→ `ticketsSlot` becomes a `Segmented` (Table | Graph) rendering `CycleTicketTable` or `PhaseDependencyGraph` (page composes; widgets never import widgets).

---

## Shared Patterns

### Adapters commit, services flush
Source: `api/src/api/v1/tickets.py:178`, `cli.py` `_import_roadmap` (`if apply: await db.commit()`), MCP `update_ticket` (`await db.commit()` after the service). Apply to every new route, MCP change and the CLI.

### Rights before writes, after load
Source: `authz.can_assign_others` / `ensure_assignment_allowed` (`authz.py:48-68`); placement `ticket_service.py:399-404` (before `ensure_current` at `:418`). Apply to `depends_on` on create/update and the single-link helpers.

### Error contract
`UnprocessableError(code, detail, extra={...})` (`roadmap_service._cycle_error :519-524`, `_resolve_tz_refs :311-316`). Codes: reuse `unknown_ticket_keys` (`keys`), new `dependency_self`, `dependency_cycle` (`path`), `too_many_dependencies`; catalogue in `api/src/core/errors.py` docstring.

### Events only via `log_event`, `notify=False`
Source: `ticket_service.py:244-253`. New kind in `core/enums.py` EVENT_KINDS with the TZ_CHANGE comment style; UI mirror in `entities/Notification/model/types.ts`.

### Batched reads, no N+1
Source: `tz_service.items_for_tickets` (one statement, none for empty) used once per response in `ticket_responses._responses`.

### MCP untrusted wrapping
Source: `serializers._ticket_full :272-281` (`"text": untrusted(item.text)`). Every dependency title wrapped; keys/status plain.

### FSD + barrels
Cross-slice imports only through `index.ts`; `entities/Ticket` exports `ReadinessTag`, `DependencyTree`, new hooks and types.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `ui/src/widgets/PhaseDependencyGraph/` | widget | request-response | No column-by-depth layout exists; use RESEARCH Pattern 5 (CSS columns, horizontal scroll inside container at md+, stacked "Level N" sections below md, `needs UL-x` chips, no SVG). Use AntD `Card`/`Flex` and `Grid.useBreakpoint` as in `EditTicketTz`. |
| `api/src/core/dependency_lines.py` (rule body) | pure parser | transform | Only the module shape has an analog; the rule is specified in RESEARCH §Backfill (D-13). |

## Metadata

**Analog search scope:** `api/alembic/versions/`, `api/src/{core,models,services,schemas,api/v1,mcp_server,tests}`, `api/src/cli.py`, `ui/src/{entities,features,widgets,pages,shared/api}`
**Files scanned:** ~30
**Pattern extraction date:** 2026-11-12
