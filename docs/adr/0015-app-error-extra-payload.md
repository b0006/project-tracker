---
id: 0015
title: AppError carries an additive extra payload
status: accepted
date: 2026-11-07
deciders: Andrew (lead), Claude
---

## Context
- The Friday report submit (D-09) refuses `UL-n` keys that name no ticket with 422 `unknown_ticket_keys`. The report editor (UI-SPEC) renders those keys as code items next to the field, so the client needs them as data, not only inside a sentence.
- `app_error_handler` in `api/src/main.py` sent exactly `{detail, code}` (ADR 0003), and `AppError` had no place for anything else. ADR 0003 calls the envelope additive: clients read `code` and may ignore unknown fields.
- MCP turns every `AppError` into `ToolError("<detail> (code: <code>)")`, so whatever an AI client needs must be in `detail`.

## Options considered
1. **Keys only in `detail`:** no change, but the UI would parse an English sentence to get the list back; brittle and untestable.
2. **A new error class per payload** (`UnknownTicketKeysError` with its own handler): explicit, but one class and one handler branch per shape, and the next payload repeats it.
3. **An additive `extra` dict on `AppError`:** `AppError(code, detail, *, extra={...})`, merged into the REST body.

## Decision
Option 3. `AppError.__init__` takes a keyword-only `extra: dict | None` and stores a copy as `self.extra`. The REST handler returns `{**exc.extra, "detail": exc.detail, "code": exc.code}`, so `detail` and `code` can never be overridden. `unknown_ticket_keys` sets `extra={"keys": [...]}` (each key once, first-appearance order) and also names the keys in `detail`, which MCP shows unchanged.

## Consequences
**Easier:**
- One error can carry structured data with no new class or handler; the UI reads `keys` next to `code`.
- The envelope stays `{detail, code}` plus optional fields, as ADR 0003 allowed; existing clients are unaffected.

**Harder:**
- `extra` is not described in the OpenAPI error schema; a field added there is documented in `core/errors.py` next to its code.
- `extra` must hold only what the caller sent or may see (here: the keys from their own text), never internal data.

**Revisit when:** a second error needs a payload whose shape the generated client should type.

## Follow-ups
- None.
