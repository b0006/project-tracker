"""Team-page writes over REST (Phase 5, 05-07: D-01, D-03, D-05, D-07, D-14, D-19, D-20,
DOCS-02, DOCS-04).

A lead creates and saves team pages; every save is a version with its author; stale saves are
409 `stale_doc`; history can be listed, read and restored; repo pages refuse every write; a lead
page is 404 for a member on every read, and member writes are 403 before any lookup.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core import doc_outline
from src.core.db import SessionLocal
from src.core.errors import ForbiddenError, UnprocessableError
from src.models import DocPageVersion
from src.services import docs_service, user_service

REPO = Path(__file__).resolve().parents[3]

BASE = "/api/v1/docs"

LOGIN_BODY = "Intro text.\n\n## Flow\n\nThe user signs in.\n"


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    payload = {"path": "product/login", "title": "Login flow", "body_md": LOGIN_BODY, **body}
    r = await client.post(f"{BASE}/pages", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client: AsyncClient, auth: dict, path: str):
    return await client.get(f"{BASE}/pages/by-path/{path}", headers=auth)


async def _version_count(page_id: int) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(DocPageVersion)
                .where(DocPageVersion.page_id == page_id)
            )
        ).scalar_one()


# ── Create (Task 1) ──────────────────────────────────────────────────────────


async def test_lead_creates_a_product_page_and_a_member_reads_version_1(
    client: AsyncClient, lead, lead_auth, member_auth
):
    created = await _create(client, lead_auth)
    assert created["path"] == "product/login"
    assert created["source"] == "team"
    assert created["kind"] == "page"
    assert created["version"] == 1
    assert created["revision"] == 1

    r = await _get(client, member_auth, "product/login")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == created["id"]
    assert body["title"] == "Login flow"
    assert body["source"] == "team"
    assert body["visibility"] == "team"
    assert body["version"] == 1
    assert body["author"] == {"id": lead.id, "username": "lead", "name": "Lead"}
    assert body["body_md"] == LOGIN_BODY
    assert "flow" in {s["anchor"] for s in body["sections"]}
    assert body["archived"] is False
    assert await _version_count(created["id"]) == 1

    tree = await client.get(f"{BASE}/tree", headers=member_auth)
    assert "product/login" in {row["path"] for row in tree.json()["pages"]}


async def test_member_cannot_create_a_page(client: AsyncClient, member_auth):
    r = await client.post(
        f"{BASE}/pages",
        json={"path": "product/login", "title": "Login flow", "body_md": "x"},
        headers=member_auth,
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_a_taken_path_is_409(client: AsyncClient, lead_auth):
    await _create(client, lead_auth)
    r = await client.post(
        f"{BASE}/pages",
        json={"path": "product/login", "title": "Again", "body_md": "y"},
        headers=lead_auth,
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "doc_path_taken"


async def test_repo_roots_and_bad_paths_are_422(client: AsyncClient, lead_auth):
    for path in ("conventions/x", "tracker/x", "guides/x", "Product/x", "a/b/c/d/e", "product/"):
        r = await client.post(
            f"{BASE}/pages", json={"path": path, "title": "T", "body_md": "x"}, headers=lead_auth
        )
        assert r.status_code == 422, (path, r.text)
        assert r.json()["code"] == "invalid_doc_path", path


async def test_project_and_lead_roots_take_cyrillic_pages_as_written(
    client: AsyncClient, lead_auth, member_auth
):
    # The D-20 seed titles mix Cyrillic, Latin and an en dash on purpose (RUF001).
    title = "3 поток. ТЗ – Аналог Slack"  # noqa: RUF001
    body = "# Техническое задание\n\n## Цели\n\nСделать аналог «Slack» за три недели.\n"  # noqa: RUF001
    await _create(client, lead_auth, path="project/tz", title=title, body_md=body)
    r = await _get(client, member_auth, "project/tz")
    assert r.status_code == 200, r.text
    assert r.json()["title"] == title
    assert r.json()["body_md"] == body
    assert "цели" in {s["anchor"] for s in r.json()["sections"]}

    memo = await _create(
        client,
        lead_auth,
        path="lead/teamlead-memo",
        title="Памятка тимлида",
        body_md="Только для лидов.\n",
        visibility="lead",
    )
    assert memo["visibility"] == "lead"
    r = await _get(client, lead_auth, "lead/teamlead-memo")
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Памятка тимлида"
    r = await _get(client, member_auth, "lead/teamlead-memo")
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


# ── Save, versions, restore (Task 2) ─────────────────────────────────────────

MISSING_ID = 999_999


async def _save(client: AsyncClient, auth: dict, page_id: int, **body):
    return await client.put(f"{BASE}/pages/{page_id}", json=body, headers=auth)


async def _saved(client: AsyncClient, auth: dict, page_id: int, **body) -> dict:
    r = await _save(client, auth, page_id, **body)
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_save_appends_version_2_by_the_lead(client: AsyncClient, lead, lead_auth):
    page = await _create(client, lead_auth)
    out = await _saved(
        client,
        lead_auth,
        page["id"],
        revision=1,
        body_md=LOGIN_BODY + "\n## Errors\n\nWrong password.\n",
        change_note="Add errors",
    )
    assert out["changed"] is True
    assert out["page"]["version"] == 2
    assert out["page"]["revision"] == 2
    assert out["page"]["author"]["id"] == lead.id
    assert "errors" in {s["anchor"] for s in out["page"]["sections"]}
    assert await _version_count(page["id"]) == 2

    r = await client.get(f"{BASE}/pages/{page['id']}/versions", headers=lead_auth)
    assert r.status_code == 200, r.text
    rows = r.json()["versions"]
    assert rows[0]["version"] == 2
    assert rows[0]["change_note"] == "Add errors"
    assert rows[0]["author"]["id"] == lead.id


async def test_a_stale_save_is_409_with_the_current_revision(client: AsyncClient, lead_auth):
    page = await _create(client, lead_auth)
    await _saved(client, lead_auth, page["id"], revision=1, body_md="First edit.\n")
    r = await _save(client, lead_auth, page["id"], revision=1, body_md="Second edit.\n")
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "stale_doc"
    assert r.json()["revision"] == 2
    assert r.json()["detail"] == "Someone else saved this page. Reload to see their version."
    assert await _version_count(page["id"]) == 2


async def test_a_save_that_changes_nothing_writes_no_version(client: AsyncClient, lead_auth):
    page = await _create(client, lead_auth, spec_labels=["spec:login"])
    out = await _saved(
        client,
        lead_auth,
        page["id"],
        revision=1,
        title="Login flow",
        body_md=LOGIN_BODY,
        status=None,
        superseded_by=None,
        spec_labels=["spec:login"],
        visibility="team",
        change_note="Only a note",
    )
    assert out["changed"] is False
    assert out["page"]["version"] == 1
    assert out["page"]["revision"] == 1
    assert await _version_count(page["id"]) == 1


async def test_versions_list_newest_first_and_read_one(client: AsyncClient, lead, lead_auth):
    page = await _create(client, lead_auth, change_note="First draft")
    await _saved(client, lead_auth, page["id"], revision=1, title="Login", body_md="# New\n")
    r = await client.get(f"{BASE}/pages/{page['id']}/versions", headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["page_id"] == page["id"]
    assert body["path"] == "product/login"
    assert body["current_version"] == 2
    assert [v["version"] for v in body["versions"]] == [2, 1]
    first = body["versions"][1]
    assert first["title"] == "Login flow"
    assert first["change_note"] == "First draft"
    assert first["author"] == {"id": lead.id, "username": "lead", "name": "Lead"}
    assert first["status"] is None
    assert first["visibility"] == "team"
    assert first["source_ref"] is None
    assert first["created_at"]

    r = await client.get(f"{BASE}/pages/{page['id']}/versions/1", headers=lead_auth)
    assert r.status_code == 200, r.text
    v1 = r.json()
    assert v1["version"] == 1
    assert v1["current_version"] == 2
    assert v1["title"] == "Login flow"
    assert v1["body_md"] == LOGIN_BODY
    assert [s["anchor"] for s in v1["sections"]] == ["flow"]
    assert v1["source"] == "team"
    assert v1["kind"] == "page"
    assert v1["author"]["id"] == lead.id

    r = await client.get(f"{BASE}/pages/{page['id']}/versions/9", headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await client.get(f"{BASE}/pages/{MISSING_ID}/versions", headers=lead_auth)
    assert r.status_code == 404, r.text


async def test_restore_saves_an_old_version_as_a_new_one(client: AsyncClient, lead_auth):
    page = await _create(client, lead_auth)
    await _saved(client, lead_auth, page["id"], revision=1, title="Login v2", body_md="Changed.\n")
    v1 = (await client.get(f"{BASE}/pages/{page['id']}/versions/1", headers=lead_auth)).json()
    out = await _saved(
        client,
        lead_auth,
        page["id"],
        revision=2,
        title=v1["title"],
        body_md=v1["body_md"],
        status=v1["status"],
        spec_labels=v1["spec_labels"],
        visibility=v1["visibility"],
        change_note="Restored version 1",
    )
    assert out["changed"] is True
    assert out["page"]["version"] == 3
    assert out["page"]["body_md"] == LOGIN_BODY
    assert out["page"]["title"] == "Login flow"
    rows = (await client.get(f"{BASE}/pages/{page['id']}/versions", headers=lead_auth)).json()
    assert [(v["version"], v["title"]) for v in rows["versions"]] == [
        (3, "Login flow"),
        (2, "Login v2"),
        (1, "Login flow"),
    ]
    assert rows["versions"][0]["change_note"] == "Restored version 1"
    v2 = (await client.get(f"{BASE}/pages/{page['id']}/versions/2", headers=lead_auth)).json()
    assert v2["body_md"] == "Changed.\n"


async def test_visibility_is_a_versioned_field_that_hides_the_page_from_members(
    client: AsyncClient, lead_auth, member_auth
):
    page = await _create(client, lead_auth)
    out = await _saved(client, lead_auth, page["id"], revision=1, visibility="lead")
    assert out["changed"] is True
    assert out["page"]["visibility"] == "lead"
    rows = (await client.get(f"{BASE}/pages/{page['id']}/versions", headers=lead_auth)).json()
    assert [v["visibility"] for v in rows["versions"]] == ["lead", "team"]

    missing = [
        await _get(client, member_auth, "product/nope"),
        await client.get(f"{BASE}/pages/{MISSING_ID}/versions", headers=member_auth),
        await client.get(f"{BASE}/pages/{MISSING_ID}/versions/1", headers=member_auth),
    ]
    hidden = [
        await _get(client, member_auth, "product/login"),
        await client.get(f"{BASE}/pages/{page['id']}/versions", headers=member_auth),
        await client.get(f"{BASE}/pages/{page['id']}/versions/1", headers=member_auth),
    ]
    for gone, secret in zip(missing, hidden, strict=True):
        assert gone.status_code == secret.status_code == 404, secret.text
        assert secret.json() == gone.json()
        assert secret.json()["code"] == "not_found"

    assert (await _get(client, lead_auth, "product/login")).status_code == 200
    r = await client.get(f"{BASE}/pages/{page['id']}/versions", headers=lead_auth)
    assert r.status_code == 200
    r = await client.get(f"{BASE}/pages/{page['id']}/versions/1", headers=lead_auth)
    assert r.status_code == 200
    assert r.json()["visibility"] == "team"


async def test_members_read_versions_but_never_save(client: AsyncClient, lead_auth, member_auth):
    page = await _create(client, lead_auth)
    r = await client.get(f"{BASE}/pages/{page['id']}/versions", headers=member_auth)
    assert r.status_code == 200, r.text
    assert [v["version"] for v in r.json()["versions"]] == [1]
    r = await client.get(f"{BASE}/pages/{page['id']}/versions/1", headers=member_auth)
    assert r.status_code == 200, r.text
    for page_id in (page["id"], MISSING_ID):
        r = await _save(client, member_auth, page_id, revision=1, body_md="Member edit.\n")
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
    assert await _version_count(page["id"]) == 1


# ── ADR status, spec labels, limits, archive, read-only (Task 3) ─────────────


@pytest.fixture
async def synced(_truncate) -> None:
    async with SessionLocal() as db:
        await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()


def _repo_adr_path() -> str:
    first = sorted(REPO.glob(doc_outline.ADR_GLOB))[0]
    return f"tracker/adr/{first.name[:-3]}"


async def _post(client: AsyncClient, auth: dict, **body):
    payload = {"path": "product/adr/0001-auth", "title": "Auth", "body_md": "Why.\n", **body}
    return await client.post(f"{BASE}/pages", json=payload, headers=auth)


def _code(r) -> str:
    return r.json().get("code", "")


async def test_a_status_makes_an_adr(client: AsyncClient, lead_auth, member_auth):
    r = await _post(client, lead_auth, status="accepted")
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "adr"
    assert r.json()["status"] == "accepted"
    tree = (await client.get(f"{BASE}/tree", headers=member_auth)).json()["pages"]
    row = next(p for p in tree if p["path"] == "product/adr/0001-auth")
    assert (row["kind"], row["status"]) == ("adr", "accepted")


async def test_adr_status_rules(client: AsyncClient, lead_auth, synced):
    page = await _create(client, lead_auth)  # a plain page
    adr = (await _post(client, lead_auth, status="accepted")).json()

    bad = [
        await _post(client, lead_auth, path="product/adr/x1", status="draft"),
        await _post(client, lead_auth, path="product/adr/x2", status="superseded"),
        await _post(
            client,
            lead_auth,
            path="product/adr/x3",
            status="superseded",
            superseded_by="product/login",
        ),
        await _post(
            client,
            lead_auth,
            path="product/adr/x4",
            status="superseded",
            superseded_by="product/adr/nope",
        ),
        await _post(
            client, lead_auth, path="product/adr/x5", status="superseded", superseded_by="Bad Path"
        ),
        # A plain page never takes a status; an ADR never loses its status.
        await _save(client, lead_auth, page["id"], revision=1, status="accepted"),
        await _save(client, lead_auth, adr["id"], revision=1, status=""),
        # An ADR cannot supersede itself.
        await _save(
            client,
            lead_auth,
            adr["id"],
            revision=1,
            status="superseded",
            superseded_by="product/adr/0001-auth",
        ),
    ]
    for r in bad:
        assert r.status_code == 422, r.text
        assert _code(r) == "invalid_doc_status", r.text

    # Superseded by a repo ADR is fine, and the link resolves both ways' titles.
    r = await _save(
        client,
        lead_auth,
        adr["id"],
        revision=1,
        status="superseded",
        superseded_by=_repo_adr_path(),
    )
    assert r.status_code == 200, r.text
    assert r.json()["page"]["status"] == "superseded"
    assert r.json()["page"]["superseded_by"]["path"] == _repo_adr_path()
    # Back to accepted: the supersede link is cleared.
    r = await _save(client, lead_auth, adr["id"], revision=2, status="accepted")
    assert r.status_code == 200, r.text
    assert r.json()["page"]["superseded_by"] is None


async def test_an_adr_without_status_is_refused_by_the_service(lead):
    async with SessionLocal() as db:
        with pytest.raises(UnprocessableError) as err:
            await docs_service.validate_fields(
                db,
                kind="adr",
                page_path="product/adr/x",
                title="X",
                body_md="",
                status=None,
                superseded_by=None,
                spec_labels=[],
                visibility="team",
                change_note=None,
            )
    assert err.value.code == "invalid_doc_status"


async def test_spec_labels(client: AsyncClient, lead_auth):
    r = await _post(client, lead_auth, path="product/a", spec_labels=["spec:login", "spec:login"])
    assert r.status_code == 201, r.text
    assert r.json()["spec_labels"] == ["spec:login"]
    r = await _post(client, lead_auth, path="product/b", spec_labels=["spec:no-tickets-yet"])
    assert r.status_code == 201, r.text
    for labels in (["login"], ["spec:Login"], ["spec:"], [f"spec:l{i}" for i in range(11)]):
        r = await _post(client, lead_auth, path="product/c", spec_labels=labels)
        assert r.status_code == 422, (labels, r.text)
        assert _code(r) == "invalid_spec_labels"


async def test_title_body_visibility_and_note_limits(client: AsyncClient, lead_auth):
    cases = [
        ({"title": "   "}, "invalid_doc_title"),
        ({"title": "x" * 201}, "invalid_doc_title"),
        ({"body_md": "x" * 200_001}, "doc_too_long"),
        ({"visibility": "admin"}, "invalid_doc_visibility"),
        ({"change_note": "n" * 201}, "invalid_change_note"),
    ]
    for body, code in cases:
        r = await _post(client, lead_auth, path="product/limits", **body)
        assert r.status_code == 422, (body, r.text[:300])
        assert _code(r) == code
    r = await _post(
        client, lead_auth, path="product/limits", title="x" * 200, body_md="x" * 200_000
    )
    assert r.status_code == 201, r.text[:300]
    page = r.json()
    r = await _save(client, lead_auth, page["id"], revision=1, body_md="y" * 200_001)
    assert _code(r) == "doc_too_long"
    r = await _save(client, lead_auth, page["id"], revision=1, visibility="everyone")
    assert _code(r) == "invalid_doc_visibility"


async def test_archive_and_unarchive(client: AsyncClient, lead_auth, member_auth):
    page = await _create(client, lead_auth, body_md="## Flow\n\nZebraword appears here.\n")
    pid = page["id"]
    hits = (await client.get(f"{BASE}/search?q=zebraword", headers=member_auth)).json()["hits"]
    assert [h["path"] for h in hits] == ["product/login"]

    r = await client.post(f"{BASE}/pages/{pid}/archive", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["archived"] is True
    assert r.json()["revision"] == 2
    r = await client.post(f"{BASE}/pages/{pid}/archive", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 2  # already archived: nothing changed

    tree = (await client.get(f"{BASE}/tree", headers=member_auth)).json()["pages"]
    assert "product/login" not in {p["path"] for p in tree}
    hits = (await client.get(f"{BASE}/search?q=zebraword", headers=member_auth)).json()["hits"]
    assert hits == []
    r = await _get(client, member_auth, "product/login")
    assert r.status_code == 200, r.text
    assert r.json()["archived"] is True

    r = await client.post(f"{BASE}/pages/{pid}/unarchive", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["archived"] is False
    assert r.json()["revision"] == 3
    tree = (await client.get(f"{BASE}/tree", headers=member_auth)).json()["pages"]
    assert "product/login" in {p["path"] for p in tree}
    assert await _version_count(pid) == 1  # archive is not a content change


async def test_repo_pages_refuse_every_write(client: AsyncClient, lead_auth, member_auth, synced):
    page = (await _get(client, lead_auth, "tracker/architecture")).json()
    writes = [
        await _save(client, lead_auth, page["id"], revision=page["revision"], body_md="x"),
        await client.post(f"{BASE}/pages/{page['id']}/archive", headers=lead_auth),
        await client.post(f"{BASE}/pages/{page['id']}/unarchive", headers=lead_auth),
    ]
    for r in writes:
        assert r.status_code == 409, r.text
        assert r.json() == {
            "detail": "This page is maintained in the repo. Change it with a pull request.",
            "code": "doc_read_only",
        }
    # Its history is readable by anyone (A6) and authored by the repo (null).
    r = await client.get(f"{BASE}/pages/{page['id']}/versions", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["versions"][0]["author"] is None
    assert r.json()["versions"][0]["source_ref"] == "test"


async def test_member_archive_is_403_for_any_id(client: AsyncClient, lead_auth, member_auth):
    page = await _create(client, lead_auth)
    for pid in (page["id"], MISSING_ID):
        for action in ("archive", "unarchive"):
            r = await client.post(f"{BASE}/pages/{pid}/{action}", headers=member_auth)
            assert r.status_code == 403, r.text
            assert r.json()["code"] == "forbidden"


async def test_the_github_system_user_never_authors_a_version(_truncate):
    async with SessionLocal() as db:
        github = await user_service.github_system_user(db)
        with pytest.raises(ForbiddenError):
            await docs_service.create_page(
                db, actor=github, path="product/bot", title="Bot", body_md="x"
            )
