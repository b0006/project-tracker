# API Coverage — GitHub (webhooks + REST, `X-GitHub-Api-Version: 2022-11-28`)

> Full coverage by default. Opt-outs are explicit, reasoned decisions. Decided at plan time (unattended run, 2026-11-08); re-mapped to the re-sliced plan set after plan-check iteration 1. Plans that build the INTEGRATE rows: 04-04 (webhook receiver; `ping` and every OPT-OUT event stored `ignored`), 04-05 (`pull_request` processing), 04-06 (every other handled webhook), 04-08 (REST client: `pulls/{n}`, reviews, check-suites, combined status, branches), 04-12 (REST client: `pulls?state=open`, hook deliveries, redelivery attempts), 04-14 (`link_pr` uses `pulls/{n}` via the client), 04-16 (REST client: invites).

| capability | decision | reason |
|---|---|---|
| webhook `pull_request` (the 9 handled actions of D-10) | INTEGRATE | opened, edited, reopened, closed, ready_for_review, converted_to_draft, synchronize, review_requested, review_request_removed |
| webhook `pull_request` other actions (labeled, assigned, locked, milestoned, …) | OPT-OUT | not needed: they carry no status, key or review facts; stored `ignored` without payload |
| webhook `pull_request_review` submitted / dismissed | INTEGRATE | |
| webhook `pull_request_review` edited | OPT-OUT | not needed: an edited review body does not change its state |
| webhook `push` (branch created / updated / deleted, commits) | INTEGRATE | |
| webhook `create` / `delete` with `ref_type: branch` | INTEGRATE | processed as an idempotent duplicate of `push` |
| webhook `create` / `delete` with `ref_type: tag`, tag pushes | OPT-OUT | not needed: tags carry no ticket keys |
| webhook `check_suite` completed | INTEGRATE | |
| webhook `check_suite` requested / rerequested, `check_run` (all actions) | OPT-OUT | not needed: the completed suite per app is the CI fact; check runs would spam the timeline |
| webhook `status` | INTEGRATE | |
| webhook `ping` | INTEGRATE | answered 202, stored `ignored`, visible on `/github` |
| webhook: all other events (workflow_*, label, issues, comments, …) | OPT-OUT | not needed: no ticket facts; stored `ignored` without payload, the hook should be narrowed to the handled events |
| REST `GET /repos/{o}/{r}/pulls/{n}` | INTEGRATE | reconcile, `link_pr` |
| REST `GET /repos/{o}/{r}/pulls?state=open` | INTEGRATE | Resync all discovers PRs whose `opened` delivery was lost |
| REST `GET /repos/{o}/{r}/pulls/{n}/reviews` | INTEGRATE | |
| REST `GET /repos/{o}/{r}/commits/{sha}/check-suites` | INTEGRATE | may 403 for a fine-grained PAT (RESEARCH A3); reconcile then keeps the stored CI state |
| REST `GET /repos/{o}/{r}/commits/{sha}/status` | INTEGRATE | `total_count == 0` means no statuses |
| REST `GET /repos/{o}/{r}/branches/{branch}` | INTEGRATE | branch existence for reconcile |
| REST `GET …/hooks/{id}/deliveries` (repo hook and org hook paths) | INTEGRATE | delivery sweep |
| REST `POST …/hooks/{id}/deliveries/{delivery_id}/attempts` | INTEGRATE | delivery sweep redelivery (≤ 20 per run) |
| REST `GET /users/{login}` | INTEGRATE | invite: resolve the numeric id |
| REST `GET /orgs/{org}/members/{login}` | INTEGRATE | invite: `already_member` |
| REST `POST /orgs/{org}/invitations` | INTEGRATE | optional org invite (D-20) |
| REST hook management (create / edit / delete hooks, `POST …/pings`, hook config) | OPT-OUT | explicitly out of scope: the hook is set up once by the lead on GitHub; no GitHub configuration UI (anti-Jira rule) |
| REST write-back (comments, labels, statuses, check runs, PR edits, merges) | OPT-OUT | explicitly out of scope (CONTEXT: no write-back to GitHub) |
| REST assignees, review requests | OPT-OUT | explicitly out of scope: auto-assigning the PR author is deferred |
| REST commits listing, compare, contents, trees | OPT-OUT | not needed: keys come from webhook payloads; reconcile reads PR, branch and CI state only |
| REST org members / teams listing, invitation list / cancel | OPT-OUT | not needed: identity is the lead-recorded handle plus id binding on the first delivery; invites are cancelled on GitHub |
| REST Actions API (workflow runs by head sha) | OPT-OUT | not needed yet: only a fallback if `check-suites` 403s for the provisioned token (A3) |
| GitHub App (installation tokens, check-run write-back) | OPT-OUT | explicitly out of scope (CONTEXT deferred ideas) |
| OAuth / "Sign in with GitHub" | OPT-OUT | explicitly out of scope (CONTEXT deferred ideas) |
| GraphQL API | OPT-OUT | not needed: every read above is REST, and the observed shapes are REST/webhook |
