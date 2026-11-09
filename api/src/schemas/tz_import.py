"""The ТЗ importer's shapes (Phase 5.3, TZ-01, TZ-03, D-11, D-12).

`TzFile` is the strict model of the `tz_requirements` part of `slack-analog-roadmap.json`: every
other top-level key (`phases`, `backlog`, the roadmap importer's) is ignored, each item forbids
unknown keys (format drift is an error, not silent data loss), every field is strictly typed (a
`spec_line` of `3.0` or `"3"` is refused, as is an `optional` of `1`) and every list and string
has a cap. A text's length counts code points, so 2000 Cyrillic characters (4000 bytes in UTF-8)
fit. `tz_requirements` is required and must hold at least one item, so `{}`, `null`, `[]` or
any other file without the ТЗ list is refused, never imported as an empty ТЗ.

It is not the request body: `TzImportRequest.document` is loose on purpose (as
`RoadmapImportRequest`'s, WR-API-01), and `tz_service.import_tz` validates it against `TzFile`
after `require_lead`, so a member gets 403 even for a malformed or oversize document (the REST
handler checks the role before it reads the body at all).

`TzImportReport` is the same for the preview and the apply, so the preview is exactly what
applies (RESEARCH Q9.2: `item_rows` for every file item in spec order, `link_skips` for every
link someone removed since an earlier import).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    WithJsonSchema,
)

# The real file has 191 items; the cap keeps the apply well inside the 5 s `busy_timeout`.
MAX_TZ_FILE_ITEMS = 1000
MAX_TZ_TEXT = 2000


class TzFileItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[StrictStr, Field(max_length=32)]
    section: Annotated[StrictStr, Field(max_length=32)]
    text: Annotated[StrictStr, Field(min_length=1, max_length=MAX_TZ_TEXT)]
    optional: StrictBool = False
    spec_line: Annotated[StrictInt, Field(ge=1, le=1_000_000)] | None = None


class TzFile(BaseModel):
    # Top level only: `phases`, `backlog` (the roadmap importer's) and any other key are dropped.
    model_config = ConfigDict(extra="ignore")

    # Required and never empty: a file with no ТЗ list (`{}`, a `package.json`, a renamed key) is
    # the wrong file, so it is 422 `invalid_tz_file`, never a successful empty import.
    tz_requirements: Annotated[list[TzFileItem], Field(min_length=1, max_length=MAX_TZ_FILE_ITEMS)]


class TzImportRequest(BaseModel):
    """D-11: the same body previews (`apply: false`, writes nothing) and applies.

    `document` takes any JSON value here. The REST handler reads the body itself after
    `require_lead`, refuses a body over 2 MB (plus a small envelope) before parsing it (413
    `payload_too_large`) and a body that is not JSON or nests too deep (422 `invalid_tz_file`);
    the strict `TzFile` validation (422 `invalid_tz_file`) and the 2 MB cap on the document
    itself run in the service, so a member gets 403 first, whatever the body."""

    document: Annotated[Any, WithJsonSchema({"type": "object"})]
    # Strict: the one flag that turns a preview into a write takes only a JSON boolean, so
    # `"yes"`, `1` or `"true"` is 422 `invalid_input`, never an apply.
    apply: StrictBool = False


class TzImportItemCounts(BaseModel):
    create: int
    unchanged: int
    # Informational: the stored item is kept as it is (create-only, D-11).
    differs: int


class TzImportItemRow(BaseModel):
    code: str
    action: Literal["create", "unchanged", "differs"]
    # For `differs`: where the stored item and the file disagree, from `text`, `optional` and
    # `spec_line` (never `section`: it is the code's middle, so it cannot differ). Empty otherwise.
    fields: list[str]


class TzImportLinkCounts(BaseModel):
    add: int
    # Linked already: by an earlier import, or by hand for a ref the file also has.
    already: int
    # Linked by an earlier import and removed since: never put back (D-04). Like `add` and
    # `already`, counted per (import row, code); `link_skips` names each ticket and code once.
    skipped_removed: int


class TzImportLinkSkip(BaseModel):
    ticket_key: str
    code: str


class TzImportReport(BaseModel):
    applied: bool
    items: TzImportItemCounts
    item_rows: list[TzImportItemRow]  # every file item, in spec order
    links: TzImportLinkCounts
    link_skips: list[TzImportLinkSkip]  # the skipped_removed links, ticket key then code order
    tickets_touched: int  # tickets that get at least one new link
    warnings: list[str]
