---
status: resolved
trigger: "PhaseEditor.test.tsx > 'PhaseEditor: edit > shows loading while saving and ignores a second click' fails ~1 in 4 runs, even alone; Save phase never gets ant-btn-loading"
created: 2026-11-08T00:00:00Z
updated: 2026-11-08T00:00:00Z
---

## Current Focus

bug_class: Heisenbug (timing / machine-load dependent; test-harness race, not product logic)

reasoning_checkpoint:
  hypothesis: "The test's waitFor (1 s default) runs out because every retry is a synchronous ~250 ms `within(dialog).getByRole('button', { name: /Save phase/ })` accessible-name scan of the whole AntD Drawer. The loading class lands only after RTK Query's `setPromise` re-render, a separate React task that has to wait behind those checks. Unloaded, the check that passes starts ~520 ms after the click (~80% of the budget); a ~2x slower machine pushes it past 1 s, and DTL's handleTimeout does not re-check."
  confirming_evidence:
    - "Trace of a passing unloaded run: click 1871.7; check1 1871.8-2133.5 (262 ms, false); PATCH dispatched 2136; check2 2144-2387 (243 ms, false); check3 2388-2389 (false); check4 2392-2666 (true); resolved 2668 = 797 ms of the 1000 ms budget"
    - "Original failing runs were ~2x slower across the board (import 1.18-1.61 s vs 0.6 s; environment 289-432 ms vs 160 ms; 15-min load avg ~20); at load avg ~6 the same command passes 8/8 with no instrumentation"
    - "PROBE_A (same steps, waitFor timeout 500 ms = a 2x slower machine): times out 3/3 with exactly the reported signature (button lacks ant-btn-loading, Drawer open) while writes already holds PATCH /phases/5 {goal:'New goal', revision:7}: the click DID send the request"
    - "RTK Query useMutation: isLoading needs setPromise(promise) -> re-render (rtk-query-react.modern.mjs:521-531); AntD 6.3.6 Button applies the class in a layout effect (no delay), so the lag is one React task queued behind the blocking checks"
  falsification_test: "If the hypothesis is wrong, a version of the test that checks cheaply (button captured once, waitFor on writes then on classList) would still fail when the budget is squeezed (timeout 250 ms = 4x slower). If right, it passes 10/10 at 250 ms while the old form fails at 500 ms."
  fix_rationale: "The failure is the test spending its own budget on an expensive query, not slow product work: the React render that adds the class takes ~3 ms. Capture the button once (as UserAdminActions/ResendConfirmationButton tests do), first await the condition the loading state depends on (the PATCH being sent; also tells a 'no request' failure apart), then await the class with a cheap check. No timeout is raised."
  blind_spots: "Never captured an uninstrumented failure trace under the original (external) load; reproduced the failure by budget squeezing instead. Not checked: other test files that poll getByRole-by-name inside waitFor (only the two PhaseEditor loading waits are changed here)."
  candidate_causes:
    - "code (product): list arrival re-seeds the form in edit mode -> Goal lost -> 'No changes' path (H1)"
    - "code (product): a later validateFields makes submit's validateFields reject outOfDate, swallowed by catch -> no request (H2b)"
    - "environment (test harness): waitFor budget consumed by ~250 ms getByRole checks under machine load (H2a)"
  and_gate: "yes: it fails only when machine load (environment) AND the expensive per-retry query plus the deferred setPromise render (test code) occur together; either alone passes"

## Symptoms

expected: after type('Goal','New goal') + save(dialog), Save phase button gets ant-btn-loading (pending PATCH)
actual: ~1 run in 4 the button never gets ant-btn-loading within waitFor's default 1 s
errors: waitFor timeout, toHaveClass('ant-btn-loading') fails; Received classes "ant-btn ... ant-btn-primary ant-btn-color-primary ant-btn-variant-solid"
reproduction: npx --prefix ui vitest run --root ui src/features/EditPhase/PhaseEditor.test.tsx -t "ignores a second click"
started: after 05.2 review-fix rounds (R1/R2/R3) in the editor

## Eliminated

- hypothesis: H1 the full list arriving after the typing re-seeds the form, so save sees no change and sends nothing (product bug)
  evidence: "The list effect returns at once in edit mode (`if (editing || !list || numEdited.current) return`); edit mode has no other setFieldsValue on list arrival. PROBE_B (list held until after typing, then released and rendered) keeps Goal 'New goal' and sends PATCH {goal:'New goal', revision:7}, 3/3. Failing DOM dump shows the Drawer still open 1 s after the click, so the 'No changes to save' path, which closes it, did not run."
  timestamp: 2026-11-08
- hypothesis: H2b a later validateFields makes submit's validateFields reject outOfDate (empty errorFields), swallowed by `catch { return }`, so no request
  evidence: "@rc-component/form 1.8.1 does reject outOfDate, but nothing in edit mode calls validateFields after the click. PROBE_C (list released right after the click, during validation) sends the PATCH and shows loading 3/3. PROBE_A shows the request is already sent when the reported failure signature appears."
  timestamp: 2026-11-08
- hypothesis: H3 the click lands before the Drawer is interactive / on a detached dialog node
  evidence: "the trace shows `dialog.isConnected` true at every check, and submit is entered with the typed Goal"
  timestamp: 2026-11-08

## Evidence

- timestamp: 2026-11-08
  checked: 8 uninstrumented runs at start (15-min load avg ~20)
  found: 5 failed and 3 passed. Failing runs took 3.3-3.8 s with import 1.2-1.6 s; passing runs took 1.9-2.1 s with import 0.6-0.75 s
  implication: the failure tracks machine load
- timestamp: 2026-11-08
  checked: same command later at load avg ~6, no instrumentation
  found: 8/8 pass; 40+ instrumented runs (some with synthetic `yes` load giving ~1.4x slowdown) all pass
  implication: needs a ~2x slowdown; Heisenbug, not logic
- timestamp: 2026-11-08
  checked: per-check timing inside waitFor (passing run)
  found: each getByRole-by-name check costs 243-274 ms; 4 checks needed; passing check starts 521 ms after the click; waitFor resolves after 797 ms
  implication: ~80% of the 1 s budget is used even unloaded
- timestamp: 2026-11-08
  checked: "@testing-library/dom wait-for.js"
  found: the first check runs synchronously in the Promise executor; handleTimeout rejects with lastError and does not re-check
  implication: a timer that fires before the passing check starts fails the test
- timestamp: 2026-11-08
  checked: "@rc-component/form 1.8.1 hooks/useForm.js validateFields"
  found: "returnPromise rejects with outOfDate when lastValidatePromise !== summaryPromise"
  implication: H2b was possible in principle; ruled out by PROBE_C and PROBE_A
- timestamp: 2026-11-08
  checked: PROBE_A (timeout 500 ms), PROBE_B (list after typing), PROBE_C (list right after the click)
  found: "A times out 3/3 with writes=1 {goal:'New goal',revision:7} and no loading class; B and C send the PATCH 3/3 with Goal kept"
  implication: the request is sent; only the assertion's budget fails
- timestamp: 2026-11-08
  checked: "RTK Query useMutation (rtk-query-react.modern.mjs:521-531), AntD 6.3.6 Button.js:143-160"
  found: "isLoading comes from the setPromise re-render; the Button applies the loading class in a layout effect with no delay"
  implication: the class needs one more React render after the request, which the blocking checks delay
- timestamp: 2026-11-08
  checked: "the create test 'cannot be closed while the create is in flight', same pattern, timeout 500 ms"
  found: resolves after about 640 ms with writes=1, so it uses ~64% of its budget unloaded
  implication: same latent flake; fix both waits the same way

- timestamp: 2026-11-08
  checked: falsification run, the fixed waits squeezed to timeout 250 ms (4x tighter than the default; lines 336/337/1078/1079 only, reverted after)
  found: 10/10 pass for both tests; the old form already fails 3/3 at 500 ms (PROBE_A)
  implication: the fix removes the dependence on the budget instead of widening it

## Resolution

root_cause: "Test-only race (no product bug). The test polls `within(dialog).getByRole('button', { name: /Save phase/ })` inside waitFor. In jsdom each accessible-name scan of the AntD Drawer blocks for ~250 ms. The loading class arrives only after RTK Query's setPromise re-render, a separate React task queued behind those checks, so a passing run already needs 4 checks and ~800 ms of the 1 s default. A ~2x slower (loaded) machine starts the passing check after the timer has fired, and DTL does not re-check on timeout. The PATCH was always sent."
fix: "In both pending-write loading tests, capture the footer button once, await `writes` having the one request, then await the class on the captured element (cheap check). No timeout raised."
verification: "PROBE_A reproduces the failure with the old form at timeout 500 ms (3/3). The fixed form passes 10/10 at timeout 250 ms. The PhaseEditor file passes 10/10 (50/50 each run). Full npm --prefix ui test: 115 files, 1884 tests pass. Lint exit 0; build exit 0. Commit 88dedc5."
oracle_type: specified (the loading class plus exactly one write)
guardrail_verdict: accepted (test-only change; no product code touched)
files_changed: [ui/src/features/EditPhase/PhaseEditor.test.tsx]
