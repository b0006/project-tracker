"""Admin CLI: `python -m src.cli create-user | reset-password | login-link | set-role |
create-api-token | revoke-api-token | github-reconcile | docs-sync | import-roadmap | import-tz |
telegram-test | meetings-doc-note | backfill-dependencies | db-schema-preview | db-schema-refresh |
seed`.

The operator (shell access on the box) acts as `SYSTEM`, which passes the lead checks in
`user_service`. Passwords are never taken on the command line, where they would land in shell
history (T-01-20): `create-user` and `reset-password` generate a one-time temporary password and
print it once. The user must replace it at first sign-in.

`login-link` prints the lead's one-time sign-in link for a teammate once (D-11): a 24-hour,
single-use `lead_login` link that supersedes the teammate's older unused ones and works whether or
not they have an email. Only the token's sha256 is stored, and the audit log line carries ids
only. It exists on REST (the Users page) and here, never over MCP.

`create-api-token` issues a `skut_` API token for an active account that has set its own password
and prints it once (only the sha256 is stored), so an operator can script against the API without
ever handling the user's password; `revoke-api-token` revokes it by id. Both are for operational
checks (e.g. a temporary token for a production smoke test) and leave an `api_tokens` row the user
also sees in Settings → API tokens.

`github-reconcile` runs the same resync as the lead's button and the nightly job
(`worker/runners.reconcile`, D-22) as `SYSTEM`, with the server token when `GITHUB_TOKEN` is set
(otherwise it recomputes from the stored snapshots and says so).

`docs-sync` runs the worker's `docs_sync` work (D-02) as `SYSTEM`, always: it takes no
`scheduled_runs` claim, so it also re-syncs a bundle whose period is already done (after a
rollback to older docs, Pitfall 6). It also rebuilds the derived sections of the team pages,
commits and prints the counts. A broken bundle (a missing fixed file, or no ADR left while repo
ADR pages exist) changes nothing and exits 1 with the reason.

`import-roadmap --file F --as <lead> [--apply]` runs the roadmap importer (Phase 5.2, D-15) for
local and dev use: production imports go over `POST /api/v1/roadmap/import`, since the file is not
on the box. It acts as `SYSTEM` but credits every ticket to the `--as` user, who must be an active
lead (the system user is refused by `is_system`); it previews unless `--apply` is given.

`telegram-test` queues one fixed test DM for an account that linked its own Telegram (A31), so
the operator can prove a live DM end to end without messaging anyone else. It goes through the
real outbox (`telegram_outbox_service.queue_test_dm`) and the worker sends it; it is CLI only
(no REST route, no MCP tool) and prints neither a chat id nor the token. The quiet hours and the
one-a-minute interval apply, and the output says so: inside the quiet hours it names them (their
label, e.g. "22:00-09:00 Moscow time") and the time the message goes out (deploy WR-09).

`import-tz --file <F|-> --as <lead> [--apply]` runs the ТЗ importer (Phase 5.3, D-12) on the
same roadmap file: it creates the missing ТЗ items and links the imported tickets to their
`tz_refs`, create-only, crediting the links to the `--as` user (an active lead, never the system
user) and notifying nobody. `--file -` reads the file from stdin (at most 2 MB), which is how
production runs it, inside the api container with no API token (`compose exec -T api python -m
src.cli import-tz --file - --as <lead> < slack-analog-roadmap.json`, `deploy/README.md`). It
previews unless `--apply` is given.

`meetings-doc-note --as <lead>` (Phase 7, D-31, A15) puts one Russian note pointing at `/meetings`
at the top of the Docs page `meetings` («Созвоны») as a new version by the lead, and creates
`meetings/template` when it is missing, so Create notes works after the deploy. It is idempotent
(a note already there and an existing template are left alone), and a missing `meetings` page is
refused with a plain sentence and nothing written. `seed` creates both pages for local work.

`backfill-dependencies [--apply] [--as <lead>] [--report <path>] [--from-json <file>]` (Phase 9
D-11, D-13, D-14) turns the `**Зависимости.**` lines of the ticket bodies into ticket links. It
previews by default: only the plain `UL-n` items of the Нужны clause become links, and every
other shape is reported, never guessed. It never edits a body and never removes a link, and a
link a person removed once (a `DEPENDENCY_CHANGE` listed it in `removed`) is skipped as
`previously_removed`, so a re-run never brings it back. `--from-json` reads a JSON export of the tickets instead of the database: preview only, it opens
no database session and refuses `--apply` and `--as`.

`db-schema-preview --file <path>` (Phase 11, D-17) prints the generated database schema page
(`core/schema_doc`) for a local `schema.prisma`, titled "Database schema (local file)". It opens
no database session and makes no network call; a file over 512 KB (checked before decoding) or one
that is not UTF-8 text exits 1 with one line and prints no Markdown.

`db-schema-refresh` (Phase 11, D-17) runs one check of the generated page `generated/db-schema`
now, the worker's `db_schema_refresh` work without a `scheduled_runs` claim: anonymously without
`GITHUB_TOKEN`, with it when set. It prints `updated` or `unchanged`, or `failed: <code>` and exits
1; with `DB_SCHEMA_REPO` empty it is off and exits 1. `--file <path>` writes the page from a local
`schema.prisma` instead (development and UAT; refused when `ENVIRONMENT=production`), with the
same 512 KB and UTF-8 checks as `db-schema-preview`.
"""

from __future__ import annotations

import asyncio
import json
import select as io_select
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import typer
from sqlalchemy import func, select

from .core import dependency_backfill, prisma_schema, schema_doc
from .core.config import docs_source_dir, settings
from .core.db import SessionLocal
from .core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
)
from .core.security import generate_api_token, hash_password
from .core.ticket_keys import parse_ticket_ref
from .integrations.github_client import GitHubClient, GitHubError
from .models import ApiToken, Ticket, User
from .services import (
    db_schema_service,
    docs_service,
    meeting_service,
    roadmap_service,
    signin_service,
    telegram_outbox_service,
    telegram_service,
    ticket_service,
    tz_service,
    user_service,
)
from .services.authz import SYSTEM, can_assign_others, is_lead
from .services.ticket_service import create_ticket
from .worker import runners

app = typer.Typer(no_args_is_help=True, add_completion=False)


def _fail(e: AppError) -> typer.Exit:
    typer.echo(f"error: {e.detail} (code: {e.code})", err=True)
    return typer.Exit(1)


def _print_temp(temp: str) -> None:
    typer.echo(f"Temporary password (shown once): {temp}")
    typer.echo("They must change it when they first sign in.")


async def _create_user(
    username: str, name: str, role: str, timezone: str | None = None
) -> tuple[User, str]:
    async with SessionLocal() as db:
        # The zone is checked in the service (422 `invalid_timezone`) before the hash and insert.
        user, temp = await user_service.create_user(
            db, actor=SYSTEM, username=username, name=name, role=role, timezone=timezone
        )
        await db.commit()
        await db.refresh(user)
        return user, temp


async def _reset_password(username: str) -> tuple[User, str]:
    async with SessionLocal() as db:
        # exclude_system=False: the service then refuses the GitHub account with `system_user`
        # (D-18), which tells the operator why, where `not_found` would mislead.
        found = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if found is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        user, temp = await user_service.reset_password(db, actor=SYSTEM, user_id=found.id)
        await db.commit()
        await db.refresh(user)
        return user, temp


@app.command("create-user")
def create_user(
    username: str = typer.Option(..., "--username", "-u"),
    name: str = typer.Option(..., "--name", "-n"),
    role: str = typer.Option("member", "--role", "-r", help="lead or member"),
    timezone: str | None = typer.Option(
        None, "--timezone", help="IANA zone, e.g. Europe/Berlin; default: the team zone"
    ),
) -> None:
    """Create an account and print a one-time temporary password. `--timezone` sets the user's
    zone (Phase 7, D-04); the team zone itself, like no flag, keeps the team default."""
    try:
        user, temp = asyncio.run(_create_user(username, name, role, timezone))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(f"Created user #{user.id}: {user.username} ({user.role})")
    _print_temp(temp)


@app.command("reset-password")
def reset_password(
    username: str = typer.Option(..., "--username", "-u"),
) -> None:
    """Reset a password (any letter case). Prints a one-time temporary password; the user's
    sessions and API tokens are revoked."""
    try:
        user, temp = asyncio.run(_reset_password(username))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(f"Password reset for #{user.id}: {user.username}")
    _print_temp(temp)


async def _login_link(username: str) -> tuple[User, str, datetime]:
    async with SessionLocal() as db:
        # exclude_system=False: the service then refuses the GitHub account with `system_user`
        # (D-11), which tells the operator why, where `not_found` would mislead.
        found = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if found is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        url, expires_at = await signin_service.create_lead_login_link(
            db, actor=SYSTEM, user_id=found.id, now=datetime.now(UTC)
        )
        await db.commit()
        await db.refresh(found)
        return found, url, expires_at


@app.command("login-link")
def login_link(
    username: str = typer.Option(..., "--username", "-u"),
) -> None:
    """Print a one-time sign-in link for a teammate (any letter case), valid 24 hours, shown
    once. Send it to them privately; their older unused links stop working."""
    try:
        user, url, _ = asyncio.run(_login_link(username))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(
        f"One-time sign-in link for {user.username} (works once, for 24 hours; shown once): {url}"
    )


async def _telegram_test(username: str) -> tuple[User, datetime, datetime]:
    """Queue the test DM; returns the user, the time it was queued and when the worker may send
    it (the quiet hours and the one-a-minute interval apply, deploy WR-09)."""
    async with SessionLocal() as db:
        # exclude_system=False: the service then refuses the GitHub account with `system_user`,
        # which tells the operator why, where `not_found` would mislead.
        found = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if found is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        now = datetime.now(UTC)
        await telegram_outbox_service.queue_test_dm(db, user=found, now=now)
        due = await telegram_outbox_service.dm_not_before(db, user_id=found.id, now=now)
        await db.commit()
        return found, now, due


def _telegram_test_message(username: str, now: datetime, due: datetime) -> str:
    queued = f"Queued a Telegram test message for {username}."
    if due <= now + timedelta(seconds=5):
        return f"{queued} The worker sends it within a few seconds."
    tz = ZoneInfo(settings.TEAM_TZ)
    at = due.astimezone(tz).strftime("%H:%M")
    quiet = telegram_service.quiet_hours_view()
    # The quiet hours moved the send when `due` is the end of the window just before it, also
    # when the one-a-minute interval is what pushed the send into the window (R2-IN-09).
    window_end = telegram_outbox_service.quiet_end(
        due - timedelta(microseconds=1), settings.TELEGRAM_QUIET_HOURS, tz
    )
    if quiet is not None and window_end == due:
        return (
            f"{queued} Quiet hours are on ({quiet.label}): the message waits until they end "
            f"and goes out at {at}."
        )
    return f"{queued} At most one message a minute: it goes out at {at}."


@app.command("telegram-test")
def telegram_test(
    username: str = typer.Option(..., "--username", "-u"),
) -> None:
    """Queue one Telegram test message for a teammate who linked their Telegram (any letter
    case). The worker sends it; nothing else is written (no bell notice)."""
    if not telegram_service.telegram_enabled():
        typer.echo("error: Telegram is off: set TELEGRAM_BOT_TOKEN first", err=True)
        raise typer.Exit(1)
    try:
        user, now, due = asyncio.run(_telegram_test(username))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(_telegram_test_message(user.username, now, due))


async def _set_role(username: str, role: str) -> User:
    async with SessionLocal() as db:
        # exclude_system=False: the service then refuses the GitHub account with `system_user`
        # (D-18), which tells the operator why, where `not_found` would mislead.
        found = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if found is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        user = await user_service.set_role(db, actor=SYSTEM, user_id=found.id, role=role)
        await db.commit()
        await db.refresh(user)
        return user


@app.command("set-role")
def set_role(
    username: str = typer.Option(..., "--username", "-u"),
    role: str = typer.Option(..., "--role", "-r", help="lead or member"),
) -> None:
    """Make a user a lead or a member (any letter case). Recovery path (D-04): granting lead
    always works; demoting the last active lead is refused."""
    try:
        user = asyncio.run(_set_role(username, role))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(f"#{user.id} {user.username} is now {user.role}")


def _github_client():
    """The server client, or None without `GITHUB_TOKEN` (tests swap in a MockTransport)."""
    return GitHubClient.maybe(settings)


async def _github_reconcile(ticket: str | None) -> runners.ReconcileResult:
    async with _github_client() as gh:
        return await runners.reconcile(
            SessionLocal,
            actor=SYSTEM,
            ticket_ref=ticket,
            client=gh,
            budget_seconds=runners.OFFLINE_BUDGET_SECONDS,
        )


def _reconcile_lines(result: runners.ReconcileResult) -> list[str]:
    head = (
        f"checked {result.tickets_checked}, moved {result.tickets_moved}, "
        f"failed {result.tickets_failed}"
    )
    if result.incomplete:
        head += ", incomplete"
    if result.mode == "recompute_only":
        head += ", recompute only (no GITHUB_TOKEN: stored snapshots only)"
    lines = [head]
    lines += [f"  {o.key}: {o.moved[0]} -> {o.moved[1]}" for o in result.moved if o.moved]
    lines += [f"  {o.key}: held ({o.held})" for o in result.held if o.held]
    return lines


async def _create_api_token(username: str, name: str) -> tuple[ApiToken, User, str]:
    async with SessionLocal() as db:
        user = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if user is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        if user.is_system:
            raise ConflictError("system_user", "The built-in GitHub account cannot hold tokens.")
        if not user.is_active:
            raise ConflictError("account_deactivated", "This account is deactivated.")
        if user.must_change_password:
            raise ConflictError(
                "password_change_required",
                "This account must set its own password before it can hold API tokens.",
            )
        raw, hashed = generate_api_token()
        rec = ApiToken(user_id=user.id, name=name.strip()[:120] or "cli", token_hash=hashed)
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return rec, user, raw


async def _revoke_api_token(token_id: int) -> ApiToken:
    async with SessionLocal() as db:
        rec = await db.get(ApiToken, token_id)
        if rec is None:
            raise NotFoundError("not_found", f"No API token #{token_id}.")
        if rec.revoked_at is None:
            rec.revoked_at = datetime.now(UTC)
            await db.commit()
        return rec


@app.command("create-api-token")
def create_api_token(
    username: str = typer.Option(..., "--username", "-u"),
    name: str = typer.Option(..., "--name", "-n", help="shown in Settings → API tokens"),
) -> None:
    """Issue an API token for an account and print it once (only its hash is stored)."""
    try:
        rec, user, raw = asyncio.run(_create_api_token(username, name))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(f"API token #{rec.id} '{rec.name}' for {user.username} (shown once): {raw}")
    typer.echo(f"Revoke it with: python -m src.cli revoke-api-token --id {rec.id}")


@app.command("revoke-api-token")
def revoke_api_token(token_id: int = typer.Option(..., "--id")) -> None:
    """Revoke an API token by id (idempotent)."""
    try:
        rec = asyncio.run(_revoke_api_token(token_id))
    except AppError as e:
        raise _fail(e) from None
    typer.echo(f"API token #{rec.id} '{rec.name}' revoked")


@app.command("github-reconcile")
def github_reconcile(
    ticket: str | None = typer.Option(
        None, "--ticket", "-t", help="One ticket (UL-n); omit for every open ticket with links"
    ),
) -> None:
    """Bring tickets in line with GitHub (the lead's resync, as SYSTEM). With GITHUB_TOKEN it
    refetches PRs, reviews, CI and branches; without it it recomputes from stored data."""
    try:
        result = asyncio.run(_github_reconcile(ticket))
    except AppError as e:
        raise _fail(e) from None
    except GitHubError as e:
        raise _fail(e.as_app_error()) from None
    for line in _reconcile_lines(result):
        typer.echo(line)


async def _docs_sync() -> tuple[docs_service.SyncResult, str]:
    root = docs_source_dir()
    key = docs_service.bundle_key(root)
    async with SessionLocal() as db:
        result = await docs_service.sync_repo_docs(db, root=root, source_ref=key)
        await docs_service.rebuild_team_sections(db)
        await db.commit()
    return result, key


@app.command("docs-sync")
def docs_sync() -> None:
    """Sync the bundled repo docs now (as SYSTEM, no claim) and rebuild the team pages' sections."""
    try:
        result, key = asyncio.run(_docs_sync())
    except docs_service.DocsBundleError as e:
        typer.echo(f"docs-sync: {e}", err=True)
        raise typer.Exit(1) from None
    typer.echo(
        f"docs-sync: {result.created} created, {result.updated} updated, "
        f"{result.unchanged} unchanged, {result.archived} archived (bundle {key})"
    )


def _read_schema_file(file: Path, command: str) -> str:
    """A local `schema.prisma` as text: at most 512 KB (checked before decoding), UTF-8. A
    missing, unreadable, too large or non-UTF-8 file prints one stderr line and exits 1."""
    name = file.name
    try:
        with file.open("rb") as fh:
            raw = fh.read(prisma_schema.MAX_SCHEMA_BYTES + 1)
    except FileNotFoundError:
        typer.echo(f"{command}: {name} not found", err=True)
        raise typer.Exit(1) from None
    except OSError:
        typer.echo(f"{command}: {name} cannot be read", err=True)
        raise typer.Exit(1) from None
    if len(raw) > prisma_schema.MAX_SCHEMA_BYTES:
        typer.echo(f"{command}: {name} is too large (over 512 KB)", err=True)
        raise typer.Exit(1)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        typer.echo(f"{command}: {name} is not UTF-8 text", err=True)
        raise typer.Exit(1) from None


@app.command("db-schema-preview")
def db_schema_preview(
    file: Path = typer.Option(..., "--file", help="A local schema.prisma"),
) -> None:
    """Print the generated database schema page for a local `schema.prisma` (no database, no
    network). A file over 512 KB or one that is not UTF-8 text exits 1 with one line."""
    text = _read_schema_file(file, "db-schema-preview")
    source = schema_doc.SourceInfo(None, file.name, None, None)
    typer.echo(schema_doc.render(prisma_schema.parse(text), source=source), nl=False)


def _public_github_client():
    """The anonymous-or-token client for the schema read (tests swap in a MockTransport)."""
    return GitHubClient.public(settings)


async def _db_schema_refresh() -> str:
    """One check now, no claim: `updated` or `unchanged`; raises `DbSchemaRefreshError`."""
    async with _public_github_client() as gh:
        result = await runners.refresh_db_schema(SessionLocal, client=gh, now=datetime.now(UTC))
    return result.outcome


async def _db_schema_apply_file(body_md: str, title: str) -> str:
    async with SessionLocal() as db:
        outcome = await db_schema_service.apply_local_file(
            db, body_md=body_md, title=title, now=datetime.now(UTC)
        )
        await db.commit()
    return outcome


@app.command("db-schema-refresh")
def db_schema_refresh(
    file: Path | None = typer.Option(
        None, "--file", help="Write the page from a local schema.prisma (development only)"
    ),
) -> None:
    """Refresh the generated database schema page now (one GitHub check, no claim), or write it
    from a local file with --file (refused in production)."""
    if file is not None:
        # Checked before any DB access: the box's page comes only from the repository (T-11-25).
        if settings.ENVIRONMENT == "production":
            typer.echo(
                "db-schema-refresh: --file refuses to run in production (ENVIRONMENT=production)",
                err=True,
            )
            raise typer.Exit(1)
        text = _read_schema_file(file, "db-schema-refresh")
        source = schema_doc.SourceInfo(None, file.name, None, None)
        body = schema_doc.render(prisma_schema.parse(text), source=source)
        title = schema_doc.page_title(settings.DB_SCHEMA_REPO or None)
        try:
            outcome = asyncio.run(_db_schema_apply_file(body, title))
        except AppError as e:
            raise _fail(e) from None
        typer.echo(f"db-schema-refresh: {outcome} from {file.name}")
        return
    if not db_schema_service.enabled():
        typer.echo("db-schema-refresh: off (DB_SCHEMA_REPO is empty)", err=True)
        raise typer.Exit(1)
    try:
        outcome = asyncio.run(_db_schema_refresh())
    except db_schema_service.DbSchemaRefreshError as e:
        typer.echo(f"db-schema-refresh: failed: {e.code}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"db-schema-refresh: {outcome}")


_IMPORT_PROBLEMS_SHOWN = 10


def _read_roadmap_file(path: Path) -> tuple[object, int]:
    """The document and its size in bytes. A missing or unreadable file is `not_found`; a file
    over the 2 MB cap is `payload_too_large` before it is read. The CLI measures the file on disk
    as it is (IN-02, round 2), so a pretty-printed file counts its whitespace, unlike REST, where
    the document is measured as compact JSON; text that is not JSON, or JSON
    nested too deep for the parser, is `invalid_roadmap_file` (the parser's message only, never
    the file's text)."""
    try:
        if path.stat().st_size > roadmap_service.MAX_DOCUMENT_BYTES:
            raise PayloadTooLargeError(
                "payload_too_large",
                f"The file on disk is over {roadmap_service.DOCUMENT_CAP_TEXT}. The CLI counts "
                "the file as it is, whitespace included: save it as compact JSON to bring it "
                "under the cap.",
            )
        raw = path.read_bytes()
    except OSError:
        raise NotFoundError("not_found", f"Can't read the file {str(path)!r}.") from None
    return _json_of(raw, "invalid_roadmap_file"), len(raw)


def _json_of(raw: bytes, code: str) -> object:
    """The JSON document in `raw`: text that is not UTF-8 JSON, or JSON nested too deep for the
    parser, is 422 `code` with the parser's message only, never the file's text. A leading UTF-8
    BOM (Windows editors add one) is dropped, as REST's `json.loads(bytes)` does, so a file the
    Import dialog accepts is accepted here too."""
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        if isinstance(e, json.JSONDecodeError):
            reason = e.msg
        elif isinstance(e, RecursionError):
            reason = "nested too deep"
        else:
            reason = "not UTF-8"
        raise UnprocessableError(code, f"The file is not JSON ({reason}).") from None


def _import_failure(e: AppError, file_code: str) -> typer.Exit:
    """The error line, then for a malformed file its first problems (at most 10)."""
    failure = _fail(e)
    problems = (e.extra.get("errors") or []) if e.code == file_code else []
    for problem in problems[:_IMPORT_PROBLEMS_SHOWN]:
        typer.echo(f"  {problem['path']}: {problem['message']}", err=True)
    if len(problems) > _IMPORT_PROBLEMS_SHOWN:
        typer.echo(f"  … and {len(problems) - _IMPORT_PROBLEMS_SHOWN} more", err=True)
    return failure


async def _import_roadmap(
    path: Path, username: str, apply: bool
) -> tuple[roadmap_service.ImportReport, str]:
    document, size = _read_roadmap_file(path)
    async with SessionLocal() as db:
        # exclude_system=False: the GitHub account is then refused with `system_user`, which says
        # why, where `not_found` would mislead (as the recovery commands do).
        user = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if user is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        if user.is_system:
            raise ConflictError("system_user", "The built-in GitHub account can't import.")
        if not is_lead(user):
            raise ForbiddenError("forbidden", f"{user.username} is not an active lead.")
        report = await roadmap_service.import_roadmap(
            db, actor=SYSTEM, document=document, apply=apply, reporter=user, document_bytes=size
        )
        if apply:
            await db.commit()
        return report, user.username


def _import_lines(report: roadmap_service.ImportReport, username: str) -> list[str]:
    def phases(counts) -> str:
        line = f"{counts.create} to create, {counts.unchanged} unchanged, {counts.differs} differ"
        if counts.deleted_skipped:
            line += f", {counts.deleted_skipped} deleted in the tracker (skipped)"
        if counts.num_taken:
            line += f", {counts.num_taken} with a number another phase took (skipped)"
        return line

    t = report.tickets
    skipped_links = f", {len(report.links_skipped)} not added" if report.links_skipped else ""
    skipped_tickets = f", {t.phase_skipped} in a skipped phase" if t.phase_skipped else ""
    lines = [
        f"import-roadmap ({'applied' if report.applied else 'preview'}, reporter {username}):",
        f"  phases: {phases(report.phases)}",
        f"  backlog items: {phases(report.backlog)}",
        f"  dependencies: {report.links_add} to add{skipped_links}",
        f"  tickets: {t.create} to create ({t.create_todo} TODO, {t.create_backlog} BACKLOG), "
        f"{t.exists} exist, {t.deleted_skipped} deleted in the tracker (skipped)"
        f"{skipped_tickets}",
        f"  warnings: {len(report.warnings)}",
        *(f"    {w}" for w in report.warnings),
    ]
    if report.created_keys is not None:
        lines.append(f"created {report.created_keys.first}..{report.created_keys.last}")
    if not report.applied:
        lines.append("Preview only: nothing was written. Run again with --apply to import.")
    return lines


@app.command("import-roadmap")
def import_roadmap(
    file: Path = typer.Option(..., "--file", "-f", help="the roadmap JSON file"),
    as_username: str = typer.Option(
        ..., "--as", help="the active lead the tickets are reported by"
    ),
    apply: bool = typer.Option(False, "--apply", help="import and commit (default: preview)"),
) -> None:
    """Preview (default) or import the roadmap file as a lead (local and dev use; production
    imports go over POST /api/v1/roadmap/import, since the file is not on the box)."""
    try:
        report, username = asyncio.run(_import_roadmap(file, as_username, apply))
    except AppError as e:
        raise _import_failure(e, "invalid_roadmap_file") from None
    for line in _import_lines(report, username):
        typer.echo(line)


# Ctrl-C, not Ctrl-D: under `exec -T` over ssh, Ctrl-D ends an empty input, and the import then
# fails with `invalid_tz_file` (deploy/README.md "ТЗ import" says the same).
_STDIN_HINT = (
    "Reading the ТЗ file from stdin (--file -): redirect it in, e.g. "
    "`... import-tz --file - --as <lead> < slack-analog-roadmap.json`. "
    "If you forgot the redirect, press Ctrl-C and run it again with it."
)

# How long a stdin that is not a terminal may stay silent before the hint is printed.
_STDIN_HINT_AFTER_SECONDS = 2.0


def _stdin_stays_silent(seconds: float) -> bool:
    """True when nothing (not even the end of the input) can be read from stdin within `seconds`.
    False at once when it can, and when stdin has no file descriptor `select` can wait on (a test
    double; Windows, where `select` takes sockets only)."""
    try:
        ready, _, _ = io_select.select([sys.stdin], [], [], seconds)
    except (OSError, TypeError, ValueError):
        return False
    return not ready


def _read_tz_file(path: Path) -> tuple[object, int]:
    """The document and its size in bytes. `-` reads stdin, at most 2 MB plus one byte, so a
    larger stream is `payload_too_large` without being held whole; a file is checked by its size
    on disk before it is read (as `_read_roadmap_file`, whose wording it shares). Text that is not
    JSON is `invalid_tz_file` (the parser's message only, never the file's text)."""
    cap = roadmap_service.MAX_DOCUMENT_BYTES
    if str(path) == "-":
        # IN-04: a forgotten `< file` would otherwise wait silently. On a terminal (`exec`
        # without `-T`) the hint comes at once. Under `exec -T`, the documented form, stdin is a
        # pipe even when the lead types the command, so it comes once that pipe has stayed silent
        # for 2 s (R2 IN-01); a redirected file is readable at once and gets no hint.
        if sys.stdin.isatty() or _stdin_stays_silent(_STDIN_HINT_AFTER_SECONDS):
            typer.echo(_STDIN_HINT, err=True)
        raw = sys.stdin.buffer.read(cap + 1)
        if len(raw) > cap:
            raise PayloadTooLargeError(
                "payload_too_large",
                f"The input on stdin is over {roadmap_service.DOCUMENT_CAP_TEXT}. Send the file "
                "as compact JSON.",
            )
    else:
        try:
            if path.stat().st_size > cap:
                raise PayloadTooLargeError(
                    "payload_too_large",
                    f"The file on disk is over {roadmap_service.DOCUMENT_CAP_TEXT}. The CLI "
                    "counts the file as it is, whitespace included: save it as compact JSON to "
                    "bring it under the cap.",
                )
            raw = path.read_bytes()
        except OSError:
            raise NotFoundError("not_found", f"Can't read the file {str(path)!r}.") from None
    return _json_of(raw, "invalid_tz_file"), len(raw)


async def _import_tz(
    path: Path, username: str, apply: bool
) -> tuple[tz_service.TzImportReport, str]:
    document, size = _read_tz_file(path)
    async with SessionLocal() as db:
        # exclude_system=False: the GitHub account is then refused with `system_user`, which says
        # why, where `not_found` would mislead (as import-roadmap does).
        user = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if user is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        if user.is_system:
            raise ConflictError("system_user", "The built-in GitHub account can't import.")
        if not is_lead(user):
            raise ForbiddenError("forbidden", f"{user.username} is not an active lead.")
        report = await tz_service.import_tz(
            db, actor=SYSTEM, document=document, apply=apply, lead=user, document_bytes=size
        )
        if apply:
            await db.commit()
        return report, user.username


def _import_tz_lines(report: tz_service.TzImportReport, username: str) -> list[str]:
    items, links = report.items, report.links
    lines = [
        f"import-tz ({'applied' if report.applied else 'preview'}, lead {username}):",
        f"  items: {items.create} to create, {items.unchanged} unchanged, {items.differs} differ",
        f"  links: {links.add} to add, {links.already} already linked, "
        f"{links.skipped_removed} removed since (skipped)",
        f"  tickets: {report.tickets_touched} get links",
        f"  warnings: {len(report.warnings)}",
        *(f"    {w}" for w in report.warnings),
    ]
    if not report.applied:
        lines.append("Preview only: nothing was written. Run again with --apply to import.")
    return lines


@app.command("import-tz")
def import_tz(
    file: Path = typer.Option(..., "--file", "-f", help="the roadmap JSON file, or - for stdin"),
    as_username: str = typer.Option(..., "--as", help="the active lead the links are credited to"),
    apply: bool = typer.Option(False, "--apply", help="import and commit (default: preview)"),
) -> None:
    """Preview (default) or import the ТЗ items of the roadmap file as a lead, and link the
    imported tickets to them. Production runs it inside the api container with the file on stdin
    (--file -), so no API token is needed."""
    try:
        report, username = asyncio.run(_import_tz(file, as_username, apply))
    except AppError as e:
        raise _import_failure(e, "invalid_tz_file") from None
    for line in _import_tz_lines(report, username):
        typer.echo(line)


class CommandRefusedError(Exception):
    """A refusal the command prints as a plain sentence (no error code) and exits 1 on."""


async def _meetings_doc_note(username: str) -> list[str]:
    """`meetings-doc-note`: the D-31 note on the Docs page `meetings` and `meetings/template`,
    both written as the `--as` lead (an active lead, never the system user). Commits; answers
    one line per outcome."""
    async with SessionLocal() as db:
        # exclude_system=False: the GitHub account is then refused with `system_user`, which says
        # why, where `not_found` would mislead (as import-tz does).
        user = await user_service.get_user_by_username_ci(db, username, exclude_system=False)
        if user is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        if user.is_system:
            raise ConflictError("system_user", "The built-in GitHub account can't edit Docs.")
        if not is_lead(user):
            raise ForbiddenError("forbidden", f"{user.username} is not an active lead.")
        try:
            result = await meeting_service.ensure_docs_pages(db, actor=user)
        except NotFoundError:
            raise CommandRefusedError(meeting_service.SCHEDULE_MISSING) from None
        await db.commit()
        page, template = meeting_service.SCHEDULE_PATH, meeting_service.TEMPLATE_PATH
        return [
            (
                f"Added the note to the Docs page '{page}' "
                f"(version {result.schedule_version}, by {user.username})."
                if result.note_added
                else f"The note is already present on the Docs page '{page}'."
            ),
            (
                f"Created the Docs page '{template}'."
                if result.template_created
                else f"The Docs page '{template}' already exists."
            ),
        ]


@app.command("meetings-doc-note")
def meetings_doc_note(
    as_username: str = typer.Option(..., "--as", help="the active lead the new versions are by"),
) -> None:
    """Point the Docs page «Созвоны» (`meetings`) at /meetings with a short note at its top, and
    create `meetings/template` when it is missing, so Create notes works. Safe to run again: a
    note already there and an existing template are left alone. Run on the box after the
    deploy (deploy/README.md)."""
    try:
        lines = asyncio.run(_meetings_doc_note(as_username))
    except CommandRefusedError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from None
    except AppError as e:
        raise _fail(e) from None
    for line in lines:
        typer.echo(line)


def _export_ref(value: object) -> int | None:
    """A ticket id from an export row's `id`, `key` or a `depends_on` element (an int, `UL-n`,
    or an object with `id` or `key`); None when it names none."""
    if isinstance(value, dict):
        value = value.get("id", value.get("key"))
    if isinstance(value, (int, str)) and not isinstance(value, bool):
        try:
            return parse_ticket_ref(value)
        except AppError:
            return None
    return None


def _read_export(path: Path) -> list[dependency_backfill.BackfillRow]:
    """The rows of a JSON export of the tickets (`--from-json`): a list of ticket objects, or an
    object with `items`. Each needs an id (`id`, or the number in `key`); `status` and `body_md`
    are read as given, and an optional `depends_on` list counts as links already stored."""
    try:
        document = json.loads(path.read_bytes().decode("utf-8"))
    except OSError:
        raise CommandRefusedError(f"Can't read the file {path.name!r}.") from None
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise CommandRefusedError(f"The file {path.name!r} is not a JSON document.") from None
    items = document.get("items") if isinstance(document, dict) else document
    if not isinstance(items, list):
        raise CommandRefusedError(
            f"The file {path.name!r} is not a list of tickets (nor an object with 'items')."
        )
    rows: list[dependency_backfill.BackfillRow] = []
    for n, item in enumerate(items, start=1):
        ticket_id = (
            _export_ref(item.get("id") or item.get("key")) if isinstance(item, dict) else None
        )
        if ticket_id is None:
            raise CommandRefusedError(f"Ticket {n} of {path.name!r} has no ticket id or key.")
        body = item.get("body_md")
        deps = item.get("depends_on") or []
        rows.append(
            dependency_backfill.BackfillRow(
                id=ticket_id,
                status=str(item.get("status") or ""),
                body_md=body if isinstance(body, str) else None,
                depends_on=tuple(
                    i
                    for i in (_export_ref(d) for d in (deps if isinstance(deps, list) else []))
                    if i is not None
                ),
            )
        )
    return rows


def _backfill_from_json(path: Path) -> tuple[dependency_backfill.BackfillPlan, str]:
    """The plan over a JSON export. Opens no database session (D-14)."""
    rows = _read_export(path)
    return dependency_backfill.plan_backfill(rows, {}), path.name


async def _backfill_dependencies(
    as_username: str | None, apply: bool
) -> tuple[dependency_backfill.BackfillPlan, str]:
    """The plan over the database, applied with `apply` (D-11): per ticket, inside its own
    savepoint, `update_ticket` with the stored links plus the new ones and `notify=False`, so a
    link is never removed, nobody is notified and the one `DEPENDENCY_CHANGE` per ticket credits
    the `--as` lead (SYSTEM when it is left out). A ticket the service still refuses (a backstop:
    the plan already skipped loops) is reported under the error code and the rest go on; one
    commit at the end. Answers the plan and the name the links are credited to."""
    async with SessionLocal() as db:
        actor = SYSTEM
        name = "SYSTEM"
        if as_username is not None:
            # exclude_system=False: the GitHub account is then refused with `system_user`, which
            # says why, where `not_found` would mislead (as import-tz does).
            user = await user_service.get_user_by_username_ci(db, as_username, exclude_system=False)
            if user is None:
                raise NotFoundError("not_found", f"No user named {as_username.strip()!r}.")
            if user.is_system:
                raise ConflictError("system_user", "The built-in GitHub account can't link.")
            if not is_lead(user):
                raise ForbiddenError("forbidden", f"{user.username} is not an active lead.")
            actor, name = user, user.username
        rows = [
            dependency_backfill.BackfillRow(id=i, status=status, body_md=body)
            for i, status, body in (
                await db.execute(select(Ticket.id, Ticket.status, Ticket.body_md))
            ).all()
        ]
        stored = await ticket_service.dependency_edges(db)
        # WR-03: a link a person removed once is never brought back by a re-run.
        removed = await ticket_service.dependency_removals(db)
        plan = dependency_backfill.plan_backfill(rows, stored, removed)
        if apply and plan.links:
            tickets = {
                t.id: t
                for t in (
                    await db.execute(select(Ticket).where(Ticket.id.in_(list(plan.links))))
                ).scalars()
            }
            for ticket_id, adds in sorted(plan.links.items()):
                try:
                    async with db.begin_nested():
                        await ticket_service.update_ticket(
                            db,
                            actor=actor,
                            ticket=tickets[ticket_id],
                            patch={"depends_on": [*stored.get(ticket_id, []), *adds]},
                            notify=False,  # 160 tickets must not ring 160 bells (T-09-17)
                        )
                except AppError as e:
                    plan = dependency_backfill.mark_failed(plan, ticket_id, e.code)
        if apply:
            await db.commit()
        return plan, name


def _write_backfill_report(
    target: str, plan: dependency_backfill.BackfillPlan, *, source: str, applied: bool, actor: str
) -> None:
    """`--report`: `-` prints the Markdown report, a `.json` path gets JSON, any other path
    Markdown."""
    kwargs = {"source": source, "applied": applied, "actor": actor}
    if target == "-":
        typer.echo("")
        typer.echo(dependency_backfill.render_markdown(plan, **kwargs))
        return
    path = Path(target)
    if path.suffix.lower() == ".json":
        content = json.dumps(
            dependency_backfill.to_json(plan, **kwargs), ensure_ascii=False, indent=2
        )
    else:
        content = dependency_backfill.render_markdown(plan, **kwargs)
    try:
        path.write_text(content + "\n" if not content.endswith("\n") else content, encoding="utf-8")
    except OSError:
        raise CommandRefusedError(f"Can't write the report to {path.name!r}.") from None
    typer.echo(f"Report written to {path.name}.")


@app.command("backfill-dependencies")
def backfill_dependencies(
    apply: bool = typer.Option(False, "--apply", help="write the links (default: preview)"),
    as_username: str | None = typer.Option(
        None, "--as", help="the active lead the links are credited to (default: SYSTEM)"
    ),
    report: str | None = typer.Option(
        None, "--report", help="write the full report: a .md or .json path, or - for stdout"
    ),
    from_json: Path | None = typer.Option(
        None, "--from-json", help="preview a JSON export of the tickets instead of the database"
    ),
) -> None:
    """Preview (default) or write the ticket links the bodies' **Зависимости.** lines name
    (Phase 9 D-11). Only the plain UL-n items of the Нужны clause become links; everything else
    is reported, never guessed. It never edits a body and never removes a link, notifies nobody,
    and a second run adds nothing; a link someone removed is never added again
    (previously_removed). Without --as the links are credited to SYSTEM. --from-json
    reads a JSON export instead of the database: it is preview only and opens no database."""
    try:
        if from_json is not None:
            if apply or as_username is not None:
                raise CommandRefusedError(
                    "--from-json is preview only: it reads a file, not the database."
                )
            plan, source = _backfill_from_json(from_json)
            actor, applied = "nobody (a file preview)", False
        else:
            plan, actor = asyncio.run(_backfill_dependencies(as_username, apply))
            source, applied = "the database", apply
        for line in dependency_backfill.summary_lines(
            plan, source=source, applied=applied, actor=actor
        ):
            typer.echo(line)
        if report is not None:
            _write_backfill_report(report, plan, source=source, applied=applied, actor=actor)
    except CommandRefusedError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from None
    except AppError as e:
        raise _fail(e) from None


async def _seed() -> list[str]:
    """Create a handful of demo users + tickets. Idempotent: skips existing usernames.

    The demo `admin` is created as a member with `can_assign` (a sub-lead), so its demo tickets
    may assign `claude` and `qa` (Phase 8, D-01: only a lead or a sub-lead assigns other people)
    without a known-password account holding lead rights (T-08-A7). An `admin` that already
    exists is left as it is.
    """
    lines: list[str] = []
    async with SessionLocal() as db:
        users_by_username: dict[str, User] = {}
        demo_users = [
            ("admin", "Admin", "Admin123!", "member", True),
            ("claude", "Claude Code", "ClaudePass123!", "member", False),
            ("qa", "QA Teammate", "QaPass123!", "member", False),
        ]
        for username, name, password, role, can_assign in demo_users:
            user = await user_service.get_user_by_username_ci(db, username)
            if user is None:
                user = User(
                    username=username,
                    name=name,
                    password_hash=hash_password(password),
                    is_active=True,
                    role=role,
                    can_assign=can_assign,
                )
                db.add(user)
                await db.flush()
                lines.append(f"  user {username} / {password}")
            users_by_username[username] = user
        await db.commit()

        # The Docs pages Create notes needs (D-31), before the ticket seed may return early.
        docs = await meeting_service.ensure_docs_pages(db, actor=SYSTEM, create_schedule_page=True)
        await db.commit()
        if docs.schedule_created:
            lines.append(f"  docs page {meeting_service.SCHEDULE_PATH}")
        if docs.template_created:
            lines.append(f"  docs page {meeting_service.TEMPLATE_PATH}")

        existing_ticket_count = (
            await db.execute(select(func.count()).select_from(Ticket))
        ).scalar_one()
        if existing_ticket_count > 0:
            lines.append(f"  {existing_ticket_count} existing tickets — skipping ticket seed")
            return lines

        admin = users_by_username["admin"]
        claude = users_by_username["claude"]
        qa = users_by_username["qa"]

        demo_tickets = [
            {
                "title": "Set up CI for SkuTickr",
                "area": "INFRA",
                "type": "TASK",
                "status": "TODO",
                "priority": "MEDIUM",
                "assignees": [claude.id],
                "labels": ["ci", "devops"],
                "body_md": "### Goal\nWire a GitHub Actions workflow for pytest + vitest.",
            },
            {
                "title": "Kanban column shows wrong count after bulk ops",
                "area": "FRONTEND",
                "type": "BUG",
                "status": "IN_PROGRESS",
                "priority": "HIGH",
                "assignees": [admin.id, qa.id],
                "labels": ["kanban", "bug"],
                "body_md": "### Steps\n1. Select 3 in backlog, mark DONE.\n\n### Expected\nColumn count updates.\n\n### Actual\nCount stays stale until refresh.",
            },
            {
                "title": "Screenshot paste fails on Safari iOS",
                "area": "FRONTEND",
                "type": "BUG",
                "status": "BACKLOG",
                "priority": "MEDIUM",
                "assignees": [qa.id],
                "labels": ["safari", "attachments"],
                "body_md": "Clipboard API differs on iOS. Need fallback UI.",
            },
            {
                "title": "Standup daily view",
                "area": "FRONTEND",
                "type": "FEATURE",
                "status": "IDEA",
                "priority": "LOW",
                "assignees": [],
                "labels": ["pm"],
                "body_md": "### User story\nAs a PM, I want a page that shows each person's last 24h + open tickets + blocked, so standup is async.",
            },
            {
                "title": "Import Skuware-WMS TODO.md",
                "area": "BACKEND",
                "type": "TASK",
                "status": "BACKLOG",
                "priority": "LOW",
                "assignees": [claude.id],
                "labels": ["import"],
                "body_md": "One-shot parse of `Skuware-WMS/ui/TODO.md` into tickets.",
            },
        ]
        # IN-02: an `admin` left from a dev DB older than Phase 8 may be a plain member. The seed
        # leaves the account and the rule as they are and keeps only the assignees it may set.
        may_assign_others = can_assign_others(admin)
        if not may_assign_others:
            lines.append(
                "  admin may not assign other people (a plain member on this DB); "
                "demo tickets are assigned to admin or nobody"
            )
        for t in demo_tickets:
            assignees = (
                t["assignees"]
                if may_assign_others
                else [uid for uid in t["assignees"] if uid == admin.id]
            )
            await create_ticket(
                db,
                actor=admin,
                title=t["title"],
                body_md=t["body_md"],
                area=t["area"],
                status=t["status"],
                priority=t["priority"],
                type=t["type"],
                assignees=assignees,
                labels=t["labels"],
                due_date=None,
            )
        await db.commit()
        lines.append(f"  seeded {len(demo_tickets)} demo tickets")
    return lines


@app.command("seed")
def seed() -> None:
    """Idempotent dev-only seed: demo users + ~5 tickets spanning areas."""
    # Checked before any DB access: the demo users have passwords printed in this file (D-26).
    if settings.ENVIRONMENT == "production":
        typer.echo(
            "seed refuses to run in production (ENVIRONMENT=production): "
            "it creates demo users with known passwords."
        )
        raise typer.Exit(1)
    out = asyncio.run(_seed())
    typer.echo("Seed complete:")
    for line in out:
        typer.echo(line)


if __name__ == "__main__":
    app()
