---
id: 0020
title: Features may import the MarkdownEditor feature
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §2.6: "A feature never imports another feature." Shared pieces move down to an entity or `shared`, or are composed one layer up.
- `features/MarkdownEditor` (the write/preview editor with clipboard-paste attachments) is used inside other features' forms. `EditTicket` and `CommentForm` did this since the SkuTickr fork. Phase 5 added two more: `EditDoc` (the doc page editor) and `DocComments` (the doc comment form).
- The Phase 5 code review (05-REVIEW-ui-docs WR-06) flagged the import as a rule violation with no ADR.

## Options considered
1. Move `MarkdownEditor` to `shared/ui`. It depends on the attachment upload mutation (`entities/Attachment`), and `shared` may not import entities, so it would need an injected upload callback at every call site.
2. Compose the editor one layer up (widgets pass it into the forms as a render prop). This adds indirection to four forms for no behavioural gain.
3. Accept `features/MarkdownEditor` as an allowed cross-feature import, and record it here.

## Decision
Option 3. Any feature may import `@/features/MarkdownEditor` through its `index.ts` barrel. It is the only allowed feature→feature import. Every other feature still follows §2.6.

## Consequences
- `EditTicket`, `CommentForm`, `EditDoc` and `DocComments` keep importing the editor directly. It stays a leaf: `MarkdownEditor` itself imports no other feature.
- A future FSD boundary lint (ADR 0011) must allow-list exactly this import.

## Follow-ups
- If the editor ever needs a second feature-level dependency, revisit option 1 with an injected upload callback.
