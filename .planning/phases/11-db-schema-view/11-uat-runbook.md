# Phase 11 UAT runbook: the DB schema view

The browser-only checks of Phase 11 (DBV-01, DBV-05, DBV-06), done by the lead once, at the end of
the phase. jsdom cannot draw mermaid, so the diagrams, the narrow screen, dark mode, the fallbacks
and the `/github` line are checked here by hand. The verifier copies the six checks below into
`11-UAT.md` (same numbering) and records the results there.

The scripted half runs first and needs no browser and no network:

```bash
bash .planning/phases/11-db-schema-view/11-uat-smoke.sh   # last line: uat smoke: ok
```

It migrates a fresh SQLite file in a `mktemp -d` folder, runs `db-schema-preview --file` and
`db-schema-refresh --file` with the fixture schema, checks the `generated/db-schema` page in the
database, and removes the folder.

## Runbook

Everything below runs on your own machine against a throwaway UAT database. It never touches
production, the live API or your usual dev database. Nothing here needs a token value: the
commands only name keys.

### Step A: One environment for every terminal

Run this in each of the three terminals before starting anything (from the repo root):

```bash
export UAT_DIR="$HOME/ulbi-uat"            # any folder outside the repo; delete it after the UAT
mkdir -p "$UAT_DIR"
export DATABASE_URL="sqlite+aiosqlite:///$UAT_DIR/uat.db"
export ATTACHMENTS_DIR="$UAT_DIR/attachments"
export ENVIRONMENT=development
export GITHUB_TOKEN= TELEGRAM_BOT_TOKEN= RESEND_API_KEY=   # empty: no GitHub token, no bot, no mail
export DB_SCHEMA_REPO=                     # empty: the worker never reads GitHub (checks 1-3, 6)
```

`JWT_SECRET` comes from your usual dev `.env` (README "Quick start"); the exports above override
the database, the attachments folder and the keys that would reach a network.

### Step B: Start the stack

```bash
(cd api && .venv/bin/alembic upgrade head)
(cd api && .venv/bin/uvicorn src.main:app --reload --port 8100)     # terminal 1
(cd api && .venv/bin/python -m src.worker)                          # terminal 2
npm --prefix ui run dev                                           # terminal 3: http://localhost:5173
```

### Step C: A local lead and a local member

```bash
(cd api && .venv/bin/python -m src.cli create-user --username uat-lead --name "UAT Lead" --role lead)
(cd api && .venv/bin/python -m src.cli create-user --username uat-member --name "UAT Member" --role member)
```

Each prints a one-time temporary password. Sign in at `http://localhost:5173/login` with it and
set your own password on the forced-change screen (once per account; use a second browser profile
or a private window for the member).

### Step D: Load the generated page from the fixture

```bash
(cd api && .venv/bin/python -m src.cli db-schema-refresh --file src/tests/fixtures/prisma/planktonic_sample.prisma)
# db-schema-refresh: updated from planktonic_sample.prisma
```

The page is now at `http://localhost:5173/docs/generated/db-schema`. No network call is made.

### Step E: The draft-style team page `product/db-schema`

As the lead, open Docs → New page (`/docs/_new`), path `product/db-schema`, title
`DB schema (draft)`, and paste this short self-written diagram (never the lead's real draft
file):

````markdown
Черновик схемы для обсуждения.

```mermaid
erDiagram
  User {
    int id PK
    string email "почта"
  }
  Channel {
    int id PK
    string name "название канала"
  }
  Message {
    int id PK
    int authorId FK "автор"
    int replyToId FK "ответ на"
  }
  User ||--o{ Message : "пишет"
  Message |o--o{ Message : "ответ на"
  User }o--o{ Channel : "состоит в"
```
````

It has Cyrillic labels, a self relation (`Message` to `Message`) and a many-to-many (`}o--o{`).

## Checks

### 1. The generated page at 320 px and desktop, light and dark
Open `/docs/generated/db-schema` (loaded from the fixture) as a member and as the lead, at 320 px and at desktop width, in light and dark mode.
expected: The header names the source and commit; the ER diagram draws legibly in both themes and scrolls sideways only inside its own box; the page never scrolls sideways; the tables scroll in their boxes; the `Generated` tag shows; the lead sees History but no Edit or More; a member can comment; `Show source` reveals the mermaid text

### 2. The draft-style team page and mermaid in comments and tickets
As the lead, create `product/db-schema` with a short self-written erDiagram (Cyrillic labels, a self relation, a many-to-many), then comment on it with a small flowchart fence, and put a mermaid fence in a ticket description and in a comment.
expected: All four diagrams draw; the editor preview re-renders calmly while typing; comments and versions on the team page work as before (DBV-05)

### 3. The fallbacks and the XSS probes
In a ticket comment, post a broken fence (`erDiagram` with an unclosed brace), a fence over 50,000 characters, and fences carrying `%%{init: {"securityLevel": "loose"}}%%`, a label with `<img src=x onerror=alert(1)>` and a `click` line; keep DevTools Console and Network open.
expected: The broken one shows the code plus `Diagram could not be rendered.`; the big one shows `This diagram is too large to draw.` without loading mermaid; no alert, no injected element, no CSP violation in the console; the network tab shows the mermaid chunks only on pages with a fence and no request with `elk` in its name

### 4. The `/github` DB schema line and Resync schema
With the local worker running and `DB_SCHEMA_REPO` at its default, open `/github` as the lead at 320 px and desktop; read the DB schema line, then press `Resync schema` twice quickly.
expected: The line shows the last result from the fixture load; one press queues a check (`checking for changes…`, button disabled), the second does nothing extra; within a poll the line shows the outcome (with no network on a dev box this may be `GitHub could not be reached`, and the page keeps its fixture version); the Scheduled jobs card lists `DB schema page`; everything wraps at 320 px

### 5. One real anonymous check against planktonic (only with the lead's yes)
Only with the lead's explicit yes (one public, anonymous read of api.github.com): run `.venv/bin/python -m src.cli db-schema-refresh` from `api/` on the local dev DB.
expected: It prints `updated` with planktonic's current commit; `/docs/generated/db-schema` now shows the empty state `No models yet in apps/api/prisma/schema.prisma at <sha>` (planktonic has no models yet, UL-125); a second run prints `unchanged`

### 6. The generated page over MCP
From an AI client connected to the local MCP endpoint with a local token, call `get_doc` with path `generated/db-schema` and `list_docs`, then try `save_doc` on that path without confirm.
expected: `get_doc` returns the page with `source: generated` and `author: Generator`, the body inside untrusted markers; `list_docs` lists it; `save_doc` answers `(code: doc_read_only)`
