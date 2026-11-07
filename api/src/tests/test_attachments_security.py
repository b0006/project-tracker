"""SEC-03: attachments are served by sniffed type; only allowlisted raster images render inline.

Covers D-20 (sniff at upload), D-21 (inline allowlist, octet-stream + attachment otherwise, nosniff
and sandbox CSP on every response, old rows re-sniffed at read time) and Pitfall 3 (the download
route ends its transaction before streaming, so writers are not blocked by a slow download).
"""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.db import SessionLocal, get_db, make_engine
from src.core.security import hash_password
from src.main import app
from src.models import Attachment, Base, User
from src.services.attachment_service import (
    INLINE_ALLOWLIST,
    content_disposition,
    sniff_mime,
)

SANDBOX_CSP = "sandbox; default-src 'none'; img-src 'self'"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
    b"<script>alert(document.cookie)</script></svg>"
)
HTML = b"<!doctype html><html><body><script>alert(document.cookie)</script></body></html>"


# --------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (PNG[:16], "image/png"),
        (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00", "image/jpeg"),
        (b"GIF87a\x01\x00", "image/gif"),
        (b"GIF89a\x01\x00", "image/gif"),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"RIFF\x24\x00\x00\x00WAVEfmt ", "application/octet-stream"),
        (SVG[:16], "application/octet-stream"),
        (HTML[:16], "application/octet-stream"),
        (b"%PDF-1.7\n", "application/octet-stream"),
        (b"GIF", "application/octet-stream"),
        (b"", "application/octet-stream"),
    ],
)
def test_sniff_mime(head: bytes, expected: str):
    assert sniff_mime(head) == expected


def test_inline_allowlist_has_no_svg():
    assert frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"}) == INLINE_ALLOWLIST
    assert "image/svg+xml" not in INLINE_ALLOWLIST


def test_content_disposition_fallback_cannot_break_out():
    v = content_disposition("attachment", 'a"b\\c\r\nX-Evil: 1.txt')
    assert "\r" not in v and "\n" not in v
    assert v.startswith('attachment; filename="abcX-Evil: 1.txt"; ')
    assert content_disposition("inline", "отчёт").startswith('inline; filename="file"; ')


# --------------------------------------------------------------------
# Upload -> DB -> download
# --------------------------------------------------------------------


async def _ticket(client: AsyncClient, auth: dict) -> int:
    r = await client.post("/api/v1/tickets", json={"title": "t", "area": "QA"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _upload(
    client: AsyncClient, auth: dict, tid: int, name: str, data: bytes, ctype: str
) -> dict:
    r = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(tid)},
        files={"file": (name, io.BytesIO(data), ctype)},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _stored_mime(aid: int) -> str:
    async with SessionLocal() as db:
        a = await db.get(Attachment, aid)
        assert a is not None
        return a.mime_type


def _assert_opaque_download(r) -> None:
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == SANDBOX_CSP
    assert r.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize(
    ("name", "data", "claimed"),
    [
        ("x.svg", SVG, "image/svg+xml"),
        ("x.html", HTML, "text/html"),
        ("x.png", b"just some text, not an image", "image/png"),
        ("tiny.gif", b"GIF", "image/gif"),
    ],
)
async def test_non_image_bytes_download_as_octet_stream(
    client: AsyncClient, alice_auth, name: str, data: bytes, claimed: str
):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, name, data, claimed)
    assert body["mime_type"] == "application/octet-stream"
    assert await _stored_mime(body["id"]) == "application/octet-stream"

    r = await client.get(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    _assert_opaque_download(r)
    assert r.content == data


async def test_png_bytes_render_inline_whatever_the_name(client: AsyncClient, alice_auth):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, "shot.txt", PNG, "text/html")
    assert body["mime_type"] == "image/png"
    assert await _stored_mime(body["id"]) == "image/png"

    r = await client.get(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-disposition"].startswith('inline; filename="shot.txt"')
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == SANDBOX_CSP
    assert r.content == PNG


async def test_empty_upload_is_rejected(client: AsyncClient, alice_auth):
    tid = await _ticket(client, alice_auth)
    r = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(tid)},
        files={"file": ("empty.png", io.BytesIO(b""), "image/png")},
        headers=alice_auth,
    )
    assert r.status_code == 400


async def test_unicode_filename_uses_rfc5987(client: AsyncClient, alice_auth):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, "отчёт.pdf", b"%PDF-1.7\n", "application/pdf")
    assert body["filename"] == "отчёт.pdf"
    r = await client.get(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    _assert_opaque_download(r)
    cd = r.headers["content-disposition"]
    assert "filename*=UTF-8''%D0%BE%D1%82%D1%87%D1%91%D1%82.pdf" in cd
    assert 'filename=".pdf"' in cd


async def test_old_rows_with_lying_mime_are_resniffed(client: AsyncClient, alice_auth):
    """Rows stored before D-20 carry the client's claim; reads must never trust the column."""
    tid = await _ticket(client, alice_auth)
    svg = await _upload(client, alice_auth, tid, "a.svg", SVG, "image/svg+xml")
    png = await _upload(client, alice_auth, tid, "b.png", PNG, "image/png")
    txt = await _upload(client, alice_auth, tid, "c.txt", b"plain", "text/plain")
    async with SessionLocal() as db:
        await db.execute(
            update(Attachment).where(Attachment.id == svg["id"]).values(mime_type="image/svg+xml")
        )
        await db.execute(
            update(Attachment).where(Attachment.id == png["id"]).values(mime_type="text/html")
        )
        await db.execute(
            update(Attachment).where(Attachment.id == txt["id"]).values(mime_type="image/png")
        )
        await db.commit()

    lst = await client.get(f"/api/v1/tickets/{tid}/attachments", headers=alice_auth)
    assert lst.status_code == 200
    rows = lst.json()
    # Ordering backstop: the sanitised type does not change list order (upload order).
    assert [a["id"] for a in rows] == [svg["id"], png["id"], txt["id"]]
    assert [a["mime_type"] for a in rows] == [
        "application/octet-stream",
        "image/png",
        "application/octet-stream",
    ]

    r = await client.get(f"/api/v1/attachments/{svg['id']}", headers=alice_auth)
    _assert_opaque_download(r)
    r = await client.get(f"/api/v1/attachments/{txt['id']}", headers=alice_auth)
    _assert_opaque_download(r)
    r = await client.get(f"/api/v1/attachments/{png['id']}", headers=alice_auth)
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-disposition"].startswith("inline;")


# ── WR-05: the file and the row live and die together ───────────────────────


def _boom(*_a, **_k):
    raise RuntimeError("simulated failure before commit")


async def test_failed_delete_keeps_the_file(client: AsyncClient, alice_auth, monkeypatch):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, "p.png", PNG, "image/png")
    async with SessionLocal() as db:
        stored = Path((await db.get(Attachment, body["id"])).stored_path)
    monkeypatch.setattr("src.api.v1.attachments.log_event", _boom)

    with pytest.raises(RuntimeError, match="simulated"):
        await client.delete(f"/api/v1/attachments/{body['id']}", headers=alice_auth)

    # The transaction rolled back: the row survives, and so must its file (no permanent 410).
    assert stored.exists()
    monkeypatch.undo()
    r = await client.get(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    assert r.status_code == 200


async def test_successful_delete_removes_the_file(client: AsyncClient, alice_auth):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, "p.png", PNG, "image/png")
    async with SessionLocal() as db:
        stored = Path((await db.get(Attachment, body["id"])).stored_path)
    r = await client.delete(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    assert r.status_code == 204
    assert not stored.exists()


async def test_failed_upload_leaves_no_orphan_file(client: AsyncClient, alice_auth, monkeypatch):
    from src.core.config import settings

    tid = await _ticket(client, alice_auth)
    folder = Path(settings.ATTACHMENTS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    before = set(folder.iterdir())
    monkeypatch.setattr("src.api.v1.attachments.log_event", _boom)

    with pytest.raises(RuntimeError, match="simulated"):
        await client.post(
            "/api/v1/attachments",
            data={"ticket_id": str(tid)},
            files={"file": ("p.png", io.BytesIO(PNG), "image/png")},
            headers=alice_auth,
        )

    assert set(folder.iterdir()) == before


async def test_ticket_and_comment_of_different_tickets_is_400(client: AsyncClient, alice_auth):
    from src.core.config import settings

    t1 = await _ticket(client, alice_auth)
    t2 = await _ticket(client, alice_auth)
    c = await client.post(
        f"/api/v1/tickets/{t2}/comments", json={"body_md": "on t2"}, headers=alice_auth
    )
    assert c.status_code == 201, c.text
    folder = Path(settings.ATTACHMENTS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    before = set(folder.iterdir())

    r = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(t1), "comment_id": str(c.json()["id"])},
        files={"file": ("n.txt", io.BytesIO(b"note"), "text/plain")},
        headers=alice_auth,
    )
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "bad_request"
    assert set(folder.iterdir()) == before
    for tid in (t1, t2):
        lst = await client.get(f"/api/v1/tickets/{tid}/attachments", headers=alice_auth)
        assert lst.json() == []

    # The matching pair is fine.
    ok = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(t2), "comment_id": str(c.json()["id"])},
        files={"file": ("n.txt", io.BytesIO(b"note"), "text/plain")},
        headers=alice_auth,
    )
    assert ok.status_code == 201, ok.text


async def test_missing_file_still_gone(client: AsyncClient, alice_auth):
    tid = await _ticket(client, alice_auth)
    body = await _upload(client, alice_auth, tid, "p.png", PNG, "image/png")
    async with SessionLocal() as db:
        a = await db.get(Attachment, body["id"])
        Path(a.stored_path).unlink()
    lst = await client.get(f"/api/v1/tickets/{tid}/attachments", headers=alice_auth)
    assert lst.json()[0]["mime_type"] == "application/octet-stream"
    r = await client.get(f"/api/v1/attachments/{body['id']}", headers=alice_auth)
    assert r.status_code == 410


# --------------------------------------------------------------------
# Concurrency (Pitfall 3)
# --------------------------------------------------------------------


@pytest.fixture
async def file_db(tmp_path):
    """A file-backed DB with the app's real pool, so two requests hold separate connections.

    The suite's shared in-memory DB runs on one StaticPool connection and cannot show lock
    contention, so this test overrides `get_db` for its own duration.
    """
    eng = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'concurrency.db'}")
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)

    async def _get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    try:
        async with factory() as db:
            db.add(
                User(
                    username="dora",
                    name="Dora",
                    password_hash=hash_password("pw-12345678"),
                    is_active=True,
                )
            )
            await db.commit()
        yield factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        await eng.dispose()


async def test_ticket_write_completes_while_download_streams(file_db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/login", json={"username": "dora", "password": "pw-12345678"}
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        tid = await _ticket(client, auth)
        att = await _upload(client, auth, tid, "big.png", PNG + b"\x00" * 300_000, "image/png")

        # httpx's ASGITransport buffers the whole response before returning, so it cannot hold
        # a download open. Drive the ASGI app directly and park it inside the first body chunk:
        # from the server's point of view the file is mid-transfer to a slow client.
        first_chunk = asyncio.Event()
        release = asyncio.Event()
        received: list[dict] = []
        sent_request = False

        async def receive():
            nonlocal sent_request
            if not sent_request:
                sent_request = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await release.wait()
            await asyncio.sleep(3600)  # never disconnect; cancelled when the response finishes
            return {"type": "http.disconnect"}

        async def send(message):
            received.append(message)
            if message["type"] == "http.response.body" and not first_chunk.is_set():
                first_chunk.set()
                await release.wait()

        path = f"/api/v1/attachments/{att['id']}"
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": [(b"host", b"test"), (b"authorization", f"Bearer {token}".encode())],
            "client": ("127.0.0.1", 50000),
            "server": ("test", 80),
        }
        download = asyncio.create_task(app(scope, receive, send))
        try:
            await asyncio.wait_for(first_chunk.wait(), timeout=5)
            # The write lock must be free now; with the transaction still open this PATCH would
            # wait busy_timeout (5 s) and then fail with "database is locked".
            r = await asyncio.wait_for(
                client.patch(f"/api/v1/tickets/{tid}", json={"title": "renamed"}, headers=auth),
                timeout=4,
            )
            assert r.status_code == 200, r.text
            assert r.json()["title"] == "renamed"
        finally:
            release.set()
            await asyncio.wait_for(download, timeout=10)

        start = next(m for m in received if m["type"] == "http.response.start")
        assert start["status"] == 200
        body = b"".join(m.get("body", b"") for m in received if m["type"] == "http.response.body")
        assert len(body) == att["size_bytes"]
