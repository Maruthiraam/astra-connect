# Final release evidence — 29 December 2026

This directory holds new verification from the final-release task. Historical evidence elsewhere is not relabeled as a new pass.

- Start time: 12:24 IST; submission target supplied by the operator: 29 December, 23:59 IST.
- Working branch: `release/final-20261229`, branched from `b999129` without discarding pre-existing changes.
- Public repository: anonymous HTTP 200 and `Public` label observed on https://github.com/Maruthiraam/astra-connect.
- Final form: https://tally.so/r/GeLR4p responded HTTP 200; page 1 states one submission per team by the team leader and “Dec 30, 12:00 AM IST.” Use the earlier 23:59 operator deadline.
- Official Sarvam references retrieved successfully: Saaras `saaras:v4`, chat `sarvam-105b`, and TTS `bulbul:v3` remain documented models. STT accepts `unknown` automatic detection; TTS accepts 11 language codes and uses `language_code`.
- Initial secret-pattern scan covered 250 local Git blobs/worktree files. Two matches were explicit mock-fetch fixtures in historical `web-tests/sarvam.test.mjs`, not identified production credentials. This heuristic is not proof of absence. Final exact-key/history checks remain required before publishing.
- Docker: CLI installed; `docker compose` is unavailable. Engine socket attempt failed with OS permission denied. No container build/start pass is claimed; native ROS takes priority.
- No new paid infrastructure, credit purchase, final form submission or video upload has been performed.

Test results will be recorded as PASS, FAIL, BLOCKED or NOT TESTED. Synthetic speech tests cannot establish human-microphone or audible-playback acceptance.
