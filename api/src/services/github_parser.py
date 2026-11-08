"""GitHub webhook payloads to plain snapshots (D-14). Pure: no DB, no settings, no clock.

The Pydantic models read only the fields the engine uses (`extra = "ignore"`, so GitHub adding
fields never breaks a delivery) and fail loudly on a missing or mistyped one, which the worker
records as a failed attempt. The frozen dataclasses are what the services consume.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class _Model(BaseModel):
    model_config = {"extra": "ignore"}


class GhUser(_Model):
    login: str
    id: int
    type: str = "User"


class GhRepoRef(_Model):
    full_name: str
    default_branch: str | None = None
    owner: GhUser


class GhBranchRef(_Model):
    ref: str
    sha: str
    # Null when the fork behind a PR was deleted.
    repo: GhRepoRef | None = None


class GhPullRequest(_Model):
    number: int
    state: str
    draft: bool = False
    merged: bool | None = None
    merged_at: datetime | None = None
    updated_at: datetime
    created_at: datetime
    title: str
    body: str | None = None
    html_url: str
    head: GhBranchRef
    base: GhBranchRef
    user: GhUser
    requested_reviewers: list[GhUser] = Field(default_factory=list)


class PullRequestEvent(_Model):
    action: str
    pull_request: GhPullRequest
    repository: GhRepoRef
    sender: GhUser


@dataclass(frozen=True)
class ActorRef:
    login: str
    github_id: int
    is_bot: bool


def actor_ref(user: GhUser) -> ActorRef:
    return ActorRef(login=user.login, github_id=user.id, is_bot=user.type == "Bot")


@dataclass(frozen=True)
class PrSnapshot:
    repo: str
    number: int
    title: str
    body: str | None
    url: str
    state: Literal["open", "closed", "merged"]
    draft: bool
    head_ref: str
    head_sha: str
    base_ref: str
    default_branch: str | None
    is_fork: bool
    author: ActorRef
    requested_reviewers: tuple[ActorRef, ...]
    updated_at: datetime
    created_at: datetime
    merged_at: datetime | None


def parse_pull_request(payload: dict[str, Any]) -> PrSnapshot:
    """The snapshot of one `pull_request` delivery. Raises `pydantic.ValidationError` on a
    payload that lacks what the engine needs."""
    event = PullRequestEvent.model_validate(payload)
    pr = event.pull_request
    merged = bool(pr.merged) or pr.merged_at is not None
    state: Literal["open", "closed", "merged"] = (
        "merged" if merged else ("open" if pr.state == "open" else "closed")
    )
    base_repo = pr.base.repo.full_name if pr.base.repo is not None else event.repository.full_name
    head_repo = pr.head.repo.full_name if pr.head.repo is not None else None
    return PrSnapshot(
        repo=event.repository.full_name,
        number=pr.number,
        title=pr.title,
        body=pr.body,
        url=pr.html_url,
        state=state,
        draft=pr.draft,
        head_ref=pr.head.ref,
        head_sha=pr.head.sha,
        base_ref=pr.base.ref,
        default_branch=event.repository.default_branch,
        is_fork=head_repo is None or head_repo.casefold() != base_repo.casefold(),
        author=actor_ref(pr.user),
        requested_reviewers=tuple(actor_ref(u) for u in pr.requested_reviewers),
        updated_at=pr.updated_at,
        created_at=pr.created_at,
        merged_at=pr.merged_at,
    )
