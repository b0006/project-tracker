# Phase 11 deferred items (out of scope, found during execution)

## 11-07: `test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes` fails at minute 59 Moscow time (pre-existing, Phase 6)

- **Seen:** the final full api run on 0879a8cd (2026-11-14) failed this one test: the CLI printed "The worker sends it within a few seconds." where the test expected the quiet-hours line for the window `02:00–03:00`.
- **Cause:** `api/src/tests/test_cli.py` builds the quiet window from the wall clock: `start, end = _msk_hour(0), _msk_hour(2)`. At minute 59 Moscow time it moves `start` to the next hour "to stay off the edge", which takes the current hour out of the window, so the message is not held. The test fails whenever it runs at xx:59 MSK. The run reached it at about 01:59 MSK.
- **Evidence:** the same test passed in the first full run (a different minute) and passed alone at 23:18 UTC (`1 passed`). Phase 11 changed nothing in the Telegram CLI or in this test.
- **Suggested fix:** drop the minute-59 shift (a window `[h, h+2)` still holds the next hour), or freeze the clock with time-machine as the other wall-clock tests do.
