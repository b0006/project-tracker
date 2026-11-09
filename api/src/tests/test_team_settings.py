"""`GET` / `PATCH /team/settings` (FLOW-01; D-01, D-01a, D-01b, D-01c, D-18): the lead's runtime
WIP limits, the per-person overrides and the history of every change, and `GET /wip` following
them.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import TeamSettingsChange, TeamSettingsOverride, User
from src.services import ticket_service, user_service

SETTINGS = "/api/v1/team/settings"


async def _settings(client, auth) -> dict:
    r = await client.get(SETTINGS, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def test_tracer_lead_raises_the_review_limit_and_everyone_reads_it(
    client, lead, lead_auth, member_auth
):
    before = await _settings(client, lead_auth)
    assert before["revision"] == 1
    assert before["wip"]["review_limit"] == 5
    assert before["overridden"] == {
        "person_limit": False,
        "blocked_extra": False,
        "review_limit": False,
    }
    assert before["overrides"] == [] and before["history"] == []

    r = await client.patch(
        SETTINGS, json={"revision": 1, "wip": {"review_limit": 7}}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["wip"]["review_limit"] == 7
    assert body["defaults"]["review_limit"] == 5
    assert body["overridden"]["review_limit"] is True
    assert body["revision"] == 2
    assert body["updated_by"] == {"id": lead.id, "name": "Lead"}
    assert body["updated_at"] is not None
    assert len(body["history"]) == 1
    row = body["history"][0]
    assert row["field"] == "wip_review_limit"
    assert row["old_value"] is None and row["new_value"] == 7
    assert row["changed_by"] == {"id": lead.id, "name": "Lead"}
    assert row["subject_user"] is None

    seen = await _settings(client, member_auth)
    assert seen["wip"] == body["wip"]
    assert seen["revision"] == 2
    assert seen["history"] == body["history"]


# ── Task 2: the board follows, the order of refusals, ranges, resets, no-ops, overrides ──


async def _ticket(actor, title: str, *, status: str, assignees: tuple = ()) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority="MEDIUM",
            type="TASK",
            assignees=[u.id for u in assignees],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _wip(client, auth) -> dict:
    r = await client.get("/api/v1/wip", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _person(body: dict, user) -> dict:
    return next(p for p in body["people"] if p["user_id"] == user.id)


async def _patch(client, auth, body: dict):
    return await client.patch(SETTINGS, json=body, headers=auth)


async def _ok(client, auth, body: dict) -> dict:
    r = await _patch(client, auth, body)
    assert r.status_code == 200, r.text
    return r.json()


def _refused(r, status: int, code: str) -> dict:
    assert r.status_code == status, r.text
    body = r.json()
    assert body["code"] == code, body
    return body


async def _deactivate(user_id: int) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        assert u is not None
        u.is_active = False
        await db.commit()


async def _history_count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(TeamSettingsChange))).scalar_one()


async def test_the_board_follows_the_stored_review_limit(client, lead_auth, member_auth):
    assert (await _wip(client, member_auth))["limits"]["review"] == 5
    await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 7}})
    body = await _wip(client, member_auth)
    assert body["limits"]["review"] == 7
    assert body["review"]["limit"] == 7


async def test_no_row_or_null_columns_keep_the_env_defaults(client, lead_auth, member_auth):
    defaults = {"person": 1, "blocked_extra": 1, "person_with_blocked": 2, "review": 5}
    assert (await _wip(client, member_auth))["limits"] == defaults
    await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 9}})
    await _ok(client, lead_auth, {"revision": 2, "wip": {"review_limit": None}})
    assert (await _wip(client, member_auth))["limits"] == defaults


async def test_a_stored_person_limit_of_two_makes_two_in_progress_not_over(
    client, alice, lead_auth, member_auth
):
    for i in range(2):
        await _ticket(alice, f"doing {i}", status="IN_PROGRESS", assignees=(alice,))
    assert _person(await _wip(client, member_auth), alice)["over"] is True
    await _ok(client, lead_auth, {"revision": 1, "wip": {"person_limit": 2}})
    body = await _wip(client, member_auth)
    assert body["limits"]["person"] == 2
    assert _person(body, alice) == {"user_id": alice.id, "count": 2, "limit": 2, "over": False}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"wip": {"person_limit": True}},
        {"revision": "x"},
        {"overrides": "nope"},
        {"revision": 1, "wip": {"review_limit": 7}},
        {"revision": 1, "wipp": {}},
    ],
)
async def test_a_member_learns_only_forbidden(client, member_auth, body):
    _refused(await _patch(client, member_auth, body), 403, "forbidden")
    assert await _history_count() == 0


async def test_revision_is_required_must_be_an_int_and_must_be_current(client, lead_auth):
    _refused(
        await _patch(client, lead_auth, {"wip": {"review_limit": 7}}), 422, "revision_required"
    )
    for bad in (True, 1.0, "1"):
        _refused(
            await _patch(client, lead_auth, {"revision": bad, "wip": {"review_limit": 7}}),
            422,
            "invalid_input",
        )
    await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 7}})
    body = _refused(
        await _patch(client, lead_auth, {"revision": 1, "wip": {"review_limit": 8}}),
        409,
        "stale_settings",
    )
    assert body["revision"] == 2
    assert (await _settings(client, lead_auth))["wip"]["review_limit"] == 7


_RANGES = {"person_limit": (1, 5), "blocked_extra": (0, 3), "review_limit": (1, 20)}


@pytest.mark.parametrize("field", list(_RANGES))
async def test_each_limit_takes_its_range_and_refuses_the_rest(client, lead_auth, field):
    lo, hi = _RANGES[field]
    revision = 1
    for good in (lo, hi):
        body = await _ok(client, lead_auth, {"revision": revision, "wip": {field: good}})
        assert body["wip"][field] == good
        revision = body["revision"]
    for bad in (lo - 1, hi + 1, True, 1.5, "2", 1.0):
        body = _refused(
            await _patch(client, lead_auth, {"revision": revision, "wip": {field: bad}}),
            422,
            "invalid_wip_limit",
        )
        assert {k: body[k] for k in ("field", "min", "max")} == {
            "field": field,
            "min": lo,
            "max": hi,
        }
    assert (await _settings(client, lead_auth))["revision"] == revision


@pytest.mark.parametrize(
    "body",
    [
        {"wip": [1]},
        {"wip": "7"},
        {"wip": {"review_limit": 7, "colour": "red"}},
        {"overrides": {"user_id": 1, "person_limit": 2}},
        {"overrides": [1]},
        {"overrides": [{"user_id": 1}]},
        {"overrides": [{"user_id": 1, "person_limit": 2, "extra": 1}]},
        {"wipp": {"review_limit": 9}},
        {"override": [{"user_id": 1, "person_limit": 2}]},
        {"wip": {"review_limit": 9}, "colour": "red"},
    ],
)
async def test_a_body_of_the_wrong_shape_is_invalid_input(client, lead_auth, body):
    _refused(await _patch(client, lead_auth, {"revision": 1, **body}), 422, "invalid_input")
    assert await _history_count() == 0


@pytest.mark.parametrize("raw", ["[1]", '"x"', "5", "null"])
async def test_a_body_that_is_not_an_object_is_invalid_input_for_a_lead(client, lead_auth, raw):
    r = await client.patch(
        SETTINGS, content=raw, headers={**lead_auth, "Content-Type": "application/json"}
    )
    _refused(r, 422, "invalid_input")
    assert await _history_count() == 0


async def test_an_unknown_top_level_key_is_refused_and_saves_nothing(client, lead_auth):
    _refused(
        await _patch(client, lead_auth, {"revision": 1, "wipp": {"review_limit": 9}}),
        422,
        "invalid_input",
    )
    # Even next to a valid change: nothing is saved and the revision stays.
    _refused(
        await _patch(client, lead_auth, {"revision": 1, "wip": {"review_limit": 9}, "x": 1}),
        422,
        "invalid_input",
    )
    body = await _settings(client, lead_auth)
    assert body["revision"] == 1
    assert body["wip"]["review_limit"] == 5
    assert await _history_count() == 0


async def test_null_resets_a_limit_to_the_env_default(client, lead_auth):
    await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 7}})
    body = await _ok(client, lead_auth, {"revision": 2, "wip": {"review_limit": None}})
    assert body["wip"]["review_limit"] == 5
    assert body["overridden"]["review_limit"] is False
    assert body["revision"] == 3
    newest = body["history"][0]
    assert (newest["field"], newest["old_value"], newest["new_value"]) == (
        "wip_review_limit",
        7,
        None,
    )


async def test_a_patch_that_changes_nothing_writes_nothing(client, lead_auth):
    first = await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 7}})
    for body in (
        {"revision": 2},
        {"revision": 2, "wip": {"review_limit": 7}},
        {"revision": 2, "wip": {}, "overrides": []},
    ):
        again = await _ok(client, lead_auth, body)
        assert again["revision"] == 2
        assert again["updated_at"] == first["updated_at"]
        assert len(again["history"]) == 1
    assert await _history_count() == 1


async def test_a_patch_on_a_fresh_db_with_only_nulls_writes_nothing(client, lead_auth):
    body = await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": None}})
    assert body["revision"] == 1 and body["history"] == []


async def test_one_history_row_per_changed_field_and_one_revision_bump(client, lead_auth):
    body = await _ok(
        client, lead_auth, {"revision": 1, "wip": {"person_limit": 2, "review_limit": 6}}
    )
    assert body["revision"] == 2
    assert {(h["field"], h["old_value"], h["new_value"]) for h in body["history"]} == {
        ("wip_person_limit", None, 2),
        ("wip_review_limit", None, 6),
    }


async def test_an_override_sets_and_removes_a_personal_limit(
    client, alice, lead, lead_auth, member_auth
):
    await _ticket(alice, "doing", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(alice, "doing 2", status="IN_PROGRESS", assignees=(alice,))
    body = await _ok(
        client, lead_auth, {"revision": 1, "overrides": [{"user_id": alice.id, "person_limit": 2}]}
    )
    assert body["revision"] == 2
    assert [(o["user_id"], o["name"], o["person_limit"]) for o in body["overrides"]] == [
        (alice.id, "Alice", 2)
    ]
    assert body["overrides"][0]["updated_by"] == {"id": lead.id, "name": "Lead"}
    assert body["history"][0]["field"] == f"override:{alice.id}"
    assert body["history"][0]["subject_user"] == {"id": alice.id, "name": "Alice"}
    wip = await _wip(client, member_auth)
    assert _person(wip, alice) == {"user_id": alice.id, "count": 2, "limit": 2, "over": False}
    assert wip["limits"]["person"] == 1  # the team value is unchanged

    # The BLOCKED extra still adds on top of the personal limit.
    await _ticket(alice, "stuck", status="BLOCKED", assignees=(alice,))
    assert _person(await _wip(client, member_auth), alice)["limit"] == 3

    body = await _ok(
        client,
        lead_auth,
        {"revision": 2, "overrides": [{"user_id": alice.id, "person_limit": None}]},
    )
    assert body["overrides"] == []
    newest = body["history"][0]
    assert (newest["field"], newest["old_value"], newest["new_value"]) == (
        f"override:{alice.id}",
        2,
        None,
    )
    assert newest["subject_user"] == {"id": alice.id, "name": "Alice"}
    assert _person(await _wip(client, member_auth), alice)["limit"] == 2  # 1 + the BLOCKED extra


async def test_an_override_for_someone_who_cannot_have_one_is_refused(
    client, alice, bob, lead_auth
):
    async with SessionLocal() as db:
        github = await user_service.github_system_user(db)
        await db.commit()
        github_id = github.id
    await _deactivate(bob.id)
    for user_id in (999_999, github_id, bob.id, True, "1", 1.0, {"a": 1}, "x" * 500):
        body = _refused(
            await _patch(
                client,
                lead_auth,
                {"revision": 1, "overrides": [{"user_id": user_id, "person_limit": 2}]},
            ),
            422,
            "invalid_wip_override",
        )
        # Only a valid id is echoed (the UI places the error under that row); anything else is
        # null and never copied into the body.
        echoed = user_id if type(user_id) is int else None
        assert body["user_id"] == echoed
        if echoed is None:
            assert "x" * 50 not in body["detail"]
    twice = [{"user_id": alice.id, "person_limit": 2}, {"user_id": alice.id, "person_limit": 3}]
    body = _refused(
        await _patch(client, lead_auth, {"revision": 1, "overrides": twice}),
        422,
        "invalid_wip_override",
    )
    assert body["user_id"] == alice.id
    for bad in (0, 6, True, 1.5, "2"):
        body = _refused(
            await _patch(
                client,
                lead_auth,
                {"revision": 1, "overrides": [{"user_id": alice.id, "person_limit": bad}]},
            ),
            422,
            "invalid_wip_limit",
        )
        assert {k: body[k] for k in ("field", "user_id", "min", "max")} == {
            "field": "override",
            "user_id": alice.id,
            "min": 1,
            "max": 5,
        }
    assert await _history_count() == 0


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
async def test_a_nan_override_user_id_is_a_422_with_no_echo_not_a_500(client, lead_auth, literal):
    # Starlette's JSON parser takes the non-standard NaN / Infinity literals; the error body must
    # still render (JSONResponse refuses NaN), so the value is not echoed.
    raw = f'{{"revision": 1, "overrides": [{{"user_id": {literal}, "person_limit": 2}}]}}'
    r = await client.patch(
        SETTINGS, content=raw, headers={**lead_auth, "Content-Type": "application/json"}
    )
    body = _refused(r, 422, "invalid_wip_override")
    assert body["user_id"] is None
    assert await _history_count() == 0


@pytest.mark.parametrize("user_id", [10**30, 2**63, -(2**63) - 1, 0, -1])
async def test_an_override_user_id_outside_the_id_range_is_refused_not_a_500(
    client, lead_auth, user_id
):
    _refused(
        await _patch(
            client,
            lead_auth,
            {"revision": 1, "overrides": [{"user_id": user_id, "person_limit": 2}]},
        ),
        422,
        "invalid_wip_override",
    )
    assert await _history_count() == 0


async def test_too_many_overrides_in_one_change_is_invalid_input(client, alice, lead_auth):
    many = [{"user_id": alice.id + i, "person_limit": 2} for i in range(51)]
    _refused(
        await _patch(client, lead_auth, {"revision": 1, "overrides": many}), 422, "invalid_input"
    )
    assert await _history_count() == 0


def test_the_published_patch_schema_states_the_override_bounds():
    """R2 IN-05: the schema advertises what the service enforces (at most `MAX_OVERRIDES`
    entries, a `user_id` of at least 1) and stays a closed object."""
    from src.core.wip import MAX_OVERRIDES
    from src.main import app

    schema = app.openapi()["components"]["schemas"]["TeamSettingsPatch"]
    assert schema["additionalProperties"] is False
    overrides = schema["properties"]["overrides"]
    assert overrides["maxItems"] == MAX_OVERRIDES == 50
    assert overrides["items"]["properties"]["user_id"] == {"type": "integer", "minimum": 1}


async def test_a_deactivated_users_override_is_hidden_ignored_and_can_be_cleared(
    client, alice, bob, lead_auth, member_auth
):
    await _ok(
        client, lead_auth, {"revision": 1, "overrides": [{"user_id": bob.id, "person_limit": 4}]}
    )
    await _deactivate(bob.id)
    body = await _settings(client, lead_auth)
    assert body["overrides"] == []
    assert bob.id not in {p["user_id"] for p in (await _wip(client, member_auth))["people"]}
    # Clearing a since-deactivated user's override is allowed (a cleanup is never refused).
    body = await _ok(
        client, lead_auth, {"revision": 2, "overrides": [{"user_id": bob.id, "person_limit": None}]}
    )
    assert body["revision"] == 3
    assert body["history"][0]["field"] == f"override:{bob.id}"
    async with SessionLocal() as db:
        assert await db.get(TeamSettingsOverride, bob.id) is None


async def test_history_keeps_the_last_twenty_newest_first_for_everyone(
    client, lead_auth, member_auth
):
    revision = 1
    for i in range(22):
        body = await _ok(
            client, lead_auth, {"revision": revision, "wip": {"review_limit": 1 + i % 20}}
        )
        revision = body["revision"]
    assert revision == 23
    history = body["history"]
    assert len(history) == 20
    ids = [h["id"] for h in history]
    assert ids == sorted(ids, reverse=True)
    assert history[0]["new_value"] == 2  # the 22nd change: 1 + 21 % 20
    assert (await _settings(client, member_auth))["history"] == history


# ── Task 3: the history is append-only on the test DB too (conftest mirrors the triggers) ──


@pytest.mark.parametrize(
    "sql",
    ["UPDATE team_settings_changes SET new_value = 1", "DELETE FROM team_settings_changes"],
)
async def test_the_history_can_never_be_edited_or_deleted(client, lead_auth, sql):
    await _ok(client, lead_auth, {"revision": 1, "wip": {"review_limit": 7}})
    async with SessionLocal() as db:
        with pytest.raises(IntegrityError, match="append-only"):
            await db.execute(text(sql))
        await db.rollback()
    body = await _settings(client, lead_auth)
    assert [(h["field"], h["new_value"]) for h in body["history"]] == [("wip_review_limit", 7)]
