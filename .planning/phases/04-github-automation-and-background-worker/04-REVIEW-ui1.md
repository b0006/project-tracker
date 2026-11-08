---
phase: 04-github-automation-and-background-worker
lane: ui1
reviewed: 2026-11-08T00:00:00Z
depth: standard
diff_base: 9d1378d
files_reviewed: 32
files_reviewed_list:
  - ui/openapi-config.mjs
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/entities/GitHub/api/cacheTags.ts
  - ui/src/entities/GitHub/index.ts
  - ui/src/entities/GitHub/lib/githubHandle.ts
  - ui/src/entities/GitHub/model/types.ts
  - ui/src/entities/GitHub/ui/GitHubTags.tsx
  - ui/src/entities/GitHub/ui/InviteOutcomeAlert.tsx
  - ui/src/entities/GitHub/ui/PrBadge.tsx
  - ui/src/entities/GitHub/ui/PrRow.tsx
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/lib/describeEvent.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Ticket/index.ts
  - ui/src/entities/Ticket/model/types.ts
  - ui/src/entities/Ticket/ui/TicketKey/TicketKeyLinks.tsx
  - ui/src/entities/Ticket/ui/TicketKey/index.ts
  - ui/src/entities/User/api/cacheTags.ts
  - ui/src/features/EditReport/ReportEditor.tsx
  - ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx
  - ui/src/features/MapGitHubAccount/index.ts
  - ui/src/features/ResyncGitHub/ResyncAllButton.tsx
  - ui/src/features/ResyncGitHub/ResyncTicketButton.tsx
  - ui/src/features/ResyncGitHub/index.ts
  - ui/src/features/UserAdminActions/GitHubHandleModal.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/features/UserForm/UserForm.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/formatAge.ts
  - ui/src/shared/lib/safeGithubUrl.ts
findings:
  critical: 0
  warning: 3
  info: 6
  total: 9
status: issues_found
---

# Phase 4: Code Review Report (lane ui1: entities, shared, features, app, ui config)

**Reviewed:** 2026-11-08
**Depth:** standard (with targeted cross-checks against backend schemas/services and the consuming widgets)
**Files Reviewed:** 32
**Status:** issues_found

## Summary

I reviewed the Phase 4 UI layer from `9d1378d..HEAD`: the new `entities/GitHub` slice, the Notification, Ticket and User entity changes, the `ResyncGitHub`, `MapGitHubAccount`, `UserAdminActions` and `UserForm` features, the report-editor GitHub hints, the `shared` additions (`safeGithubUrl`, `formatAge`, error copy, tag types), the router and the codegen config.

What I checked and found clean:
- **XSS / links.** Every GitHub link (`PrRow`, the `ReportEditor` hints, `githubProfileUrl`) goes through `safeGithubUrl`. That guard rejects non-https URLs, look-alike hosts, `user@host` credentials, ports, `javascript:` and relative URLs. Every `target="_blank"` link has `rel="noopener noreferrer"`. No `dangerouslySetInnerHTML` was added. Untrusted strings (PR titles, refs, logins, hint text, event payloads) render only as React text.
- **FSD direction and barrels.** No upward imports and no deep cross-slice imports were added. `entities/GitHub` imports nothing from other entities: `PrRow` takes a `keySlot`, and `TicketKeyLinks` lives in `entities/Ticket`.
- **Lead-only gating.** `/github` is behind `RequireLead`. `ResyncTicketButton` gates on `selectIsLead`, and its hooks run before the early return. The handle, map and dismiss surfaces only render on the RequireLead Users page.
- **Secrets.** No tokens or passwords go into storage. The temporary password stays in component state.
- **Generated-client types.** `tsc -p tsconfig.app.json --noEmit` passes. The GIT_LINK and STATUS_CHANGE payload keys used by `describeEvent` (`change`, `kind`, `pr`, `ref`, `review`, `ci`, `source`) match what `github_service.py` writes.
- **Double submit.** Every new mutation has a synchronous ref guard plus a `loading`/`disabled` state.
- **Error codes.** Every new server code in the UI-SPEC has one static line in `getErrorCode.ts`. Field codes on the handle forms show as field errors, not toasts.

The defects are in **RTK Query cache-tag coverage**: a resync, a map or a handle save leaves several views stale. There is also an **accessibility gap**: the spec's "full meaning in aria-label" is put on role-less `<span>`s, where screen readers do not reliably read it. The rest are smaller robustness and copy issues.

## Warnings

### WR-01: `resyncGithub` leaves the cycle views, Dashboard, bell and report hints stale after it moves tickets

**File:** `ui/src/entities/GitHub/api/cacheTags.ts:43-55`
**Issue:** A resync moves tickets through `ticket_service.update_ticket`. Every other ticket-moving write in the app also invalidates `'cycles'` and `{ type: 'Dashboard', id: 'ME' }`: `patchTicket`, `bulkPatchTickets`, and `TICKET_TAGS` in `entities/Cycle/api/cacheTags.ts:9-15`. A move into IN_PROGRESS auto-adds the ticket to the active cycle (`cycle_service.auto_add`, CLAUDE.md "Cycles"), and any status move changes cycle counts and progress. The resync invalidation list leaves out:
- `'cycles'`: the Cycles page shows old membership and counts until a remount after the 60 s cache window.
- `{ type: 'Dashboard', id: 'ME' }`: the dashboard data is stale.
- `{ type: 'Notification', id: 'LIST' }`: GitHub-driven moves fan out to watchers through `log_event`, and the lead is often a watcher.
- `'reports'`: `ReportResponse.github_hints` is computed on read from the stored links, and a fetched resync rewrites review/CI state.

**Fix:**
```ts
resyncGithub: {
  invalidatesTags: (result) =>
    result
      ? [
          'TicketDevelopment',
          'Ticket',
          { type: 'TicketList', id: 'LIST' },
          { type: 'Dashboard', id: 'ME' },
          { type: 'Notification', id: 'LIST' },
          'cycles',
          'team',
          'reports',
          'GitHubStatus',
          'GitHubJobs',
        ]
      : [],
},
```
Better still, export the `TICKET_TAGS` constant once (for example from `entities/Ticket`) and spread it here, so the next ticket-moving mutation cannot drift.

### WR-02: Mapping an account or saving a handle does not refetch the PR author names, Reviews requested, or `me`

**File:** `ui/src/entities/GitHub/api/cacheTags.ts:37-39`, `ui/src/entities/User/api/cacheTags.ts:11-12`
**Issue:** PR authors are resolved **on read**. `github_service._authors` (`api/src/services/github_service.py:1380-1418`) maps `author_github_id` / `author_login` to the user on every `GET /tickets/{ref}/development`, `/team/status` and `/me/work`. My work **Reviews requested** (`review_requests_for(db, actor)`) also depends on the caller's own handle. Current behaviour:
- `mapUnmappedAccount` invalidates only `['GitHubUnmapped', 'users', 'GitHubStatus']`. After "Map @ivan-dev to Ivan", the toast says "Their next GitHub activity is credited to them", but any cached Development panel or Team card still shows `@ivan-dev` with the "Not mapped to a teammate yet" tooltip.
- If the lead maps an account to **themselves**, `auth`/`me` is not invalidated. `me.github_login` stays null, and My work keeps showing "Review requests show up here once your lead adds your GitHub handle."
- `patchUser` and `createUser` (handle set or changed) have the same gap for `'team'` and `'TicketDevelopment'`.

**Fix:**
```ts
// entities/GitHub/api/cacheTags.ts
mapUnmappedAccount: {
  invalidatesTags: ['GitHubUnmapped', 'users', 'auth', 'GitHubStatus', 'team', 'TicketDevelopment'],
},
// entities/User/api/cacheTags.ts
createUser: { invalidatesTags: ['users', 'GitHubUnmapped', 'GitHubStatus', 'team', 'TicketDevelopment'] },
patchUser: { invalidatesTags: ['users', 'auth', 'GitHubUnmapped', 'GitHubStatus', 'team', 'TicketDevelopment'] },
```

### WR-03: The "full meaning" aria-labels sit on role-less spans, and the explanatory tooltips cannot be reached by keyboard or touch

**File:** `ui/src/entities/GitHub/ui/GitHubTags.tsx:30-40, 77-89, 162-186`; `ui/src/entities/GitHub/ui/PrBadge.tsx:79-90`
**Issue:** UI-SPEC Contract 9 requires every state tag to carry its full meaning to assistive tech (for example `Pull request: open, review needed, CI failing`). The code puts `aria-label` on AntD `Tag`, which renders a plain `<span>` with the generic role. ARIA 1.2 prohibits `aria-label` on the generic role, and NVDA and VoiceOver commonly ignore it and read only the text content. So a screen-reader user hears "Open", "Closed", "Merged" or "Linked only", not "Pull request: closed without merging" or "Linked only: doesn't move the ticket". On the compact Team-page tag this loses the "pull request" context entirely.

The meanings in the `Linked only`, `Revert`, `Merged into develop` and `PrBadge` tooltips sit on non-focusable `<span>` wrappers, so keyboard users never get them.

The tests use `getByLabelText`, which matches `aria-label` on any element, so they pass while hiding the problem (`GitHubTags.test.tsx:17`, `GitHub.test.tsx:24-64`).

**Fix:** Put the meaning in text that is read, and keep the visible word short:
```tsx
const GhTag = ({ color, icon, label, children }: GhTagProps) => (
  <Tag variant="outlined" color={color} icon={icon}>
    <span aria-hidden="true">{children}</span>
    <span className="sr-only">{label}</span>{/* visually-hidden utility */}
  </Tag>
)
```
Alternatively, give the span `role="img"` together with `aria-label`. For the tooltip explanations, also put the sentence into the sr-only text, or make the wrapper focusable (`tabIndex={0}`) where it is not inside a draggable card. Switch the tests to `getByText(label)` or `toHaveAccessibleName` so they check what assistive tech actually gets.

## Info

### IN-01: `ReviewTag` / `CiTag` crash on an unexpected state value

**File:** `ui/src/entities/GitHub/ui/GitHubTags.tsx:129-154`
**Issue:** `REVIEW[state]` and `CI[state]` are read without a guard, and `r.color` / `c.text` then throw. A new server enum value (or a stale cached payload) would crash the whole Development panel or Team card through the error boundary. `PrBadge` already guards this case (`if (!s) return null`, line 60).
**Fix:** `const r = REVIEW[state as keyof typeof REVIEW]; if (!r) return null`. Do the same in `CiTag`.

### IN-02: `safeGithubUrl` returns the raw input, not the parsed URL it validated

**File:** `ui/src/shared/lib/safeGithubUrl.ts:18`
**Issue:** The check runs on `new URL(url)`, but the original string is returned. Today the browser parses `href` the same way, so I found no bypass. Returning `parsed.href` closes the parse-differential class completely: what was validated is exactly what is linked.
**Fix:** `return parsed.href`.

### IN-03: The single-ticket resync toast drops the no-token note and claims "up to date" for a ticket with no links

**File:** `ui/src/features/ResyncGitHub/ResyncTicketButton.tsx:16-30`
**Issue:** When `mode === 'recompute_only'` and the ticket moved, the toast says "resynced with GitHub and moved to …". It loses the spec's "recomputed from the GitHub data the tracker already has" line, and nothing was fetched from GitHub. When `tickets_checked === 0` (no GitHub links), it says "It was already up to date."
**Fix:** Branch on `r.mode` first: use the recompute wording, plus "and moved to X" when a move happened. Show a separate line when `r.tickets_checked === 0`.

### IN-04: `describeActor` labels mapped teammates "GitHub" while the users list loads or fails

**File:** `ui/src/entities/Notification/lib/describeEvent.ts:121-132`
**Issue:** The GitHub fallback is keyed on `nameOf` returning the `#id` placeholder. While `useListUsersQuery` is pending or has failed, every `source: 'github'` event, including those credited to mapped teammates, reads "GitHub". This contradicts D-17 attribution, even if only briefly.
**Fix:** Pass a "users loaded" flag (or `byId.has(id)` together with a loaded check) and fall back to `GITHUB_ACTOR` only once the list is loaded. A more robust option is for the server to send an `actor_is_system` flag.

### IN-05: "Resync all tickets" can queue two team resyncs, and a failed run leaves the previous result visible

**File:** `ui/src/features/ResyncGitHub/ResyncAllButton.tsx:31-46`
**Issue:** The button has no guard, so a fast double click opens two stacked confirms. Confirming both starts two concurrent full reconciles, each up to the 40 s budget. A later error also leaves the earlier success Alert in `ResyncCard` on screen, because `onResult` is only called on success.
**Fix:** Keep an `opening`/`running` ref that ignores clicks while a confirm is open or a run is in flight, and disable the button meanwhile. Add an `onError` (or `onStart`) callback so the card can clear its old result.

### IN-06: The `'github'` tag type is declared but nothing provides it any more

**File:** `ui/src/shared/api/rtkApi.ts:155`, `ui/src/entities/GitHub/api/cacheTags.ts:20-56`
**Issue:** Every generated GitHub query's `providesTags: ["github"]` is overridden by `enhanceEndpoints`, so `'github'` provides nothing. A future generated GitHub mutation that keeps its default `invalidatesTags: ["github"]` would silently invalidate nothing. That is a quiet stale-cache trap.
**Fix:** Have each GitHub query provide `'github'` alongside its specific tag (for example `['GitHubStatus', 'github']`), or add a comment or test asserting that every generated GitHub mutation has an explicit override.

---

_Reviewed: 2026-11-08_
_Reviewer: Claude (gsd-code-reviewer), lane ui1_
_Depth: standard_
