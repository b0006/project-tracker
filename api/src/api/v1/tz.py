"""/api/v1/tz — ТЗ coverage (Phase 5.3, TZ-01, TZ-02, TZ-03, TZ-04).

A thin adapter over `tz_service`, which owns every rule and the read model MCP shares. Reads are
for any active user; the status write is lead-only, checked in the service before the code is
parsed or looked up (ADR 0010), so MCP and the CLI get the same answer. Only the write commits
(adapters commit, services flush). The reads run no `ensure_current`: item rows carry ticket
`{id, key, title, status}` only, no cycle badges, so they write nothing (RESEARCH Q6).

`POST /tz/import` is the lead's ТЗ import (D-11, D-12). It reads its body by hand through the
reader it shares with `/roadmap/import` (`import_body.py`), in the same order: `require_lead`,
end the sign-in read, the capped body, the envelope, re-read the lead, the service, commit.

The handler names drive the generated hooks (`getTzOverview`, `listTzItems`, `getTzItem`,
`updateTzItem`, `importTz`), which collide with no hand-written endpoint. The service module is imported whole
so a handler name never shadows a service function. The list's query parameter is named
`status`, so FastAPI's `status` module is not imported here.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.errors import ForbiddenError
from ...models import User
from ...schemas import (
    TzImportReport,
    TzImportRequest,
    TzItemList,
    TzItemPatch,
    TzItemRow,
    TzOverview,
    tz_item_row,
    tz_overview_response,
)
from ...services import tz_service
from ...services.authz import require_lead
from . import import_body

router = APIRouter()

Scope = Literal["required", "all"]
TzStatus = Literal["NOT_STARTED", "IN_PROGRESS", "DONE", "DROPPED"]


@router.get("/tz", response_model=TzOverview)
async def get_tz_overview(
    scope: Scope = "required",
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzOverview:
    """Coverage overall and per section, the uncovered items and how many items' status differs
    from the suggestion. `scope=required` (the default) leaves optional items out."""
    return tz_overview_response(await tz_service.overview(db, scope=scope))


@router.get("/tz/items", response_model=TzItemList)
async def list_tz_items(
    scope: Scope = "required",
    section: str | None = Query(None, description="A section code like CHAT, any case"),
    status: TzStatus | None = None,
    uncovered: bool = False,
    differs: bool = False,
    q: str | None = Query(
        None, max_length=200, description="Matches the code or the text, any case"
    ),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemList:
    """Every matching item in spec order, unpaged, with its status, the suggestion and its linked
    tickets. A malformed section is 422 `invalid_input`; an unknown one matches nothing."""
    views = await tz_service.list_items(
        db,
        scope=scope,
        section=section,
        status=status,
        uncovered=uncovered,
        differs=differs,
        q=q,
    )
    return TzItemList(items=[tz_item_row(v) for v in views])


@router.get("/tz/items/{code}", response_model=TzItemRow)
async def get_tz_item(
    code: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemRow:
    """One item. A malformed code is 422 `invalid_tz_code`, an unknown one 404 `not_found`."""
    return tz_item_row(await tz_service.get_item(db, code))


async def _lead_before_the_body(current_user: User = Depends(get_current_user)) -> None:
    """IN-01: FastAPI runs a route's dependencies before it validates the body, so a member's
    `{}` or `[]` is 403 `forbidden`, never 422 for the body's shape (ADR 0010). It parses the JSON
    earlier, though: bytes that are not JSON at all are 422 `invalid_input` for anyone, before
    authentication, as on every FastAPI route (R2 IN-02). The service runs `require_lead` again
    first, so MCP and the CLI need no such step."""
    require_lead(current_user)


@router.patch(
    "/tz/items/{code}", response_model=TzItemRow, dependencies=[Depends(_lead_before_the_body)]
)
async def update_tz_item(
    code: str,
    data: TzItemPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemRow:
    """A lead sets one item's status. A member is 403 `forbidden` for any JSON body, before the
    body is validated and before the code is parsed or looked up (a body that is not JSON at all
    is 422 `invalid_input` before authentication, as on every route); then a malformed code is
    422 `invalid_tz_code`, an unknown one 404 `not_found`, a status outside NOT_STARTED,
    IN_PROGRESS, DONE and DROPPED 422 `invalid_input`. Sending the status the item already has
    changes nothing."""
    view = await tz_service.set_status(db, actor=current_user, code=code, status=data.status)
    await db.commit()
    return tz_item_row(view)


# The ТЗ is part of the roadmap file, so the import takes the same file under the same caps
# (`import_body.MAX_IMPORT_REQUEST_BYTES`: the 2 MB document plus the envelope).
_TOO_LARGE = import_body.request_too_large_detail("file cap")


@router.post(
    "/tz/import",
    response_model=TzImportReport,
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
                "application/json": {"schema": {"$ref": "#/components/schemas/TzImportRequest"}}
            },
        }
    },
)
async def import_tz(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzImportReport:
    """A lead loads the ТЗ from the roadmap file (TZ-01, TZ-03): `apply: false` previews and
    writes nothing, `apply: true` creates the missing items and links the imported tickets to
    their `tz_refs` in one transaction and answers the same report. Create-only and idempotent:
    an existing item is never changed and a link someone removed is never put back; nobody is
    notified. A member is 403 `forbidden` before the body is read; a request over 2 MB plus 4 KB
    for the envelope is 413 `payload_too_large` before it is parsed, as is a document over 2 MB
    measured as compact JSON; a body that is not JSON, or a document that does not match the
    format, is 422 `invalid_tz_file` (body adds `errors`: [{path, message}], at most 50)."""
    require_lead(current_user)  # before any size or format work (the service checks again)
    # End the sign-in read's BEGIN IMMEDIATE, so the write lock is never held during the upload.
    await db.commit()
    raw = await import_body.read_capped_body(
        request, max_bytes=import_body.MAX_IMPORT_REQUEST_BYTES, too_large_detail=_TOO_LARGE
    )
    data = import_body.parse_import_envelope(
        raw, TzImportRequest, code="invalid_tz_file", detail=tz_service.INVALID_FILE_DETAIL
    )
    # A new transaction: re-read the lead, so a role change during the upload is what counts; a
    # user row gone meanwhile fails closed.
    lead = await db.get(User, current_user.id, populate_existing=True)
    if lead is None:
        raise ForbiddenError()
    report = await tz_service.import_tz(db, actor=lead, document=data.document, apply=data.apply)
    await db.commit()  # a preview wrote nothing, so this only ends its read
    return report


def openapi_components() -> dict[str, Any]:
    """The schema components no route declares as a parameter: the import body."""
    return {
        "TzImportRequest": TzImportRequest.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
    }
