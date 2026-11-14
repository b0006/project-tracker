"""Domain errors with stable codes (D-07). No FastAPI import: services raise these, and each
adapter translates them once: REST via the `AppError` handler in `main.py` (body `{detail, code}`),
MCP via `ToolError`.

The `code` strings are a contract read by the UI error map, the generated client and MCP clients.
Do not rename them. Codes in use:

- 401: not_authenticated, invalid_token, session_revoked, account_deactivated, invalid_credentials,
  invalid_signature (a GitHub webhook whose X-Hub-Signature-256 does not match the raw body)
- 403: forbidden, password_change_required
- 409: username_taken, last_lead, cycle_not_active, already_taken, ticket_closed, cycle_read_only,
  stale_draft (a report saved or submitted with an old `revision`), system_user (a lead admin
  action or a CLI recovery command aimed at the built-in GitHub account, D-18), doc_path_taken
  (a team doc created on a path any page already holds), doc_read_only (a write to a repo doc
  page), stale_doc (a doc saved with an old `revision`; the REST body adds `revision`, the
  current one), phase_num_taken (a roadmap phase created with a number another phase holds),
  stale_phase (a phase edited with an old `revision`; the REST body adds `revision`, the current
  one), phase_has_tickets (a phase deleted while tickets still reference it; the REST body adds
  `count`); the meeting codes of `meeting_service` (D-35): stale_meeting (a meeting edited with
  an old `revision`; the REST body adds `revision`, the current one), meeting_cancelled (a write
  on a cancelled series other than a restore), occurrence_past (an exception for an occurrence
  that has started, or an answer for one that has ended), not_an_attendee (a lead who sees a
  meeting answers for it without being invited), notes_template_missing (Create notes while the
  Docs page `meetings/template` is missing); db_schema_off (the lead's
  `POST /github/schema/resync` while `DB_SCHEMA_REPO` is empty, Phase 11 D-16)
- 400: username_invalid, invalid_current_password, password_too_short, password_matches_username,
  password_reused, cannot_deactivate_self, cannot_reset_self, role_invalid, invalid_delivery (a
  signed GitHub webhook without valid X-GitHub-Delivery / X-GitHub-Event headers or without a
  JSON object body), invalid_assignees (a ticket's `assignees` adds an id that is unknown,
  deactivated or the system account; ids already on the ticket are not checked again)
- 413: payload_too_large (a GitHub webhook body over 5 MB, or a roadmap import document over 2 MB)
- 429: rate_limited (slowapi's per-client and global limits in `main.py`, and `RateLimitedError`
  for a cap a service counts itself, such as confirmation resends per user, or the 30-second
  floor of the lead's DB schema Resync)
- 415: unsupported_media_type (a signed GitHub webhook that is not `application/json`)
- 503: webhook_disabled (GITHUB_WEBHOOK_SECRET is not configured, so no delivery is trusted)
- 502: github_unavailable (GitHub timed out, refused the connection or answered 5xx),
  github_token_rejected (GitHub answered 401 to GITHUB_TOKEN), github_rate_limited (GitHub
  answered 429, or 403 with no rate limit left); raised by the adapters from the
  `integrations.github_client` errors, never with GitHub's response body
- 404: not_found, pr_not_found (`link_pr` with GITHUB_TOKEN: GitHub answered 404 / 410 for the
  pull request, a wrong number or a repository the token was not granted; a client mistake, so
  never the retryable 502 github_unavailable)
- 422: invalid_ticket_key, invalid_cycle_key, invalid_plan, invalid_labels (more than 20 labels
  or a new label over 50 characters, see `ticket_service.check_labels`), invalid_input (any other value that
  is not valid; also every schema-level validation failure that has no more specific code, see
  `validation_error_handler` in `main.py`); unknown_ticket_keys (a report, a daily or a ticket's
  `depends_on` names keys no ticket has; the REST body adds `keys`, the list in first-appearance
  order, sorted by id for `depends_on`), dependency_self (a ticket's `depends_on` names the
  ticket itself), dependency_cycle (a `depends_on` link that would make tickets wait on each
  other in a loop; the REST body adds `path`, the keys of the loop in dependency order, e.g.
  ["UL-12", "UL-7", "UL-12"]), too_many_dependencies (a ticket's `depends_on` with more than 30
  distinct tickets, or a list over the schema's hard cap of 200), problems_required
  (a report submitted with an empty «Сложности»), report_too_long (a report section over 4000
  characters, all three over 10000, or a field over the schema cap), invalid_doc_path (a docs
  path that is not 1-4 lowercase `[a-z0-9-]` segments joined by `/`, or a team page under a
  repo root), invalid_doc_title, doc_too_long (a doc body over 200,000 characters),
  invalid_doc_status (D-14 ADR status / superseded_by rules), invalid_spec_labels,
  invalid_doc_visibility, invalid_change_note, revision_required (an MCP `save_doc` edit
  confirmed without the page `revision` from its preview, or a phase edit without the `revision`
  the client loaded), invalid_comment (a doc comment body
  that is empty or over 100,000 characters after trimming); invalid_phase_num (a roadmap phase
  number that is not a string of 1-4 dot-separated segments without leading zeros, or the bare
  backlog root 999), invalid_phase_title (a numbered phase title that is not «Theme — a, b, c»,
  or any title over 200 characters), invalid_phase (another phase field over its limit or not
  allowed; the REST body adds `field`), unknown_phases (`depends_on` names numbers no phase has;
  the REST body adds `nums`, in number order; a ticket's `phase_id` names no phase: `ids`; an MCP
  ticket `phase` names no phase: `nums`), phase_cycle (a phase that would depend on itself,
  directly or through other phases; the REST body adds `path`, the loop's numbers in dependency
  order, e.g. ["5", "6", "5"]); invalid_spec_labels also covers phase spec labels;
  invalid_roadmap_file (a roadmap import document that does not match the file format; the REST
  body adds `errors`, a list of at most 50 `{path, message}` such as `phases[3].area`, which
  never echo document text); invalid_tz_code (a ТЗ item code that is not `TZ-<SECTION>-<nn>`
  in ASCII, see `core/tz_codes.normalise_code`; the detail never echoes the value, and a ticket's
  `tz_refs` element that is not a code string), unknown_tz_items (a ticket's `tz_refs` names
  well-formed codes no ТЗ item has; the REST body adds `codes`, sorted by `code_key`),
  invalid_tz_refs (a ticket's `tz_refs` with more than 30 distinct codes, or a list over the
  schema's hard cap of 200), invalid_tz_file (a ТЗ import document, or a request body, that does
  not match the format; the REST body adds `errors`, a list of at most 50 `{path, message}` such
  as `tz_requirements[3].id`, which never echo document text); invalid_range (a meeting list
  window that is empty, longer than 92 days, naive or not a date or instant, or an expansion over
  366 days or 500 occurrences, see `core/recurrence.expand`); the meeting create codes of
  `meeting_service` (D-35): invalid_meeting_title (`reason` `length`: not 1-120 characters
  after trimming; `characters`: not one line, a control or separator character, or a bidi
  control, zero-width space, word joiner or BOM),
  invalid_meeting_kind, invalid_timezone (also a user's zone; the REST body adds `field`),
  invalid_meeting_duration (not 5-480 minutes), invalid_recurrence (not once / weekly /
  biweekly, or an `until_date` that is malformed, before the first date or on a one-off),
  invalid_attendees (a wrong audience, a wrong number of people, or people who cannot be
  invited; the REST body adds `ids`, the refused ids, empty for a count or shape error),
  invalid_call_url (not an https:// link with a host, over 500 characters, or with whitespace or
  control characters), meeting_too_long (the agenda over 10,000 characters; the REST body adds
  `field`), unknown_doc (a `doc_path` naming no Docs page the organizer can see),
  unknown_occurrence (a date that is not one of the meeting's occurrences),
  invalid_occurrence_move (a move into the past or onto another occurrence's start),
  invalid_rsvp (an answer that is not going / maybe / cant, or a reason that is not text or over
  300 characters), and revision_required also for a meeting edit without its `revision`; a
  malformed `start_local` is invalid_input with `field: "start_local"`

`extra` (ADR 0015) carries additive fields for one error, such as `keys`. The REST handler merges
it into the body without ever overriding `detail` or `code`; MCP shows only `detail`, so anything
in `extra` is also named in `detail`.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code: int = 400
    code: str = "error"
    detail: str = "Something went wrong."

    def __init__(
        self,
        code: str | None = None,
        detail: str | None = None,
        *,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.extra: dict[str, Any] = dict(extra or {})
        if code is not None:
            self.code = code
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)

    @property
    def message(self) -> str:
        return self.detail


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    detail = "Not found."


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"
    detail = "Only a lead can do that."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    detail = "That conflicts with existing data."


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"
    detail = "The request is not valid."


class UnprocessableError(AppError):
    """D-02's "ValidationError": a value that is well-formed JSON but not a valid key, ref or
    choice (for example `invalid_ticket_key`). Named so it never shadows `pydantic.ValidationError`,
    which `mcp_server/serializers.py` and `mcp_server/tools/tickets.py` import."""

    status_code = 422
    code = "invalid_input"
    detail = "That value is not valid."


class AuthenticationError(AppError):
    status_code = 401
    code = "not_authenticated"
    detail = "Not authenticated."


class PasswordChangeRequiredError(AppError):
    status_code = 403
    code = "password_change_required"
    detail = "Set your own password before doing anything else."


class InvalidSignatureError(AppError):
    """A GitHub webhook whose signature does not verify (D-08). Nothing is stored."""

    status_code = 401
    code = "invalid_signature"
    detail = "The webhook signature does not match."


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"
    detail = "The request body is too large."


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    code = "unsupported_media_type"
    detail = "That content type is not supported."


class RateLimitedError(AppError):
    """429 `rate_limited` raised outside a slowapi decorator: the twin of slowapi's 429, for a cap
    counted from the DB (confirmation resends per user per hour, D-12) or checked by hand in a
    route after validation (the per-GitHub-login registration cap, which slowapi counts in
    memory, D-30). Same code and the same kind of message, so the UI treats both alike."""

    status_code = 429
    code = "rate_limited"
    detail = "Too many attempts. Wait a few minutes and try again."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"
    detail = "This service is not available right now."


class BadGatewayError(AppError):
    """An upstream service the tracker called (GitHub) failed. The code says how; the detail never
    carries the upstream response body or a credential."""

    status_code = 502
    code = "github_unavailable"
    detail = "GitHub is not reachable right now. Try again later."
