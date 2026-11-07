---
id: 0008
title: Keep NNNN_slug migration file names
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §4.3.1: migration files are `YYYYMMDD_NNNN_<slug>.py`, set via `file_template` in `alembic.ini`.
- The tracker has six revisions named `0001_initial_users_and_api_tokens.py` … `0006_roles_and_account_security.py`, with revision ids `0001`..`0006`, and production is at `0006` after this phase.
- One maintainer; branches with parallel migrations are rare, and CI enforces a single head.

## Options considered
1. **Rename to the dated pattern:** consistent with the library; renaming applied revisions is risky and gains nothing for six files.
2. **Dated names for new revisions only:** two schemes in one folder.
3. **Keep `NNNN_slug`:** sorts correctly, readable, already applied in production.

## Decision
We keep `NNNN_slug.py` with sequential four-digit revision ids for all revisions. CI (`alembic heads` must show exactly one head) catches two branches picking the same number.

## Consequences
**Easier:** no rename of applied revisions; the next migration is simply `0007_…`.
**Harder:** file names carry no date; two parallel branches must renumber at merge time.
**Revisit when:** parallel migration work becomes routine (more than one backend developer writing migrations in the same week).

## Follow-ups
- None.
