"""The D-19 leak sweep (05-13): a lead-only page leaves no trace for a member on any read path.

One lead page (`lead/teamlead-memo`, Cyrillic title, the unique word `zebracorn` under
`## Секрет`, the spec label `spec:secret-plan`, a lead comment, a ticket linking to its section)
is read through every REST route and MCP tool that can reach a doc page. For a member each one
answers like a page that does not exist: the same 404 `not_found` body as a never-created path or
id, no list row, no search hit, `exists: false` with no title, no spec row. Writes on its id are
403 `forbidden` (authorization before existence, D-07). The lead sees it everywhere.

The tests go through the real REST client and the MCP tool functions, so a new read path that
skips `docs_service.visible_clause` shows up here.
"""

from __future__ import annotations

import pytest

from src import mcp_server as m
from src.core.db import SessionLocal
from src.mcp_server.serializers import UNTRUSTED_CLOSE, UNTRUSTED_OPEN
from src.models import User
from src.services import docs_service

PATH = "lead/teamlead-memo"
TITLE = "Памятка тимлида"
LABEL = "spec:secret-plan"
WORD = "zebracorn"
ANCHOR = "секрет"
HEADING = "Секрет"
INTRO = "Общие заметки."
SECRET_LINE = "План пока закрыт:"
BODY = f"# {TITLE}\n\n{INTRO}\n\n## {HEADING}\n\n{SECRET_LINE} {WORD}.\n"
MISSING_PATH = "lead/never-created"
MISSING_ID = 987_654
API = "/api/v1"


@pytest.fixture
def as_user(monkeypatch):
    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


def _unwrap(text: str) -> str:
    assert text.startswith(UNTRUSTED_OPEN) and text.endswith(UNTRUSTED_CLOSE), text[:80]
    return text[len(UNTRUSTED_OPEN) : -len(UNTRUSTED_CLOSE)]


@pytest.fixture
async def secret(client, lead, login) -> dict:
    """The lead page, its comment and a ticket whose description links its section."""
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = await docs_service.create_page(
            db, actor=actor, path=PATH, title=TITLE, body_md=BODY, spec_labels=[LABEL],
            visibility="lead",
        )  # fmt: skip
        comment = await docs_service.add_comment(
            db, actor=actor, page_id=page.id, body_md="Только для лида."
        )
        await db.commit()
        page_id = page.id
        comment_id = comment.comment.id
    auth = await login(client, lead.username)
    r = await client.post(
        f"{API}/tickets",
        headers=auth,
        json={
            "title": "Docs linked",
            "area": "DOCS",
            "type": "TASK",
            "body_md": f"See /docs/{PATH}#{ANCHOR} before you start.",
        },
    )
    assert r.status_code == 201, r.text
    return {"page_id": page_id, "comment_id": comment_id, "ticket": r.json()["key"]}


async def _get(client, auth, url: str):
    return await client.get(f"{API}{url}", headers=auth)


def _assert_missing(hidden, missing) -> None:
    """The hidden page answers exactly like one that was never created."""
    assert hidden.status_code == 404, hidden.text
    assert missing.status_code == 404, missing.text
    assert hidden.json() == missing.json()
    assert hidden.json()["code"] == "not_found"


async def test_member_sees_no_trace_of_a_lead_page(client, secret, lead, member, login, as_user):
    auth = await login(client, member.username)
    pid, cid = secret["page_id"], secret["comment_id"]

    # ── REST reads ──
    tree = (await _get(client, auth, "/docs/tree")).json()["pages"]
    assert PATH not in {p["path"] for p in tree}
    _assert_missing(
        await _get(client, auth, f"/docs/pages/by-path/{PATH}"),
        await _get(client, auth, f"/docs/pages/by-path/{MISSING_PATH}"),
    )
    for suffix in ("/versions", "/versions/1", "/comments", "/linked-from"):
        _assert_missing(
            await _get(client, auth, f"/docs/pages/{pid}{suffix}"),
            await _get(client, auth, f"/docs/pages/{MISSING_ID}{suffix}"),
        )
    comment = {"body_md": "Можно посмотреть?"}
    _assert_missing(
        await client.post(f"{API}/docs/pages/{pid}/comments", headers=auth, json=comment),
        await client.post(f"{API}/docs/pages/{MISSING_ID}/comments", headers=auth, json=comment),
    )
    _assert_missing(
        await client.patch(f"{API}/docs/comments/{cid}", headers=auth, json=comment),
        await client.patch(f"{API}/docs/comments/{MISSING_ID}", headers=auth, json=comment),
    )
    _assert_missing(
        await client.delete(f"{API}/docs/comments/{cid}", headers=auth),
        await client.delete(f"{API}/docs/comments/{MISSING_ID}", headers=auth),
    )
    search = await _get(client, auth, "/docs/search?q=zebracorn")
    assert search.status_code == 200 and search.json()["hits"] == []
    ticket = (await _get(client, auth, f"/tickets/{secret['ticket']}")).json()
    assert ticket["doc_links"] == [
        {
            "path": PATH,
            "anchor": ANCHOR,
            "page_title": None,
            "section_heading": None,
            "exists": False,
        }
    ]
    specs = (await _get(client, auth, "/specs/progress")).json()["items"]
    assert LABEL not in {row["label"] for row in specs}
    assert all(d["path"] != PATH for row in specs for d in row["docs"])

    # ── REST writes on its id: 403 before any lookup (D-07), like any other id ──
    for url, body in (
        (f"/docs/pages/{pid}", {"revision": 1, "title": "x"}),
        (f"/docs/pages/{MISSING_ID}", {"revision": 1, "title": "x"}),
    ):
        r = await client.put(f"{API}{url}", headers=auth, json=body)
        assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    for target in (pid, MISSING_ID):
        for action in ("archive", "unarchive"):
            r = await client.post(f"{API}/docs/pages/{target}/{action}", headers=auth)
            assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text

    # ── MCP reads ──
    as_user(member)
    assert PATH not in {r["path"] for r in await m.list_docs()}
    with pytest.raises(m.ToolError) as hidden:
        await m.get_doc(PATH)
    with pytest.raises(m.ToolError) as missing:
        await m.get_doc(MISSING_PATH)
    assert str(hidden.value) == str(missing.value)
    assert "(code: not_found)" in str(hidden.value)
    with pytest.raises(m.ToolError) as hidden_section:
        await m.get_doc(PATH, section=ANCHOR)
    assert str(hidden_section.value) == str(missing.value)
    assert await m.search("zebracorn", scope="docs") == []
    assert await m.search(WORD, scope="all") == []
    assert (await m.get_conventions("zebracorn"))["suggestions"] == []
    mcp_specs = (await m.spec_progress())["items"]
    assert LABEL not in {row["label"] for row in mcp_specs}
    links = (await m.get_ticket(secret["ticket"]))["doc_links"]
    assert [(link["path"], link["exists"]) for link in links] == [(PATH, False)]
    assert links[0]["page_title"] is None and links[0]["section_heading"] is None

    # Nothing the member read anywhere names the page or its secret.
    seen = repr((tree, specs, ticket, mcp_specs, links, await m.list_docs()))
    assert TITLE not in seen and WORD not in seen and LABEL not in seen


async def test_lead_sees_the_lead_page_everywhere(client, secret, lead, login, as_user):
    auth = await login(client, lead.username)
    pid = secret["page_id"]

    # ── REST ──
    tree = (await _get(client, auth, "/docs/tree")).json()["pages"]
    row = next(p for p in tree if p["path"] == PATH)
    assert row["visibility"] == "lead" and row["title"] == TITLE
    page = await _get(client, auth, f"/docs/pages/by-path/{PATH}")
    assert page.status_code == 200 and page.json()["title"] == TITLE
    for suffix in ("/versions", "/versions/1", "/comments", "/linked-from"):
        r = await _get(client, auth, f"/docs/pages/{pid}{suffix}")
        assert r.status_code == 200, (suffix, r.text)
    comments = (await _get(client, auth, f"/docs/pages/{pid}/comments")).json()["items"]
    assert [c["body_md"] for c in comments] == ["Только для лида."]
    linked = (await _get(client, auth, f"/docs/pages/{pid}/linked-from")).json()["items"]
    assert [t["key"] for t in linked] == [secret["ticket"]]
    hits = (await _get(client, auth, "/docs/search?q=zebracorn")).json()["hits"]
    assert [(h["path"], h["anchor"]) for h in hits] == [(PATH, ANCHOR)]
    ticket = (await _get(client, auth, f"/tickets/{secret['ticket']}")).json()
    assert ticket["doc_links"] == [
        {
            "path": PATH,
            "anchor": ANCHOR,
            "page_title": TITLE,
            "section_heading": HEADING,
            "exists": True,
        }
    ]
    specs = (await _get(client, auth, "/specs/progress")).json()["items"]
    assert {"label": LABEL, "closed": 0, "total": 0, "docs": [
        {"path": PATH, "title": TITLE, "kind": "page", "status": None}
    ]} in specs  # fmt: skip

    # ── MCP ──
    as_user(lead)
    assert PATH in {r["path"] for r in await m.list_docs()}
    out = await m.get_doc(PATH, section=ANCHOR)
    assert WORD in _unwrap(out["section"]["text"])
    assert {r["path"] for r in await m.search("zebracorn", scope="docs")} == {PATH}
    assert PATH in {s["path"] for s in (await m.get_conventions("zebracorn"))["suggestions"]}
    mcp_row = next(r for r in (await m.spec_progress())["items"] if r["label"] == LABEL)
    assert [(d["path"], _unwrap(d["title"])) for d in mcp_row["docs"]] == [(PATH, TITLE)]
    links = (await m.get_ticket(secret["ticket"]))["doc_links"]
    assert [(link["path"], link["exists"]) for link in links] == [(PATH, True)]
    assert _unwrap(links[0]["page_title"]) == TITLE


async def test_lead_only_history_stays_hidden_after_the_page_becomes_team(
    client, lead, member, login
):
    """CR-01: a lead writes a secret on a lead-only page, removes it and switches the page to
    `team`. Members now see the page, but never the versions saved while it was lead-only: the
    list leaves them out (title and change note too) and reading one is the same 404 as a
    version that does not exist. The same holds for the comments written while the page was
    lead-only (R2 WR-05): members never list them, and editing or deleting one is the same 404 as
    a comment that does not exist; comments written after the switch are visible to everyone."""
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = await docs_service.create_page(
            db, actor=actor, path=PATH, title=TITLE, body_md=BODY, visibility="lead",
            change_note="secret draft",
        )  # fmt: skip
        secret_comment = await docs_service.add_comment(
            db, actor=actor, page_id=page.id, body_md="Written while lead-only."
        )
        saved = await docs_service.save_page(
            db, actor=actor, page_id=page.id, revision=page.revision,
            title="Team memo", body_md="# Team memo\n\nNothing secret.\n", visibility="team",
            change_note="published",
        )  # fmt: skip
        assert saved.changed
        public_comment = await docs_service.add_comment(
            db, actor=actor, page_id=page.id, body_md="Written after the switch."
        )
        await db.commit()
        pid = page.id
        secret_cid, public_cid = secret_comment.comment.id, public_comment.comment.id
        assert secret_comment.comment.lead_only and not public_comment.comment.lead_only

    member_auth = await login(client, member.username)
    page_r = await _get(client, member_auth, f"/docs/pages/by-path/{PATH}")
    assert page_r.status_code == 200 and page_r.json()["version"] == 2
    listed = await _get(client, member_auth, f"/docs/pages/{pid}/versions")
    assert listed.status_code == 200, listed.text
    rows = listed.json()["versions"]
    assert [(v["version"], v["visibility"]) for v in rows] == [(2, "team")]
    _assert_missing(
        await _get(client, member_auth, f"/docs/pages/{pid}/versions/1"),
        await _get(client, member_auth, f"/docs/pages/{pid}/versions/99"),
    )
    assert (await _get(client, member_auth, f"/docs/pages/{pid}/versions/2")).status_code == 200
    seen = repr((page_r.json(), listed.json()))
    assert WORD not in seen and TITLE not in seen and "secret draft" not in seen
    comments = (await _get(client, member_auth, f"/docs/pages/{pid}/comments")).json()["items"]
    assert [c["body_md"] for c in comments] == ["Written after the switch."]
    edit = {"body_md": "Seen?"}
    _assert_missing(
        await client.patch(f"{API}/docs/comments/{secret_cid}", headers=member_auth, json=edit),
        await client.patch(f"{API}/docs/comments/{MISSING_ID}", headers=member_auth, json=edit),
    )
    _assert_missing(
        await client.delete(f"{API}/docs/comments/{secret_cid}", headers=member_auth),
        await client.delete(f"{API}/docs/comments/{MISSING_ID}", headers=member_auth),
    )
    # The comment the member may see answers as usual (403: not the author, not a lead).
    r = await client.delete(f"{API}/docs/comments/{public_cid}", headers=member_auth)
    assert r.status_code == 403, r.text

    lead_auth = await login(client, lead.username)
    all_rows = (await _get(client, lead_auth, f"/docs/pages/{pid}/versions")).json()["versions"]
    assert [(v["version"], v["visibility"]) for v in all_rows] == [(2, "team"), (1, "lead")]
    old = await _get(client, lead_auth, f"/docs/pages/{pid}/versions/1")
    assert old.status_code == 200 and WORD in old.json()["body_md"]
    # Leads keep every comment.
    lead_comments = (await _get(client, lead_auth, f"/docs/pages/{pid}/comments")).json()["items"]
    assert [c["body_md"] for c in lead_comments] == [
        "Written while lead-only.",
        "Written after the switch.",
    ]


# ── Phase 11: the generated page is team-visible everywhere and writable nowhere ─────────────

GENERATED_PATH = "generated/db-schema"
GENERATED_TITLE = "Database schema (planktonic)"
GENERATED_WORD = "zebradiagram"
GENERATED_BODY = f"# {GENERATED_TITLE}\n\n## Diagram\n\nThe {GENERATED_WORD} lives here.\n"


@pytest.fixture
async def generated(client, member, login) -> dict:
    """The generated page (written by its one writer) and a member's ticket linking to it."""
    from datetime import UTC, datetime

    async with SessionLocal() as db:
        await docs_service.write_generated_page(
            db,
            path=GENERATED_PATH,
            title=GENERATED_TITLE,
            body_md=GENERATED_BODY,
            source_ref="0123456789abcdef0123456789abcdef01234567",
            now=datetime(2026, 11, 14, tzinfo=UTC),
        )
        await db.commit()
        view = await docs_service.get_page(
            db, actor=await db.get(User, member.id), path=GENERATED_PATH
        )
        page_id = view.page.id
    auth = await login(client, member.username)
    r = await client.post(
        f"{API}/tickets",
        headers=auth,
        json={
            "title": "Schema question",
            "area": "BACKEND",
            "type": "TASK",
            "body_md": f"See /docs/{GENERATED_PATH}#diagram first.",
        },
    )
    assert r.status_code == 201, r.text
    return {"page_id": page_id, "ticket": r.json()["key"], "auth": auth}


async def test_generated_page_is_team_visible_and_read_only_everywhere(
    client, generated, lead, member, login, as_user
):
    auth, pid = generated["auth"], generated["page_id"]

    # ── REST reads, as a member ──
    tree = (await _get(client, auth, "/docs/tree")).json()["pages"]
    assert next(p for p in tree if p["path"] == GENERATED_PATH)["source"] == "generated"
    page = await _get(client, auth, f"/docs/pages/by-path/{GENERATED_PATH}")
    assert page.status_code == 200, page.text
    assert page.json()["source"] == "generated" and page.json()["visibility"] == "team"
    for suffix in ("/versions", "/versions/1", "/comments", "/linked-from"):
        r = await _get(client, auth, f"/docs/pages/{pid}{suffix}")
        assert r.status_code == 200, (suffix, r.text)
    hits = (await _get(client, auth, f"/docs/search?q={GENERATED_WORD}")).json()["hits"]
    assert [(h["path"], h["anchor"]) for h in hits] == [(GENERATED_PATH, "diagram")]
    r = await client.post(
        f"{API}/docs/pages/{pid}/comments", headers=auth, json={"body_md": "Looks right."}
    )
    assert r.status_code == 201, r.text
    comments = (await _get(client, auth, f"/docs/pages/{pid}/comments")).json()["items"]
    assert [c["body_md"] for c in comments] == ["Looks right."]
    linked = (await _get(client, auth, f"/docs/pages/{pid}/linked-from")).json()["items"]
    assert [t["key"] for t in linked] == [generated["ticket"]]
    ticket = (await _get(client, auth, f"/tickets/{generated['ticket']}")).json()
    assert ticket["doc_links"] == [
        {
            "path": GENERATED_PATH,
            "anchor": "diagram",
            "page_title": GENERATED_TITLE,
            "section_heading": "Diagram",
            "exists": True,
        }
    ]

    # ── MCP reads, as a member ──
    as_user(member)
    assert GENERATED_PATH in {r["path"] for r in await m.list_docs()}
    out = await m.get_doc(GENERATED_PATH, section="diagram")
    assert GENERATED_WORD in _unwrap(out["section"]["text"])
    assert out["author"] == "Generator" and out["source"] == "generated"
    assert {r["path"] for r in await m.search(GENERATED_WORD, scope="docs")} == {GENERATED_PATH}

    # ── Writes: a member is 403 before any read-only answer, a lead 409 ──
    lead_auth = await login(client, lead.username)
    put = {"revision": 1, "body_md": "x"}
    r = await client.put(f"{API}/docs/pages/{pid}", headers=auth, json=put)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden"), r.text
    r = await client.put(f"{API}/docs/pages/{pid}", headers=lead_auth, json=put)
    assert (r.status_code, r.json()["code"]) == (409, "doc_read_only"), r.text
    for action in ("archive", "unarchive"):
        r = await client.post(f"{API}/docs/pages/{pid}/{action}", headers=auth)
        assert (r.status_code, r.json()["code"]) == (403, "forbidden"), r.text
        r = await client.post(f"{API}/docs/pages/{pid}/{action}", headers=lead_auth)
        assert (r.status_code, r.json()["code"]) == (409, "doc_read_only"), r.text
    for who in (member, lead):
        as_user(who)
        code = "forbidden" if who is member else "doc_read_only"
        with pytest.raises(m.ToolError, match=rf"\(code: {code}\)"):
            await m.save_doc(GENERATED_PATH, body_md="x", revision=1, confirm=True)
    page = await _get(client, auth, f"/docs/pages/by-path/{GENERATED_PATH}")
    assert (page.json()["version"], page.json()["revision"]) == (1, 1)
