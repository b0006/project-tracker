"""`GET` / `PATCH /team/settings` (FLOW-01; D-01, D-01a, D-01b, D-01c, D-18): the lead's runtime
WIP limits, the per-person overrides and the history of every change, and `GET /wip` following
them.
"""

from __future__ import annotations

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
