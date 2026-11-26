"""`github_parser.parse_delivery` on the trimmed sandbox deliveries and the synthetic ones
(D-10 as amended, D-12, D-13, D-14; RESEARCH Event matrix and Pattern 5). Pure: no DB.

Also the inbox's action filter (`github_service.inbox_row`, pure): only the handled events and
actions keep their payload.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime

import pytest

from src.services import github_parser, github_service
from src.services.github_parser import parse_delivery

from .github_helpers import FIXTURES, load_fixture, with_owner

ORG = "ulbi-project-group-12"
REPO = f"{ORG}/tracker-webhook-sandbox"


def parsed(name: str, **payload_changes):
    fixture = load_fixture(name)
    payload = copy.deepcopy(fixture["payload"])
    payload.update(payload_changes)
    return parse_delivery(fixture["event"], payload.get("action"), payload)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


# ── Fixtures ────────────────────────────────────────────────────────────────────────────────


def test_there_are_enough_fixtures_and_no_email_survives():
    files = sorted(FIXTURES.glob("*.json"))
    assert len(files) >= 33
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert "@gmail.com" not in text, f.name
        data = json.loads(text)
        assert set(data) >= {"event", "guid", "payload"}, f.name


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("*.json")), ids=lambda p: p.stem)
def test_every_fixture_parses_without_error(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    out = parse_delivery(data["event"], data["payload"].get("action"), data["payload"])
    expected = "ignored" if data["event"] in {"ping", "check_run"} else None
    if expected:
        assert out.kind == expected
    else:
        assert out.kind in {"pr", "branch", "ci", "review"}


# ── Pushes and create / delete ──────────────────────────────────────────────────────────────


def test_a_new_branch_push_drives_its_key_with_the_sha_and_pushed_at():
    out = parsed("push_branch_created")
    assert out.kind == "branch"
    b = out.branch
    assert (b.repo, b.ref, b.ref_type, b.exists) == (REPO, "feat/UL-1-first-branch", "branch", True)
    assert b.head_sha == "4f48c45eed674219f476820bd9594026b36bf550"
    assert b.updated_at == at("2026-11-08T00:19:15")  # repository.pushed_at, epoch seconds
    assert b.drive_keys == {1} and b.link_keys == set()
    assert (b.sender.login, b.sender.is_bot) == ("soadap", False)
    assert b.url == f"https://github.com/{REPO}/tree/feat/UL-1-first-branch"


def test_a_branch_created_at_an_existing_sha_has_no_commits_and_still_drives():
    b = parsed("push_branch_created_no_commits").branch
    assert (b.ref, b.exists, b.drive_keys) == ("feat/UL-3-multi", True, {3})


def test_a_forced_push_carries_the_new_head():
    b = parsed("push_forced").branch
    assert b.exists and b.head_sha.startswith("9f499d9")
    assert b.updated_at == at("2026-11-08T00:19:45")


def test_a_deleted_branch_has_no_head():
    b = parsed("push_branch_deleted").branch
    assert (b.exists, b.head_sha, b.drive_keys) == (False, None, {1})
    assert b.updated_at == at("2026-11-08T00:20:28")


def test_commit_keys_on_the_default_branch_are_ignored():
    b = parsed("push_default_branch_squash").branch
    assert b.ref == "main" == b.default_branch
    assert "UL-1" in load_fixture("push_default_branch_squash")["payload"]["commits"][0]["message"]
    assert b.drive_keys == set() and b.link_keys == set()


def test_a_tag_push_names_no_ticket():
    b = parsed("push_tag").branch
    assert (b.ref_type, b.ref) == ("tag", "v1")
    assert b.drive_keys == set() and b.link_keys == set()


def test_create_and_delete_are_duplicates_of_the_push():
    created, pushed = parsed("create_branch").branch, parsed("push_branch_created").branch
    assert (created.ref, created.exists, created.drive_keys) == (
        pushed.ref,
        pushed.exists,
        pushed.drive_keys,
    )
    assert created.head_sha is None  # create carries no sha; the push's stays
    assert created.updated_at == pushed.updated_at  # ISO pushed_at on create
    deleted, push_deleted = parsed("delete_branch").branch, parsed("push_branch_deleted").branch
    assert (deleted.exists, deleted.updated_at) == (False, push_deleted.updated_at)


def test_a_tag_create_is_ignored():
    assert parsed("create_branch", ref="v1", ref_type="tag").kind == "ignored"


def test_a_revert_branch_and_its_commits_only_link():
    b = parsed("push_revert_branch").branch
    assert b.is_revert is True
    assert b.drive_keys == set() and b.link_keys == {1}


def _push_with(messages: list[str], *, sender_type: str = "User", ref: str = "chore/x") -> object:
    fixture = load_fixture("push_branch_created")
    payload = copy.deepcopy(fixture["payload"])
    payload["ref"] = f"refs/heads/{ref}"
    payload["commits"] = [{"id": f"{i:040x}", "message": m} for i, m in enumerate(messages)]
    payload["sender"]["type"] = sender_type
    return parse_delivery("push", None, payload).branch


def test_commit_closing_keys_drive_and_plain_keys_link():
    b = _push_with(["fixes UL-5 at last", "see UL-6", "Resolves: ul-7"])
    assert b.drive_keys == {5, 7} and b.link_keys == {6}


def test_a_bots_push_only_links():
    b = _push_with(["fixes UL-5"], sender_type="Bot", ref="feat/UL-4-bump")
    assert b.drive_keys == set() and b.link_keys == {4, 5}


def test_github_merge_commits_name_no_ticket():
    b = _push_with(["Merge pull request #4 from org/feat/UL-11-into-dev", "Merge branch 'UL-3'"])
    assert b.drive_keys == set() and b.link_keys == set()


# ── CI ──────────────────────────────────────────────────────────────────────────────────────


def test_a_completed_suite_with_its_pull_request():
    c = parsed("check_suite_success").ci
    assert (c.source, c.name, c.conclusion) == ("suite", "github-actions", "success")
    assert c.pr_numbers == (1,) and c.head_sha.startswith("4f48c45")
    assert c.updated_at == at("2026-11-08T00:19:34") and c.suite_id == 114944643148


def test_a_suite_after_a_merge_into_develop_has_no_pull_requests():
    c = parsed("check_suite_success_no_prs").ci
    assert c.pr_numbers == () and c.head_sha.startswith("38df9f4")


def test_a_failed_suite():
    c = parsed("check_suite_failure").ci
    assert (c.conclusion, c.pr_numbers) == ("failure", (3,))


def test_a_commit_status():
    c = parsed("status_failure").ci
    assert (c.source, c.name, c.conclusion, c.pr_numbers) == ("status", "ci/legacy", "failure", ())
    assert c.head_sha.startswith("9f499d9")


@pytest.mark.parametrize(
    ("conclusion", "expected"),
    [
        ("failure", "failure"),
        ("timed_out", "failure"),
        ("action_required", "failure"),
        ("startup_failure", "failure"),
        ("success", "success"),
        ("neutral", "success"),
        ("skipped", "success"),
        ("cancelled", "none"),
        ("stale", "none"),
        ("SUCCESS", "success"),
        ("something_new", "none"),
        (None, "none"),
    ],
)
def test_the_suite_conclusion_map(conclusion, expected):
    assert github_parser.suite_conclusion(conclusion) == expected


@pytest.mark.parametrize(
    ("state", "expected"),
    [("success", "success"), ("failure", "failure"), ("error", "failure"), ("pending", "pending")],
)
def test_the_status_state_map(state, expected):
    assert parsed("status_failure", state=state).ci.conclusion == expected


# ── Reviews and pull requests ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("name", "state", "login"),
    [
        ("pull_request_review_commented", "commented", "soadap"),
        ("pull_request_review_approved", "approved", "bob-gh"),
        ("pull_request_review_changes_requested", "changes_requested", "carol-gh"),
        ("pull_request_review_dismissed", "dismissed", "carol-gh"),
    ],
)
def test_reviews_carry_the_reviewer_and_the_embedded_pr(name, state, login):
    r = parsed(name).review
    assert (r.state, r.reviewer.login, r.pr_number) == (state, login, 1)
    assert r.pr.number == 1 and r.pr.title == "UL-1 UL-8 First change"


def test_review_states_are_lowercased():
    fixture = load_fixture("pull_request_review_approved")
    payload = copy.deepcopy(fixture["payload"])
    payload["review"]["state"] = "APPROVED"
    assert parse_delivery("pull_request_review", "submitted", payload).review.state == "approved"


def test_review_requested_carries_the_reviewers():
    pr = parsed("pull_request_review_requested").pr
    assert [(r.login, r.github_id) for r in pr.requested_reviewers] == [("bob-gh", 9001)]


def test_a_fork_pr_and_a_bot_pr_are_recognised():
    fork = parsed("pull_request_opened_fork").pr
    assert fork.is_fork is True and fork.author.is_bot is False
    bot = parsed("pull_request_opened_bot").pr
    assert bot.is_fork is False and bot.author.is_bot is True


def test_a_pr_snapshot_knows_its_sender():
    pr = parsed("pull_request_opened_lowercase_title").pr
    assert pr.sender is not None and pr.sender.login == "soadap"


@pytest.mark.parametrize("action", ["labeled", "assigned", "locked"])
def test_other_pull_request_actions_are_ignored(action):
    assert parsed("pull_request_opened_draft", action=action).kind == "ignored"


def test_a_requested_check_suite_and_an_edited_review_are_ignored():
    assert parsed("check_suite_success", action="requested").kind == "ignored"
    assert parsed("pull_request_review_approved", action="edited").kind == "ignored"


# ── The inbox filter ────────────────────────────────────────────────────────────────────────


def _row(name: str, *, event: str | None = None, **payload_changes) -> dict:
    fixture = load_fixture(name)
    payload = copy.deepcopy(fixture["payload"])
    payload.update(payload_changes)
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return github_service.inbox_row(
        event=event or fixture["event"], delivery_id=fixture["guid"], raw=raw, org=ORG
    )


@pytest.mark.parametrize(
    "name",
    [
        "pull_request_opened_draft",
        "pull_request_review_approved",
        "pull_request_review_dismissed",
        "push_branch_created",
        "create_branch",
        "delete_branch",
        "check_suite_success",
        "status_failure",
    ],
)
def test_handled_events_are_queued_with_their_payload(name):
    row = _row(name)
    assert row["status"] == "pending" and row["payload_json"] is not None


@pytest.mark.parametrize(
    ("name", "event", "changes"),
    [
        ("check_run_created", None, {}),
        ("ping", None, {}),
        ("pull_request_opened_draft", "workflow_run", {}),
        ("pull_request_opened_draft", "workflow_job", {}),
        ("pull_request_opened_draft", "label", {}),
        ("pull_request_opened_draft", None, {"action": "labeled"}),
        ("check_suite_success", None, {"action": "requested"}),
        ("pull_request_review_approved", None, {"action": "edited"}),
        ("create_branch", None, {"ref_type": "tag"}),
    ],
)
def test_noise_is_stored_ignored_without_its_payload(name, event, changes):
    row = _row(name, event=event, **changes)
    assert row["status"] == "ignored" and row["payload_json"] is None


def test_a_push_outside_the_org_is_ignored():
    fixture = load_fixture("push_other_owner")
    raw = json.dumps(fixture["payload"]).encode()
    row = github_service.inbox_row(event="push", delivery_id="x", raw=raw, org=ORG)
    assert row["status"] == "ignored" and row["payload_json"] is None
    again = with_owner(load_fixture("push_branch_created"), "someone-else")
    raw = json.dumps(again["payload"]).encode()
    assert github_service.inbox_row(event="push", delivery_id="y", raw=raw, org=ORG)["status"] == (
        "ignored"
    )


# ── push_touches: does a push change the DB schema file (Phase 11, D-02) ─────────────────────

SCHEMA = "apps/api/prisma/schema.prisma"


def _commit(*, modified=(), added=(), removed=()) -> dict:
    return {"id": "x", "modified": list(modified), "added": list(added), "removed": list(removed)}


def _push(commits, **extra) -> dict:
    return {"ref": "refs/heads/main", "commits": commits, **extra}


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        pytest.param(_push([_commit(modified=[SCHEMA])]), "yes", id="modified"),
        pytest.param(_push([_commit(added=[SCHEMA])]), "yes", id="added"),
        pytest.param(_push([_commit(), _commit(removed=[SCHEMA])]), "yes", id="removed-later"),
        pytest.param(_push([_commit(modified=["README.md"])]), "no", id="other-paths"),
        pytest.param(_push([_commit(modified=[SCHEMA])], deleted=True), "no", id="deleted"),
        pytest.param(_push([_commit(modified=["a"])], forced=True), "unknown", id="forced"),
        pytest.param({"ref": "refs/heads/main"}, "unknown", id="no-commits"),
        pytest.param(_push("not a list"), "unknown", id="commits-not-a-list"),
        pytest.param(_push([]), "unknown", id="empty"),
        pytest.param(_push([_commit()] * 2048), "unknown", id="2048-commits"),
        pytest.param(_push([{"id": "x", "added": [], "removed": []}]), "unknown", id="no-modified"),
        pytest.param(_push(["not a commit"]), "unknown", id="not-a-commit"),
    ],
)
def test_push_touches(payload: dict, expected: str):
    assert github_parser.push_touches(payload, path=SCHEMA) == expected


def test_push_touches_on_the_real_squash_fixture_is_unknown():
    """Real deliveries of this kind carry no file lists in the fixture: `unknown`, a refresh."""
    payload = load_fixture("push_default_branch_squash")["payload"]
    assert github_parser.push_touches(payload, path=SCHEMA) == "unknown"
