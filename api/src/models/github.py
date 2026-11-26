"""GitHub tables (Phase 4): the webhook inbox, ticket ↔ branch/PR links, unmapped accounts.

- `GithubDelivery` (D-09): the DB-backed inbox keyed by `X-GitHub-Delivery`
  (uq_github_deliveries_delivery_id makes a redelivery a no-op). `payload_json` is the raw body as
  text, never the JSON type, so reprocessing sees the exact signed bytes; it is NULL for ignored
  events. The worker drains `pending` rows in id order (ix_github_deliveries_status_id).
- `TicketGitLink` (D-14 as amended): the latest snapshot of one branch or PR for one ticket. Link
  identity is a partial unique index per kind: a PR is (ticket, repo, number) WHERE kind = 'pr'
  (uq_git_links_pr), a branch is (ticket, repo, ref) WHERE kind = 'branch' (uq_git_links_branch).
  One UNIQUE over (…, pr_number, ref) would not dedupe branches, because `pr_number` is NULL for
  them and SQLite treats NULLs as distinct (RESEARCH Pitfall 5). Upserts name the same index
  (`on_conflict_do_update(index_elements=…, index_where=…)`). Deleting a ticket cascades.
- `GithubUnmappedAccount` (D-21): GitHub accounts seen in deliveries that map to no member, keyed
  by the numeric GitHub id. `avatar_url` is stored, never rendered (CSP).
- `GithubPullRequest` (Phase 12, D-04, D-08, D-17, migration 0024): one row per org PR, whether or
  not it names a ticket, keyed by (repo, number) (uq_github_pull_requests_repo_number). Written
  only by `github_service`; GitHub's `updated_at` (`gh_updated_at`) is the stale guard, so an
  older snapshot never overwrites a newer one. The AUTOINCREMENT id is the digest's watermark
  ("new since the last digest" is an id above it), so a pruned id never comes back.
  `first_seen_at` is the tracker's clock at the first sighting: the digest reads it only to tell
  whether the store has seen every review of the PR (first seen soon after GitHub opened it).
  Closed and merged PRs are pruned 30 days after their last GitHub update; open ones are kept
  (one untouched for 30 days is stale and never listed as waiting). No body is stored (size and
  privacy).

Every timestamp is `UTCDateTime`. Constraint and index names match migrations 0012 and 0024
exactly, so `alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class GithubDelivery(Base):
    __tablename__ = "github_deliveries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    delivery_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str | None] = mapped_column(String(64), nullable=True)
    repo_full_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'done', 'failed', 'ignored')",
            name="ck_github_deliveries_status",
        ),
        UniqueConstraint("delivery_id", name="uq_github_deliveries_delivery_id"),
        Index("ix_github_deliveries_status_id", "status", "id"),
    )


class TicketGitLink(Base):
    __tablename__ = "ticket_git_links"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    repo_full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    pr_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The PR head ref, or the branch name for a branch link.
    ref: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    draft: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    base_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    default_branch: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_revert: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # True when the link may move the ticket's status (branch name or PR title carries the key).
    drives: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="webhook", server_default="webhook"
    )
    author_login: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_github_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    head_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_state: Mapped[str] = mapped_column(
        String(24), nullable=False, default="none", server_default="none"
    )
    ci_state: Mapped[str] = mapped_column(
        String(16), nullable=False, default="none", server_default="none"
    )
    requested_reviewers_json: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    reviews_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    checks_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    ready_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    gh_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        CheckConstraint("kind IN ('pr', 'branch')", name="ck_git_links_kind"),
        CheckConstraint(
            "state IN ('open', 'closed', 'merged', 'unknown')", name="ck_git_links_state"
        ),
        CheckConstraint("source IN ('webhook', 'reconcile', 'manual')", name="ck_git_links_source"),
        CheckConstraint(
            "review_state IN ('none', 'review_required', 'approved', 'changes_requested')",
            name="ck_git_links_review_state",
        ),
        CheckConstraint(
            "ci_state IN ('none', 'pending', 'success', 'failure')", name="ck_git_links_ci_state"
        ),
        Index(
            "uq_git_links_pr",
            "ticket_id",
            "repo_full_name",
            "pr_number",
            unique=True,
            sqlite_where=text("kind = 'pr'"),
        ),
        Index(
            "uq_git_links_branch",
            "ticket_id",
            "repo_full_name",
            "ref",
            unique=True,
            sqlite_where=text("kind = 'branch'"),
        ),
        Index("ix_git_links_repo_pr", "repo_full_name", "pr_number"),
        Index("ix_git_links_repo_sha", "repo_full_name", "head_sha"),
        Index("ix_git_links_ticket", "ticket_id"),
    )


class GithubUnmappedAccount(Base):
    __tablename__ = "github_unmapped_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    github_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    login: Mapped[str] = mapped_column(String(64), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    sample_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    dismissed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (UniqueConstraint("github_user_id", name="uq_github_unmapped_user_id"),)


class GithubPullRequest(Base):
    __tablename__ = "github_pull_requests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Exactly as GitHub sends it (the other GitHub tables compare it exactly).
    repo_full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    pr_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    draft: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    author_login: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_github_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    author_is_bot: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    requested_reviewers_json: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    reviews_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    review_state: Mapped[str] = mapped_column(
        String(24), nullable=False, default="none", server_default="none"
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="webhook", server_default="webhook"
    )
    # GitHub's own times; `gh_updated_at` is the stale guard.
    gh_created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    gh_updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # Since when the PR has been open and ready: opened ready, or last marked ready (D-02).
    ready_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The tracker's clock: when the store first saw this PR.
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        CheckConstraint(
            "state IN ('open', 'closed', 'merged')", name="ck_github_pull_requests_state"
        ),
        CheckConstraint(
            "review_state IN ('none', 'review_required', 'approved', 'changes_requested')",
            name="ck_github_pull_requests_review_state",
        ),
        CheckConstraint(
            "source IN ('webhook', 'reconcile', 'manual')", name="ck_github_pull_requests_source"
        ),
        UniqueConstraint("repo_full_name", "pr_number", name="uq_github_pull_requests_repo_number"),
        Index("ix_github_pull_requests_state", "state"),
        {"sqlite_autoincrement": True},
    )
