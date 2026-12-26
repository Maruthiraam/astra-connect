# Astra Connect — Checkpoint 2 submission draft

**Track:** Sarvam Year-End Hackathon · Open Initiative  
**Project:** Astra Connect — multilingual, approval-based simulated robot coordination

## Submission fields to fill before sending

- Team / participant name: **[add]**
- GitHub repository URL: **[add the actual repository URL after publishing]**
- Demo video URL: **[record/upload and add the actual URL]**
- Official Checkpoint 2 form/required attachments: **[confirm against the organizer's form]**

This is a prepared draft, not confirmation of publication or hackathon submission. The supplied workspace was not a Git repository; no remote repository, commit, push, or submission has been created by this work.

## Short project description — ready to paste

Astra Connect lets an operator coordinate two simulated robots through Indian-language text or speech. Saaras transcribes speech, Sarvam 105B converts intent into a bounded mission proposal, and the operator approves it before movement. A deterministic local controller assigns destinations and executes collision-checked A* routes. Missions can visit a destination and return to the robot's original position. A dashboard displays both robots, mission phases, obstacle-triggered replanning, and execution events. Bulbul reads back status derived from the simulated fleet state.

The prototype supports English, Tamil, Hindi, Kannada, Telugu and Malayalam, with a code-mixed/transliterated prompt. It separates language interpretation from execution and preserves human approval. An explicit offline preset mode provides a reproducible demonstration without API access.

## Checkpoint 2 progress

- Added `round_trip` without changing the three-field mission structure (`mission`, `zone`, `summary`).
- Fixed interpretation instructions so “go and come back” means destination → mission-start origin, not an immediate return to base.
- Added native-script and transliterated examples; unsupported/unclear requests remain non-executable.
- Both robots execute `all` missions: R1 visits north, R2 visits south, and each returns to its own captured origin.
- Preserved single-zone behavior: closest reachable robot executes; the other remains on standby.
- Added visible outbound/returning/done phases and an assignment explanation before approval.
- Demonstrated injected obstacle detection and A* replanning on outbound and return legs.
- Corrected Bulbul request language field and strengthened malformed-response, truncation, transport-error and WAV validation.
- Preserved survey, return-to-base, hold, pause/resume, reset, approval tokens, and the optional telemetry-only ROS bridge.

## Architecture

```text
Browser typed text / microphone
  → localhost Python server
  → Saaras transcription (voice only)
  → Sarvam 105B structured proposal
  → local schema validation → operator approval
  → Fleet assignment → A* navigation → destination → optional origin return
  → dashboard telemetry / Bulbul status speech
```

Python standard library backend, HTML/CSS/JavaScript dashboard, no required Python package installation. Sarvam authentication stays in the server environment, never in the browser. There are no motor commands.

## Verification evidence

### Automated offline tests

**39 tests passed**, including 140 obstacle-timing subcases, in the recorded local run. See [TEST_RESULTS.txt](TEST_RESULTS.txt).

Coverage includes both-robot completion, non-base round-trip origins, obstacles on both legs, collision and head-on-swap checks, blocked/resume behavior, one-way survey and return, pause/hold/reset, all 24 multilingual presets, local HTTP approval/cancel/expiry, and mocked API request/response contracts for Saaras, 105B and Bulbul. Mocked tests do not establish language accuracy.

Python compilation and dashboard JavaScript syntax checks passed. The GitHub workflow YAML parsed successfully; **remote GitHub Actions has not run**. The workflow is configured for Python 3.10 and 3.12.

### Live Sarvam smoke test

**15/15 checks passed**, recorded in [LIVE_VERIFICATION.json](LIVE_VERIFICATION.json):

- 105B round-trip interpretation for all six supported UI languages.
- Survey, return-to-base, hold and unknown-location refusal.
- Tamil single-zone round trip and Tamil/English code-mixed input.
- Bulbul v3 generated a valid Tamil WAV.
- Saaras v4 transcribed that synthetic speech.
- 105B interpreted the transcript and the controller completed the two-robot round trip with one injected obstacle (R1: 30 steps; R2: 22 steps).

These were actual API calls, not mocks. Speech was synthesized, not recorded from a human microphone. The evidence file contains only sanitized results, not keys, transcripts or audio. This is a smoke test, not a statistical language-quality benchmark.

### Browser demonstration

Exercised the offline dashboard in a managed browser: Tamil → Round trip → Compile → Approve → Inject obstacle → Completed. Both robots reached their origins (R1: 32 steps; R2: 22 steps in that run). Checked the rendered desktop layout. Console diagnostics showed only a missing optional favicon, not an application JavaScript exception.

## 2–3 minute demonstration script

1. **0:00–0:20 — Problem and scope.** “Astra Connect turns multilingual intent into a reviewed robot mission. This checkpoint is a two-robot grid simulation, not physical hardware.”
2. **0:20–0:45 — Interpretation and approval.** Start `python3 connect.py --demo`, choose Tamil, click Round trip, compile. Explain the exact-match offline preset label, the mission and assignments. Neither robot moves before approval.
3. **0:45–1:20 — Execution.** Approve and inject an obstacle early. Show the event, changed paths and both moving robots. Explain that obstacles are injected, not sensor-detected. Use pause/resume if useful.
4. **1:20–1:40 — Completion semantics.** Show the destination events, returning phases and both original positions. Distinguish round trip from return-to-base and single-zone standby behavior.
5. **1:40–2:20 — Sarvam.** If live access is available, restart without `--demo`, type `North zone ku poi thirumbi va.`, and review the proposed north round trip. Use Speak fleet status only after manually rehearsing audio. Otherwise show the sanitized live verification results and clearly label the current demonstration offline.
6. **2:20–2:45 — Evidence and next step.** Show `python3 -m unittest -v`, the live report, limitations and the next planned hardware/ROS validation phase.

Do not record a terminal containing a key. Do not claim that the offline preset demonstrates live AI. If a live call fails, show the failure and explicitly switch modes rather than concealing it.

## Limitations / next steps

- No physical robot, ESP32, Gazebo, sensor perception, real-world rescue result, or validated hardware integration.
- Optional ROS 2 bridge is unchanged and telemetry-only; runtime ROS 2 operation was not tested here.
- Human microphone capture, noisy speech recognition, pronunciation quality, and audible browser playback need a manual rehearsal.
- Model output still requires operator review; a strict schema does not guarantee correct intent.
- Sequential A* is not an optimal general multi-agent planner. Unsatisfiable routes stop as Blocked; reset may be required.
- Localhost demo server is not designed for public deployment.
- Broader language evaluation, user studies, production security and hardware/ROS validation are future work.

## GitHub preparation and final submission checklist

The source, README, tests, sanitized evidence and `.github/workflows/tests.yml` are ready to put into the intended repository. First confirm its URL and whether this is a new repository or an existing one; do not overwrite existing history or content.

Stage only this allowlist in the intended repository, not a blanket `git add .`:

```bash
git add .gitignore README.md CHECKPOINT_2.md connect.py commands.py mission.py sarvam_client.py ros_telemetry.py index.html test_mission.py test_connect.py test_sarvam.py verify_live.py TEST_RESULTS.txt LIVE_VERIFICATION.json .github/workflows/tests.yml
git diff --cached --check
git diff --cached
```

Review before committing/pushing. Environment files, audio recordings, keys and local agent metadata are ignored, but ignoring is not a complete secret scan. The active environment API key was checked against the prepared source/config/evidence files and was absent.

- [ ] Fill participant/team details and confirm the organizer's actual required fields.
- [ ] Manually rehearse microphone input and audio playback if showing them.
- [ ] Record a short, clearly labeled demo; upload and insert its real URL.
- [ ] Publish to the intended GitHub repository after reviewing the allowlist; insert the real URL.
- [ ] Observe GitHub Actions results; do not present the local run as remote CI.
- [ ] Submit the organizer's Checkpoint 2 form before the deadline and retain its confirmation.
