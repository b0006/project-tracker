"""Static guard on the SPA Content-Security-Policy in ui/nginx.conf (SEC-04, D-23, D-24).

The header must sit in exactly `location /` and `location /assets/` (nginx `add_header` does not
inherit into a location that sets its own headers), never at server level or on the proxied
`/api/` and `/mcp` locations (attachment downloads carry their own sandbox CSP). Either header
name is accepted, so the post-bake enforcement flip is a one-word rename on two lines.
"""

from __future__ import annotations

import re
from pathlib import Path

NGINX_CONF = Path(__file__).resolve().parents[3] / "ui" / "nginx.conf"

EXPECTED_CSP = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'none'; form-action 'self'; "
    "report-uri /api/v1/csp-report"
)
# Enforced since the 2026-11-07 production bake (D-24); Report-Only is no longer accepted.
CSP_NAMES = {"Content-Security-Policy"}

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|[{};]|[^\s{};"\']+')


def _strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        in_quote: str | None = None
        for i, ch in enumerate(line):
            if in_quote:
                if ch == in_quote:
                    in_quote = None
            elif ch in "\"'":
                in_quote = ch
            elif ch == "#":
                line = line[:i]
                break
        out.append(line)
    return "\n".join(out)


def _unquote(tok: str) -> str:
    return tok[1:-1] if tok[:1] in "\"'" and tok[-1:] == tok[:1] else tok


def _add_headers() -> list[tuple[tuple[str, ...], str, str]]:
    """Every add_header as (enclosing block path, header name, value)."""
    tokens = _TOKEN.findall(_strip_comments(NGINX_CONF.read_text()))
    stack: list[str] = []
    stmt: list[str] = []
    found: list[tuple[tuple[str, ...], str, str]] = []
    for tok in tokens:
        if tok == "{":
            stack.append(" ".join(stmt))
            stmt = []
        elif tok == "}":
            stack.pop()
            stmt = []
        elif tok == ";":
            if stmt and stmt[0] == "add_header":
                found.append((tuple(stack), _unquote(stmt[1]), _unquote(stmt[2])))
            stmt = []
        else:
            stmt.append(tok)
    assert not stack, "unbalanced braces in nginx.conf"
    return found


def _csp_headers() -> list[tuple[tuple[str, ...], str, str]]:
    return [h for h in _add_headers() if h[1] in CSP_NAMES]


def test_one_header_name_in_exactly_the_two_spa_locations():
    csp = _csp_headers()
    names = {name for _, name, _ in csp}
    assert len(names) == 1, f"mixed CSP header names: {names}"
    blocks = sorted(path for path, _, _ in csp)
    assert blocks == [("server", "location /"), ("server", "location /assets/")]


def test_value_is_the_research_final_policy():
    for _, _, value in _csp_headers():
        assert value == EXPECTED_CSP
        assert "'unsafe-eval'" not in value


def test_cloudflare_beacon_is_not_allowed():
    # 5.1 UAT #6: the RUM beacon reports PerformanceNavigationTiming.name, which keeps the
    # URL fragment (/signin/link#<token>), so no third-party script host may load.
    for _, _, value in _csp_headers():
        assert "cloudflareinsights" not in value
        script_src = next(d for d in value.split(";") if d.strip().startswith("script-src"))
        assert script_src.split() == ["script-src", "'self'"]


def test_absent_from_server_level_api_and_mcp():
    for path, name, _ in _add_headers():
        if name in CSP_NAMES:
            assert path != ("server",), "CSP at server level would reach /api/ responses"
            assert not any("/api/" in p or "mcp" in p for p in path)


def test_existing_security_headers_are_kept():
    by_block: dict[tuple[str, ...], dict[str, str]] = {}
    for path, name, value in _add_headers():
        by_block.setdefault(path, {})[name] = value
    for block in [("server",), ("server", "location /"), ("server", "location /assets/")]:
        headers = by_block[block]
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Referrer-Policy"] == "no-referrer"


def test_spa_shell_is_never_transformed_by_the_edge():
    # Cloudflare injects nothing (no Web Analytics beacon, which would report the URL fragment of
    # /signin/link#<token>) into a response with `Cache-Control: no-transform` (5.1 UAT #6).
    by_block: dict[tuple[str, ...], dict[str, str]] = {}
    for path, name, value in _add_headers():
        by_block.setdefault(path, {})[name] = value
    directives = {d.strip() for d in by_block[("server", "location /")]["Cache-Control"].split(",")}
    assert directives == {"no-store", "no-transform"}
