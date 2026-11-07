"""Write the app's OpenAPI schema for the UI codegen: `python -m src.export_openapi <out>`.

The committed `api/openapi.json` is the contract the UI's generated RTK Query client is built
from (D-32/D-33). CI re-runs this export plus the codegen and fails on any diff, so the output
must be deterministic: sorted keys, fixed indent, trailing newline.

Paths are rewritten without the `/api/v1` prefix and `servers` is set to `/api/v1`, because the
UI's `rtkApi.baseUrl` already ends in `/api/v1` (otherwise every generated URL would be
`/api/v1/api/v1/...`). Anything outside `/api/v1` (none today; MCP is a mount) is dropped.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from .main import app

PREFIX = "/api/v1"


def build_schema() -> dict:
    # A copy: `app.openapi()` is cached, and rewriting its paths in place would leave every later
    # call (a second export in one process, tests) with no paths at all.
    schema = copy.deepcopy(app.openapi())
    paths: dict = {}
    for path, item in schema.get("paths", {}).items():
        if path == PREFIX or path.startswith(PREFIX + "/"):
            paths[path[len(PREFIX) :] or "/"] = item
    schema["paths"] = paths
    schema["servers"] = [{"url": PREFIX}]
    return schema


def render(schema: dict) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m src.export_openapi <out.json>", file=sys.stderr)
        return 2
    Path(argv[0]).write_text(render(build_schema()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
