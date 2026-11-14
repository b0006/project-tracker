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

### Step F: Order and the network

Do checks 1, 2, 3 and 6 first, with the stack as started above (`DB_SCHEMA_REPO` empty, so
nothing reaches GitHub). Checks 4 and 5 come last and only with the lead's yes: with
`DB_SCHEMA_REPO` at its default the worker's `db_schema_refresh` job runs on its first tick after
03:00 Moscow time and on every Resync, and that is one public, anonymous read of api.github.com.
When GitHub answers, the job replaces the fixture page with planktonic's real state (the empty
state of check 5), so check 1 must be done before it. To switch: stop the api and the worker,
`unset DB_SCHEMA_REPO` in their terminals (the default `ulbi-project-group-12/planktonic` then
applies), start both again. To go back to the fixture page afterwards, run Step D again.

Never point the UAT at production, never use the real team chat or a real Telegram bot, and never
paste a token into these notes.

## Checks

Each check is pending until the lead runs it; the verifier records the results in `11-UAT.md`.

### 1. The generated page at 320 px and desktop, light and dark
Open `/docs/generated/db-schema` (loaded from the fixture) as a member and as the lead, at 320 px and at desktop width, in light and dark mode.
expected: The header names the source and commit; the ER diagram draws legibly in both themes and scrolls sideways only inside its own box; the page never scrolls sideways; the tables scroll in their boxes; the `Generated` tag shows; the lead sees History but no Edit or More; a member can comment; `Show source` reveals the mermaid text
why human: Real mermaid rendering, theme contrast and narrow layout need a browser.
note: after a `--file` load the header says `Generated from the local file planktonic_sample.prisma.` and names no commit (a file load records none); the title is `Database schema (local file)` while `DB_SCHEMA_REPO` is empty. The commit appears after check 5. Use DevTools' device toolbar at 320 px wide and the theme switch in the header.
result: [pending]

### 2. The draft-style team page and mermaid in comments and tickets
As the lead, create `product/db-schema` with a short self-written erDiagram (Cyrillic labels, a self relation, a many-to-many), then comment on it with a small flowchart fence, and put a mermaid fence in a ticket description and in a comment.
expected: All four diagrams draw; the editor preview re-renders calmly while typing; comments and versions on the team page work as before (DBV-05)
why human: The draft review is the lead's own page; the feel of the preview is visual.
note: the page body is Step E. A small flowchart for the comment, the ticket description and the ticket comment:

````markdown
```mermaid
flowchart LR
  A[Черновик] --> B[Обсуждение] --> C[Готово]
```
````

Then edit the page once and check History shows two versions.
result: [pending]

### 3. The fallbacks and the XSS probes
In a ticket comment, post a broken fence (`erDiagram` with an unclosed brace), a fence over 50,000 characters, and fences carrying `%%{init: {"securityLevel": "loose"}}%%`, a label with `<img src=x onerror=alert(1)>` and a `click` line; keep DevTools Console and Network open.
expected: The broken one shows the code plus `Diagram could not be rendered.`; the big one shows `This diagram is too large to draw.` without loading mermaid; no alert, no injected element, no CSP violation in the console; the network tab shows the mermaid chunks only on pages with a fence and no request with `elk` in its name
why human: DOMPurify and CSP behaviour are only observable in a real browser.
note: one comment per probe, so each result is easy to read.

Broken (unclosed brace):

````markdown
```mermaid
erDiagram
  User {
    int id PK
```
````

Too large (over 50,000 characters; copies a ~60,000-character fence to the clipboard on macOS, then paste it into the comment box; comments take up to 100,000 characters):

````bash
python3 -c "print('```mermaid\nflowchart LR\n' + '\n'.join(f'  n{i} --> n{i+1}' for i in range(4000)) + '\n```')" | pbcopy
````

The init directive, the HTML label and the click line:

````markdown
```mermaid
%%{init: {"securityLevel": "loose"}}%%
flowchart LR
  A["<img src=x onerror=alert(1)>"] --> B[Готово]
  click A "javascript:alert(1)"
```
````

The last one should draw a plain two-node flowchart (the label shown as text or dropped, never as an image) with no clickable node. In the Network tab filter by `mermaid` and by `elk`; open a page with no fence (a plain ticket) and check no mermaid chunk loads there.
result: [pending]

### 4. The `/github` DB schema line and Resync schema
With the local worker running and `DB_SCHEMA_REPO` at its default, open `/github` as the lead at 320 px and desktop; read the DB schema line, then press `Resync schema` twice quickly.
expected: The line shows the last result from the fixture load; one press queues a check (`checking for changes…`, button disabled), the second does nothing extra; within a poll the line shows the outcome (with no network on a dev box this may be `GitHub could not be reached`, and the page keeps its fixture version); the Scheduled jobs card lists `DB schema page`; everything wraps at 320 px
why human: Worker timing and the narrow layout are visual.
note: needs the lead's yes (Step F: the worker then reads api.github.com anonymously). With `DB_SCHEMA_REPO` empty instead, the line shows the off state and `Resync schema` answers `db_schema_off`; that variant needs no yes and is worth a look too. The Resync floor is 30 s: once the check has finished, a press within 30 s of the last request answers `rate_limited` and changes nothing.
result: [pending]

### 5. One real anonymous check against planktonic (only with the lead's yes)
Only with the lead's explicit yes (one public, anonymous read of api.github.com): run `.venv/bin/python -m src.cli db-schema-refresh` from `api/` on the local dev DB.
expected: It prints `updated` with planktonic's current commit; `/docs/generated/db-schema` now shows the empty state `No models yet in apps/api/prisma/schema.prisma at <sha>` (planktonic has no models yet, UL-125); a second run prints `unchanged`
why human: A real network call to GitHub needs the lead's consent and shows the real repository's state.
note: run it with the Step A environment but `DB_SCHEMA_REPO` unset (its default), against the UAT database. The CLI line itself is `db-schema-refresh: updated` (then `db-schema-refresh: unchanged`); the commit shows in the page header and on the `/github` DB schema line. A failure prints `db-schema-refresh: failed: <code>` (for example `github_unavailable` with no network).
result: [pending]

### 6. The generated page over MCP
From an AI client connected to the local MCP endpoint with a local token, call `get_doc` with path `generated/db-schema` and `list_docs`, then try `save_doc` on that path without confirm.
expected: `get_doc` returns the page with `source: generated` and `author: Generator`, the body inside untrusted markers; `list_docs` lists it; `save_doc` answers `(code: doc_read_only)`
why human: The team's real MCP clients format results their own way.
note: issue a token as the local lead in Settings → API tokens on `http://localhost:5173` (shown once; it lives only in the UAT database) and point the client at `http://localhost:8100/mcp/` (`_docs/MCP-SETUP.md` shows the client config; use the local URL, never the production one). Revoke the token after the check.
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

A failed check is fixed through a new task in the owning plan's area (11-01 rendering, 11-02 and
11-03 the generated page, 11-04 the refresh, 11-05 the page view, 11-06 the `/github` line), never
in this runbook.
