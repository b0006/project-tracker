"""Admin CLI: `python -m src.cli create-user | reset-password | seed`."""

from __future__ import annotations

import asyncio

import typer
from sqlalchemy import func, select

from .core.config import settings
from .core.db import SessionLocal
from .core.security import hash_password
from .models import Ticket, User
from .services.ticket_service import create_ticket

app = typer.Typer(no_args_is_help=True, add_completion=False)


async def _create_user(username: str, name: str, password: str) -> User:
    async with SessionLocal() as db:
        existing = await db.execute(select(User).where(User.username == username))
        if existing.scalar_one_or_none():
            raise typer.BadParameter(f"User with username {username} already exists")
        user = User(
            username=username, name=name, password_hash=hash_password(password), is_active=True
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


async def _reset_password(username: str, password: str) -> User:
    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if not user:
            raise typer.BadParameter(f"No user with username {username}")
        user.password_hash = hash_password(password)
        await db.commit()
        await db.refresh(user)
        return user


@app.command("create-user")
def create_user(
    username: str = typer.Option(..., "--username", "-u"),
    name: str = typer.Option(..., "--name", "-n"),
    password: str = typer.Option(..., "--password", "-p"),
) -> None:
    """Create a new user. Every user is admin (no roles)."""
    user = asyncio.run(_create_user(username, name, password))
    typer.echo(f"Created user #{user.id}: {user.username} ({user.name})")


@app.command("reset-password")
def reset_password(
    username: str = typer.Option(..., "--username", "-u"),
    password: str = typer.Option(..., "--password", "-p"),
) -> None:
    """Reset a user's password."""
    user = asyncio.run(_reset_password(username, password))
    typer.echo(f"Password reset for #{user.id}: {user.username}")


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
            existing = await db.execute(select(User).where(User.username == username))
            user = existing.scalar_one_or_none()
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
