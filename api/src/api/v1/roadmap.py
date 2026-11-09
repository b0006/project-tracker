"""/api/v1/roadmap and /api/v1/phases — the product roadmap (Phase 5.2, RMAP-01, RMAP-03).

A thin adapter over `roadmap_service`, which owns every rule and the read model MCP shares.
Reads are for any active user; writes are lead-only, checked in the service before any parse
(ADR 0010), so MCP and the CLI get the same answer. Writes commit (adapters commit, services
flush); the phase detail, whose ticket rows carry cycle badges, runs `ensure_current` and commits
like every ticket read; the other reads write nothing.

The handler names drive the generated hooks (`getRoadmap`, `listPhases`, `getPhase`,
`createPhase`, `updatePhase`, `deletePhase`, `importRoadmap`), which collide with no hand-written endpoint. The service module is imported whole
so a handler name never shadows a service function. `{num}` is a plain `str` segment, so dotted
numbers (`/phases/5.2`, `/phases/999.10`) route as they are.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.errors import ForbiddenError, PayloadTooLargeError, UnprocessableError
from ...models import User
from ...schemas import (
    ImportReport,
    PhaseCreate,
    PhaseDetail,
    PhaseListResponse,
    PhasePatch,
    RoadmapImportRequest,
    RoadmapResponse,
    phase_detail,
    phase_row,
    roadmap_response,
)
from ...services import cycle_service, roadmap_service
from ...services.authz import require_lead
from .ticket_responses import tickets_to_responses

router = APIRouter()

# No pattern on the path: the service parses the number, so a malformed one is 422
# `invalid_phase_num` and an unknown one 404 `not_found`, for members and leads alike.
_PHASE_NUM = Path(description="Phase number like 5, 5.2 or 999.4")


async def _detail_response(db: AsyncSession, num: str) -> PhaseDetail:
    """The phase with its tickets. Ticket rows carry cycle badges, so this runs the lazy cycle
    lifecycle first and commits it, as every ticket read does (D-12, ADR 0014)."""
    await cycle_service.ensure_current(db)  # badges never a week stale
    view = await roadmap_service.detail(db, num)
    out = phase_detail(view, await tickets_to_responses(db, view.tickets))
    await db.commit()  # persist any lazy close
    return out


@router.get("/roadmap", response_model=RoadmapResponse)
async def get_roadmap(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoadmapResponse:
    """Counts of numbered phases by status and of backlog phases, the open phases (TODO and
    IN_PROGRESS, in number order, with dependencies, readiness and progress), the recently
    closed ones and the 999.x backlog."""
    return roadmap_response(await roadmap_service.overview(db))


@router.get("/phases", response_model=PhaseListResponse)
async def list_phases(
    view: Literal["open", "done", "backlog", "all"] = "all",
    area: str | None = Query(None, description="One ticket area, e.g. FULLSTACK"),
    q: str | None = Query(None, description="Matches the number or the title, any case"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseListResponse:
    """Phases in number order: open (numbered TODO and IN_PROGRESS), done, backlog (999.x) or
    all."""
    views = await roadmap_service.list_phases(db, view=view, area=area, q=q)
    return PhaseListResponse(phases=[phase_row(v) for v in views])


@router.get("/phases/{num}", response_model=PhaseDetail)
async def get_phase(
    num: str = _PHASE_NUM,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """One phase with its goal, success criteria, notes and tickets."""
    return await _detail_response(db, num)


@router.post("/phases", response_model=PhaseDetail, status_code=201)
async def create_phase(
    data: PhaseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """A lead adds a phase. A member is 403 `forbidden` before any domain check (a body without
    `title` or `area` is 422 `invalid_input` for anyone); a malformed number is
    422 `invalid_phase_num`, a taken one 409 `phase_num_taken`; `depends_on` naming a phase that
    does not exist is 422 `unknown_phases` (body field `nums`)."""
    phase = await roadmap_service.create_phase(db, actor=current_user, data=data.model_dump())
    await db.commit()
    return await _detail_response(db, phase.num)


@router.patch("/phases/{num}", response_model=PhaseDetail)
async def update_phase(
    data: PhasePatch,
    num: str = _PHASE_NUM,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """A lead edits a phase with the `revision` they loaded: only the fields sent change. A member
    is 403 `forbidden` before any domain check; no `revision` is 422 `revision_required`, an old one 409
    `stale_phase` (body adds the current `revision`). A patch that changes nothing keeps the
    revision. The answer is the phase under its current number."""
    phase = await roadmap_service.update_phase(
        db, actor=current_user, num=num, patch=data.model_dump(exclude_unset=True)
    )
    await db.commit()
    return await _detail_response(db, phase.num)


@router.delete("/phases/{num}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_phase(
    num: str = _PHASE_NUM,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A lead deletes a phase that no ticket references; its dependency links go with it. A member
    is 403 `forbidden` before any check; a phase with tickets is 409 `phase_has_tickets` (body
    adds `count`), an unknown number 404 `not_found`."""
    await roadmap_service.delete_phase(db, actor=current_user, num=num)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# The import body is read by hand (WR-04), so a member is refused before anything is read and a
# large body is refused before it is held in memory or parsed: `Content-Length` first, then a
# running count while streaming. The cap is the 2 MB file cap plus a little room for the
# `{"document": …, "apply": …}` envelope; the service then measures the document itself against
# the 2 MB cap (IN-04), so only the file counts there.
MAX_IMPORT_REQUEST_BYTES = roadmap_service.MAX_DOCUMENT_BYTES + 4096
# The real file nests 5 levels deep; anything far deeper is refused before any recursive walk.
MAX_IMPORT_JSON_DEPTH = 32
# IN-02 (round 2): this cap measures the request as sent (pretty-printed or not), so it says so;
# the service's own message is about the document.
_TOO_LARGE = (
    f"The request is over {MAX_IMPORT_REQUEST_BYTES:,} bytes: the 2 MB roadmap file cap "
    "(2,097,152 bytes) plus 4 KB for the request envelope. Send the file as compact JSON."
)


def _not_json(message: str) -> UnprocessableError:
    return UnprocessableError(
        "invalid_roadmap_file",
        "This file doesn't match the roadmap format.",
        extra={"errors": [{"path": "document", "message": message}]},
    )


async def _read_import_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_IMPORT_REQUEST_BYTES:
        raise PayloadTooLargeError("payload_too_large", _TOO_LARGE)
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_IMPORT_REQUEST_BYTES:
            raise PayloadTooLargeError("payload_too_large", _TOO_LARGE)
    return bytes(buf)


def _too_deep(value: Any) -> bool:
    """True when `value` nests deeper than `MAX_IMPORT_JSON_DEPTH` (an iterative walk)."""
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_IMPORT_JSON_DEPTH:
            return True
        if isinstance(item, dict):
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            stack.extend((v, depth + 1) for v in item)
    return False


def _parse_import_body(raw: bytes) -> RoadmapImportRequest:
    """The request body as `RoadmapImportRequest`: not JSON, or nested too deep, is 422
    `invalid_roadmap_file`; a body without `document`, or a non-boolean `apply`, is 422
    `invalid_input` as FastAPI would answer."""
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):  # bad JSON, bad UTF-8, or nesting the parser refuses
        raise _not_json("The request body is not JSON.") from None
    if _too_deep(body):
        raise _not_json(f"The JSON nests deeper than {MAX_IMPORT_JSON_DEPTH} levels.")
    try:
        return RoadmapImportRequest.model_validate(body)
    except ValidationError as e:
        raise RequestValidationError(
            [{**err, "loc": ("body", *err["loc"])} for err in e.errors(include_input=False)]
        ) from None


@router.post(
    "/roadmap/import",
    response_model=ImportReport,
    # The body is read by hand, so the schema and the 422 are declared here; main.py adds the
    # body component.
    responses={
        422: {
            "description": "Validation Error",
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/HTTPValidationError"}}
            },
        }
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/RoadmapImportRequest"}
                }
            },
        }
    },
)
async def import_roadmap(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImportReport:
    """A lead loads the roadmap file (RMAP-05): `apply: false` previews and writes nothing,
    `apply: true` creates the missing phases, links and tickets in one transaction and answers
    the same report with the created key range. Create-only and idempotent: an existing phase's
    fields are never changed; an existing phase can gain a dependency on a phase this import
    creates, which bumps its `revision`. A member is 403 `forbidden` before the body is read; a
    request over 2 MB plus 4 KB for the envelope is 413 `payload_too_large` before it is parsed,
    as is a document over 2 MB measured as compact JSON; a body that is not JSON, or a
    document that does not match the format, is 422 `invalid_roadmap_file` (body adds `errors`:
    [{path, message}], at most 50)."""
    require_lead(current_user)  # before any size or format work (the service checks again)
    # The sign-in read began a BEGIN IMMEDIATE transaction: end it, so the write lock is never
    # held while the client uploads the body (expire_on_commit=False keeps the user loaded).
    await db.commit()
    data = _parse_import_body(await _read_import_body(request))
    # A new transaction: re-read the lead, so a role change during the upload is what counts. A
    # user row gone meanwhile (users are only ever deactivated) fails closed, never as the stale
    # user.
    lead = await db.get(User, current_user.id, populate_existing=True)
    if lead is None:
        raise ForbiddenError()
    report = await roadmap_service.import_roadmap(
        db, actor=lead, document=data.document, apply=data.apply
    )
    await db.commit()  # a preview wrote nothing, so this only ends its read
    return report


def openapi_components() -> dict[str, Any]:
    """The schema components no route declares as a parameter: the import body (WR-04)."""
    return {
        "RoadmapImportRequest": RoadmapImportRequest.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
    }
