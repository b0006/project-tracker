"""GitHub webhook payloads to plain snapshots and facts (D-10, D-14). Pure: no DB, no settings,
no clock.

The Pydantic models read only the fields the engine uses (`extra = "ignore"`, so GitHub adding
fields never breaks a delivery) and fail loudly on a missing or mistyped one, which the worker
records as a failed attempt. The frozen dataclasses are what the services consume.

`parse_delivery(event, action, payload)` is the one dispatcher:

- `pull_request` → `PrSnapshot` (the PR dimension);
- `push`, `create`, `delete` (branches) → `BranchSnapshot` (`create`/`delete` are idempotent
  duplicates of the push, D-10 as amended). Branch-name keys drive unless the sender is a Bot or
  the branch is a `revert-` branch; closing-keyword commit keys drive, other commit keys link;
  commit keys on the repository's default branch and GitHub's own merge commits are ignored
  (squash commits repeat the PR title, RESEARCH Edge 9). The clock is `repository.pushed_at`,
  which GitHub sends on all three (epoch seconds on `push`, ISO on `create`/`delete`);
- `check_suite` (completed) and `status` → `CiFact` (RESEARCH Pattern 5 conclusion map);
- `pull_request_review` (submitted, dismissed) → `ReviewFact`, carrying the embedded PR snapshot.

The `*_from_rest` converters turn the REST answers reconcile fetches (`integrations.github_client`)
into the same snapshots and facts, so recovery feeds the same `github_service.apply_*` path.

Anything else parses to `ParsedDelivery(kind="ignored")`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..core import github_keys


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
    html_url: str | None = None
    # Epoch seconds on `push`, ISO 8601 elsewhere; pydantic reads both as an aware datetime.
    pushed_at: datetime | None = None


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
    # The delivery's sender, when it is not the author (a Bot editing a person's PR may refresh
    # the snapshot but never adds a driving link, D-13).
    sender: ActorRef | None = None


def parse_pull_request(payload: dict[str, Any]) -> PrSnapshot:
    """The snapshot of one `pull_request` delivery. Raises `pydantic.ValidationError` on a
    payload that lacks what the engine needs."""
    event = PullRequestEvent.model_validate(payload)
    return _pr_snapshot(event.pull_request, event.repository, event.sender)


def _pr_snapshot(pr: GhPullRequest, repository: GhRepoRef, sender: GhUser | None) -> PrSnapshot:
    merged = bool(pr.merged) or pr.merged_at is not None
    state: Literal["open", "closed", "merged"] = (
        "merged" if merged else ("open" if pr.state == "open" else "closed")
    )
    base_repo = pr.base.repo.full_name if pr.base.repo is not None else repository.full_name
    head_repo = pr.head.repo.full_name if pr.head.repo is not None else None
    return PrSnapshot(
        repo=repository.full_name,
        number=pr.number,
        title=pr.title,
        body=pr.body,
        url=pr.html_url,
        state=state,
        draft=pr.draft,
        head_ref=pr.head.ref,
        head_sha=pr.head.sha,
        base_ref=pr.base.ref,
        default_branch=repository.default_branch,
        is_fork=head_repo is None or head_repo.casefold() != base_repo.casefold(),
        author=actor_ref(pr.user),
        requested_reviewers=tuple(actor_ref(u) for u in pr.requested_reviewers),
        updated_at=pr.updated_at,
        created_at=pr.created_at,
        merged_at=pr.merged_at,
        sender=actor_ref(sender) if sender is not None else None,
    )


# ── REST reads (reconcile, GH-06) ──────────────────────────────────────────────────────────


class _GhRestBaseRef(GhBranchRef):
    repo: GhRepoRef  # always present on the base side; it stands in for `repository`


class _GhRestPull(GhPullRequest):
    base: _GhRestBaseRef


def pr_snapshot_from_rest(pull: dict[str, Any]) -> PrSnapshot:
    """`GET /repos/{o}/{r}/pulls/{n}` as the snapshot the `pull_request` delivery for the same PR
    produces (the REST object is the webhook shape). The repository and its `default_branch` come
    from `base.repo`; `sender` is None (a read has no actor). Raises `pydantic.ValidationError`
    (a `ValueError`) on an object that lacks what the engine needs."""
    pr = _GhRestPull.model_validate(pull)
    return _pr_snapshot(pr, pr.base.repo, None)


# ── Pushes and branch create / delete ──────────────────────────────────────────────────────


class GhCommit(_Model):
    id: str
    message: str | None = None


class PushEvent(_Model):
    ref: str
    after: str
    created: bool = False
    deleted: bool = False
    forced: bool = False
    commits: list[GhCommit] = Field(default_factory=list)
    repository: GhRepoRef
    sender: GhUser


class RefEvent(_Model):
    """`create` / `delete`: `ref` is the bare branch (or tag) name."""

    ref: str
    ref_type: str
    repository: GhRepoRef
    sender: GhUser


_NULL_SHA = "0" * 40
# GitHub's own merge commits name the merged branch ("Merge pull request #4 from org/feat/UL-11…").
_MERGE_PREFIXES = ("Merge pull request #", "Merge branch ")


@dataclass(frozen=True)
class BranchSnapshot:
    repo: str
    ref: str  # the bare branch name (`feat/UL-1-x`)
    ref_type: Literal["branch", "tag"]
    exists: bool
    head_sha: str | None
    sender: ActorRef
    updated_at: datetime | None
    drive_keys: frozenset[int]
    link_keys: frozenset[int]
    is_revert: bool
    default_branch: str | None
    url: str | None


def _branch_snapshot(
    repository: GhRepoRef,
    sender: GhUser,
    *,
    ref: str,
    ref_type: Literal["branch", "tag"],
    exists: bool,
    head_sha: str | None,
    messages: list[str | None],
) -> BranchSnapshot:
    actor = actor_ref(sender)
    url = f"{repository.html_url}/tree/{ref}" if repository.html_url else None
    if ref_type == "tag":  # a tag never links a ticket
        return BranchSnapshot(
            repo=repository.full_name,
            ref=ref,
            ref_type=ref_type,
            exists=exists,
            head_sha=head_sha,
            sender=actor,
            updated_at=repository.pushed_at,
            drive_keys=frozenset(),
            link_keys=frozenset(),
            is_revert=False,
            default_branch=repository.default_branch,
            url=url,
        )
    on_default = ref == repository.default_branch
    revert = ref.startswith("revert-")
    name_drive = github_keys.branch_drives(ref, sender_is_bot=actor.is_bot)
    name_link = github_keys.keys_in(ref) - name_drive
    commit_drive: set[int] = set()
    commit_link: set[int] = set()
    if not on_default:
        kept = [m for m in messages if not (m or "").startswith(_MERGE_PREFIXES)]
        commit_drive, commit_link = github_keys.commit_keys(kept)
        if actor.is_bot or revert:  # a bot's or a revert branch's commits only link
            commit_link |= commit_drive
            commit_drive = set()
    drive = name_drive | commit_drive
    link = (name_link | commit_link) - drive
    return BranchSnapshot(
        repo=repository.full_name,
        ref=ref,
        ref_type=ref_type,
        exists=exists,
        head_sha=head_sha,
        sender=actor,
        updated_at=repository.pushed_at,
        drive_keys=frozenset(drive),
        link_keys=frozenset(link),
        is_revert=revert,
        default_branch=repository.default_branch,
        url=url,
    )


def parse_push(payload: dict[str, Any]) -> BranchSnapshot:
    event = PushEvent.model_validate(payload)
    if event.ref.startswith("refs/tags/"):
        ref, ref_type = event.ref.removeprefix("refs/tags/"), "tag"
    else:
        ref, ref_type = event.ref.removeprefix("refs/heads/"), "branch"
    exists = not event.deleted
    return _branch_snapshot(
        event.repository,
        event.sender,
        ref=ref,
        ref_type=ref_type,  # type: ignore[arg-type]
        exists=exists,
        head_sha=event.after if exists and event.after != _NULL_SHA else None,
        messages=[c.message for c in event.commits],
    )


# GitHub's push payload lists at most this many commits; a push of more is truncated.
PUSH_COMMITS_MAX = 2048


def push_touches(payload: dict[str, Any], *, path: str) -> Literal["yes", "no", "unknown"]:
    """Whether a push changed the file at `path` (Phase 11, D-02): `yes` when a commit lists it in
    `added`, `modified` or `removed`; `no` when every commit lists its files and none is `path`,
    or the push deleted the branch; `unknown` when the payload cannot tell: a forced push, no or
    an empty commits list, a commit without its file lists, or 2048 commits (the push payload
    includes at most 2048 commits, so the list may be cut). Pure."""
    if payload.get("deleted"):
        return "no"
    commits = payload.get("commits")
    if not isinstance(commits, list):
        return "unknown"
    if payload.get("forced") or not commits or len(commits) >= PUSH_COMMITS_MAX:
        return "unknown"
    for commit in commits:
        for key in ("added", "modified", "removed"):
            files = commit.get(key) if isinstance(commit, dict) else None
            if not isinstance(files, list):
                return "unknown"
            if path in files:
                return "yes"
    return "no"


def parse_ref_event(event_name: str, payload: dict[str, Any]) -> BranchSnapshot | None:
    """A `create` / `delete` of a branch, or None for a tag."""
    event = RefEvent.model_validate(payload)
    if event.ref_type != "branch":
        return None
    return _branch_snapshot(
        event.repository,
        event.sender,
        ref=event.ref,
        ref_type="branch",
        exists=event_name == "create",
        head_sha=None,
        messages=[],
    )


# ── CI: check suites and commit statuses ───────────────────────────────────────────────────

CiConclusion = Literal["success", "failure", "pending", "none"]

# RESEARCH Pattern 5; anything unknown is `none`.
_SUITE_CONCLUSIONS: dict[str, CiConclusion] = {
    "failure": "failure",
    "timed_out": "failure",
    "action_required": "failure",
    "startup_failure": "failure",
    "success": "success",
    "neutral": "success",
    "skipped": "success",
    "cancelled": "none",
    "stale": "none",
}
_STATUS_STATES: dict[str, CiConclusion] = {
    "success": "success",
    "failure": "failure",
    "error": "failure",
    "pending": "pending",
}


class GhApp(_Model):
    slug: str


class GhPrNumber(_Model):
    number: int


class GhCheckSuite(_Model):
    id: int
    status: str | None = None
    conclusion: str | None = None
    head_sha: str
    head_branch: str | None = None
    pull_requests: list[GhPrNumber] = Field(default_factory=list)
    app: GhApp
    updated_at: datetime


class CheckSuiteEvent(_Model):
    action: str
    check_suite: GhCheckSuite
    repository: GhRepoRef
    sender: GhUser


class StatusEvent(_Model):
    sha: str
    state: str
    context: str
    updated_at: datetime
    repository: GhRepoRef
    sender: GhUser


@dataclass(frozen=True)
class CiFact:
    repo: str
    head_sha: str
    pr_numbers: tuple[int, ...]
    source: Literal["suite", "status"]
    name: str  # the app slug, or the status context
    conclusion: CiConclusion
    updated_at: datetime
    suite_id: int | None = None


def suite_conclusion(value: str | None) -> CiConclusion:
    return _SUITE_CONCLUSIONS.get((value or "").lower(), "none")


def parse_check_suite(payload: dict[str, Any]) -> CiFact:
    event = CheckSuiteEvent.model_validate(payload)
    suite = event.check_suite
    return CiFact(
        repo=event.repository.full_name,
        head_sha=suite.head_sha,
        pr_numbers=tuple(sorted({p.number for p in suite.pull_requests})),
        source="suite",
        name=suite.app.slug,
        conclusion=suite_conclusion(suite.conclusion),
        updated_at=suite.updated_at,
        suite_id=suite.id,
    )


def parse_status(payload: dict[str, Any]) -> CiFact:
    event = StatusEvent.model_validate(payload)
    return CiFact(
        repo=event.repository.full_name,
        head_sha=event.sha,
        pr_numbers=(),
        source="status",
        name=event.context,
        conclusion=_STATUS_STATES.get(event.state.lower(), "none"),
        updated_at=event.updated_at,
    )


# ── Reviews ─────────────────────────────────────────────────────────────────────────────────


class GhReview(_Model):
    id: int
    state: str
    user: GhUser
    submitted_at: datetime | None = None
    commit_id: str | None = None


class ReviewEvent(_Model):
    action: str
    review: GhReview
    pull_request: GhPullRequest
    repository: GhRepoRef
    sender: GhUser


@dataclass(frozen=True)
class ReviewFact:
    repo: str
    pr_number: int
    reviewer: ActorRef
    state: str  # lowercased: approved | changes_requested | commented | dismissed
    submitted_at: datetime | None
    pr: PrSnapshot  # the embedded PR, so a review that arrives first still links


def parse_review(payload: dict[str, Any]) -> ReviewFact:
    event = ReviewEvent.model_validate(payload)
    state = "dismissed" if event.action == "dismissed" else event.review.state.lower()
    return ReviewFact(
        repo=event.repository.full_name,
        pr_number=event.pull_request.number,
        reviewer=actor_ref(event.review.user),
        state=state,
        submitted_at=event.review.submitted_at,
        pr=_pr_snapshot(event.pull_request, event.repository, event.sender),
    )


# ── REST reviews and CI (reconcile, GH-06) ──────────────────────────────────────────────────


def review_facts_from_rest(
    repo: str, number: int, reviews: list[dict[str, Any]], *, pr: PrSnapshot
) -> list[ReviewFact]:
    """`GET /pulls/{n}/reviews` as the facts the `pull_request_review` deliveries produce, oldest
    first. REST states are UPPERCASE (`APPROVED`, `CHANGES_REQUESTED`, `COMMENTED`,
    `DISMISSED`) and are lowercased. A `PENDING` review (an unsubmitted draft) and a review whose
    account was deleted (`user: null`) are skipped. `pr` is the PR's snapshot (from
    `pr_snapshot_from_rest`), embedded like the webhook embeds it."""
    facts: list[ReviewFact] = []
    for raw in reviews:
        if not isinstance(raw, dict) or raw.get("user") is None:
            continue
        review = GhReview.model_validate(raw)
        state = review.state.lower()
        if state == "pending":
            continue
        facts.append(
            ReviewFact(
                repo=repo,
                pr_number=number,
                reviewer=actor_ref(review.user),
                state=state,
                submitted_at=review.submitted_at,
                pr=pr,
            )
        )
    return facts


class GhStatusEntry(_Model):
    context: str
    state: str
    updated_at: datetime


class GhCombinedStatus(_Model):
    total_count: int = 0
    statuses: list[GhStatusEntry] = Field(default_factory=list)


def ci_facts_from_rest(
    repo: str,
    sha: str,
    suites: list[dict[str, Any]] | None,
    status: dict[str, Any] | None,
) -> list[CiFact]:
    """`GET /commits/{sha}/check-suites` and `GET /commits/{sha}/status` as the facts the
    `check_suite` and `status` deliveries produce. Per `app.slug` only the latest completed suite
    counts (newest `updated_at`, then highest id: a re-run adds a suite for the same sha); a suite
    that has not completed is skipped, as the webhook path applies only `completed`. A combined
    status with `total_count == 0` means "no statuses", never pending (Pitfall 4). `suites=None`
    (the token may not read check suites, RESEARCH A3) gives only the status facts."""
    facts: list[CiFact] = []
    latest: dict[str, GhCheckSuite] = {}
    for raw in suites or []:
        suite = GhCheckSuite.model_validate(raw)
        if suite.status is not None and suite.status != "completed":
            continue
        current = latest.get(suite.app.slug)
        if current is None or (suite.updated_at, suite.id) > (current.updated_at, current.id):
            latest[suite.app.slug] = suite
    for slug in sorted(latest):
        suite = latest[slug]
        facts.append(
            CiFact(
                repo=repo,
                head_sha=suite.head_sha,
                pr_numbers=tuple(sorted({p.number for p in suite.pull_requests})),
                source="suite",
                name=slug,
                conclusion=suite_conclusion(suite.conclusion),
                updated_at=suite.updated_at,
                suite_id=suite.id,
            )
        )
    combined = GhCombinedStatus.model_validate(status) if status is not None else None
    if combined is not None and combined.total_count > 0:
        for entry in sorted(combined.statuses, key=lambda e: e.context):
            facts.append(
                CiFact(
                    repo=repo,
                    head_sha=sha,
                    pr_numbers=(),
                    source="status",
                    name=entry.context,
                    conclusion=_STATUS_STATES.get(entry.state.lower(), "none"),
                    updated_at=entry.updated_at,
                )
            )
    return facts


# ── The dispatcher ─────────────────────────────────────────────────────────────────────────

# D-10: the actions the engine applies; any other action of these events is ignored.
PR_ACTIONS: frozenset[str] = frozenset(
    {
        "opened",
        "edited",
        "reopened",
        "closed",
        "ready_for_review",
        "converted_to_draft",
        "synchronize",
        "review_requested",
        "review_request_removed",
    }
)
REVIEW_ACTIONS: frozenset[str] = frozenset({"submitted", "dismissed"})
CHECK_SUITE_ACTIONS: frozenset[str] = frozenset({"completed"})


def is_handled(event: str, action: str | None) -> bool:
    """Whether the engine applies this event + action (D-10 as amended). Pure."""
    if event == "pull_request":
        return action in PR_ACTIONS
    if event == "pull_request_review":
        return action in REVIEW_ACTIONS
    if event == "check_suite":
        return action in CHECK_SUITE_ACTIONS
    return event in {"push", "create", "delete", "status"}


@dataclass(frozen=True)
class ParsedDelivery:
    kind: Literal["pr", "branch", "ci", "review", "ignored"]
    pr: PrSnapshot | None = None
    branch: BranchSnapshot | None = None
    ci: CiFact | None = None
    review: ReviewFact | None = None


def parse_delivery(event: str, action: str | None, payload: dict[str, Any]) -> ParsedDelivery:
    """One stored delivery as a snapshot or a fact. Raises `pydantic.ValidationError` when a
    handled event lacks what the engine needs."""
    if not is_handled(event, action if action is not None else payload.get("action")):
        return ParsedDelivery(kind="ignored")
    if event == "pull_request":
        return ParsedDelivery(kind="pr", pr=parse_pull_request(payload))
    if event == "pull_request_review":
        return ParsedDelivery(kind="review", review=parse_review(payload))
    if event == "push":
        return ParsedDelivery(kind="branch", branch=parse_push(payload))
    if event in {"create", "delete"}:
        snap = parse_ref_event(event, payload)
        return ParsedDelivery(kind="branch", branch=snap) if snap else ParsedDelivery("ignored")
    if event == "check_suite":
        return ParsedDelivery(kind="ci", ci=parse_check_suite(payload))
    return ParsedDelivery(kind="ci", ci=parse_status(payload))
