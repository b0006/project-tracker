"""Admin CLI: `python -m src.cli create-user | reset-password | set-role | github-reconcile | seed`.

The operator (shell access on the box) acts as `SYSTEM`, which passes the lead checks in
`user_service`. Passwords are never taken on the command line, where they would land in shell
history (T-01-20): `create-user` and `reset-password` generate a one-time temporary password and
print it once. The user must replace it at first sign-in.

`github-reconcile` runs the same resync as the lead's button and the nightly job
(`worker/runners.reconcile`, D-22) as `SYSTEM`, with the server token when `GITHUB_TOKEN` is set
(otherwise it recomputes from the stored snapshots and says so).
"""

from __future__ import annotations

import asyncio

import typer
from sqlalchemy import func, select

from .core.config import settings
from .core.db import SessionLocal
from .core.errors import AppError, NotFoundError
from .core.security import hash_password
from .integrations.github_client import GitHubClient, GitHubError
from .models import Ticket, User
from .services import user_service
from .services.authz import SYSTEM
from .services.ticket_service import create_ticket
from .worker import runners

app = typer.Typer(no_args_is_help=True, add_completion=False)


def _fail(e: AppError) -> typer.Exit:
    typer.echo(f"error: {e.detail} (code: {e.code})", err=True)
    return typer.Exit(1)


def _print_temp(temp: str) -> None:
    typer.echo(f"Temporary password (shown once): {temp}")
    typer.echo("They must change it when they first sign in.")


async def _create_user(username: str, name: str, role: str) -> tuple[User, str]:
    async with SessionLocal() as db:
        user, temp = await user_service.create_user(
            db, actor=SYSTEM, username=username, name=name, role=role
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
) -> None:
    """Create an account and print a one-time temporary password."""
    try:
        user, temp = asyncio.run(_create_user(username, name, role))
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


async def _seed() -> list[str]:
    """Create a handful of demo users + tickets. Idempotent: skips existing usernames."""
    lines: list[str] = []
    async with SessionLocal() as db:
        users_by_username: dict[str, User] = {}
        demo_users = [
            ("admin", "Admin", "Admin123!"),
            ("claude", "Claude Code", "ClaudePass123!"),
            ("qa", "QA Teammate", "QaPass123!"),
        ]
        for username, name, password in demo_users:
            user = await user_service.get_user_by_username_ci(db, username)
            if user is None:
                user = User(
                    username=username,
                    name=name,
                    password_hash=hash_password(password),
                    is_active=True,
                )
                db.add(user)
                await db.flush()
                lines.append(f"  user {username} / {password}")
            users_by_username[username] = user
        await db.commit()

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
        for t in demo_tickets:
            await create_ticket(
                db,
                actor=admin,
                title=t["title"],
                body_md=t["body_md"],
                area=t["area"],
                status=t["status"],
                priority=t["priority"],
                type=t["type"],
                assignees=t["assignees"],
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
