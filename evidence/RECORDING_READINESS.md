# Checkpoint 3 recording readiness — resumed 2026-12-28

## Current verdict: NOT READY TO RECORD the requested live speech demonstration

This section supersedes every readiness verdict and running-process claim in the December 27 archive below. **Live human microphone input, the current Sarvam schema/auto-language integration, audible Bulbul output and the actual friend's Stranger Test remain unverified.** No user feedback or successful speech test is inferred from automated checks.

### Checkpoint and environment

- Started from clean commit `b9991291542df4afe0ff4d8970a53c43ca05ea7d` on local `dev/post-checkpoint2`. `git ls-remote` confirmed both GitHub `main` and `dev/post-checkpoint2` pointed to that commit at inspection. The user reports both GitHub Actions runs passed; this resumption has not independently inspected those runs.
- Disk check: **29 GB available**, 70% used. No project build, package installation or user-file deletion was performed.
- No demonstration processes were running initially. Started the existing symlink-installed ROS 2 Humble / Gazebo Classic / RViz2 stack on domain `66`, Gazebo master `http://127.0.0.1:11366`, with the offline dashboard at `http://127.0.0.1:8786`.
- Initial sandbox launch failed to connect the GUI to `DISPLAY=:1`, and the isolated verifier could not discover ROS topics. Those attempts are not passes. Restarting the owned stack with host desktop/DDS access succeeded; both GUI processes remained running, RViz2 reported OpenGL 4.6, and the host ROS graph verifier passed for both robots' models, TF, odometry, joints, LiDAR and arena markers.
- No existing RViz verification binary was present at its historical `/tmp` location. It was **not rebuilt**. The old render-harness pass below is historical, not a new rendered-view assertion. The operator must still confirm both visible RobotModels/scans and absence of persistent display errors.
- Live dashboard port `8787` requires the operator's hidden-key entry and a bridge to this stack. No key was read, requested in chat, stored or disclosed by this work.

### Necessary fixes and actual measurements

1. **Selected-robot metadata:** `dashboard_bridge.py` omitted `active_robots` from heartbeat payloads. A new regression reproduced the missing field, and the bridge now forwards it. Live post-fix checks proved an active return-origin preview after completion preserves `R1` only or `R2` only. No human-approval gate, CSRF/Host validation, E-STOP behavior or motion controller was removed or relaxed.
2. **Demonstration-impacting idle drift:** [baseline report](resume_gazebo_baseline.t7zscu6o/report.json) and adjacent raw telemetry. Both single-robot missions completed, but the subsequent 120-second hold failed: R1 drifted **0.0090 m**, R2 **0.1340 m**, despite zero commands. The aggregate report is correctly `passed: false`.
3. **Physics correction:** changed the supported ODE solver type from iterative `quick` to direct `world`, preserving 0.001 s timestep, geometry, controller and safety semantics. Restarted the simulator to load the source-linked asset; no build or runtime pose pinning/teleportation was used.
4. **Post-fix verification:** [direct-solver report](resume_gazebo_direct_solver.cta3nkpb/report.json) and raw telemetry:
   - R1-only north round trip: **57.97 s**, maximum displacement **8.7900 m**, destination error **0.2073 m**, origin error **0.2112 m**; R2 had no goal, zero commands and **0.000 m measured displacement**.
   - R2-only south round trip: **41.64 s**, maximum displacement **8.7940 m**, destination error **0.2042 m**, origin error **0.2106 m**; R1 had no goal, zero commands and **0.000 m measured displacement**.
   - Both showed `outbound → returning → done`. Both completed-mission return-origin previews retained exactly the selected robot.
   - **180-second Ready hold:** both robots had zero commands and **0.000 m drift / 0.000 rad yaw change at dashboard resolution**. World/dashboard pose disagreement was at most **0.000217 m**; world/odom disagreement at most **0.00000476 m**. This does not assert mathematically zero movement or indefinite stability.
5. **Obstacle and safety run:** [resume_obstacle_safety.json](resume_obstacle_safety.json) passed with both robots returning to fractional captured origins, two obstacle replans, populated ROS paths, **0.000 m Pause drift**, and **0.000 m E-STOP drift**. Resume remained `Held` after E-STOP. Return errors were **R1 0.211 m / R2 0.208 m**.

### Regression evidence

- [Full Python/ROS run](resume_regression_python_final.txt): **83 passed, no skips**, after the bridge fix.
- [Affected ROS/config run](resume_physics_regression.txt): **19 passed, no skips**, after the final physics edit.
- [Dashboard run](resume_regression_dashboard.txt): **21 passed, no failures or skips**.
- `resume_regression_python.txt` retains a failed test invocation from outside the project: `.py` arguments were interpreted as module attributes. It ran no real test cases and is not counted as a pass; the corrected module-name invocation produced the full passing report above.
- All Sarvam boundary tests are mocked and establish request/validation behavior, **not live language accuracy**.

### Paid-call ledger and remaining recording gates

- **Live Sarvam 105B planning calls made by this resumption: 0 of 2.** Offline preset calls above do not contact Sarvam. No third live planning call is authorized. Treat a failed/uncertain paid attempt as spent unless billing evidence establishes otherwise.
- Await secure local key setup, two real spoken tests in the operator's chosen language/code mix, review of the unedited Saaras transcript and automatic language detection, human approval of the exact single-robot round-trip plans, measured live execution, and audible Bulbul playback.
- Keep the live and offline modes visibly distinct. Do not substitute synthetic speech, mocked API responses, an offline preset or an agent's test for a human microphone test or the stranger's feedback.
- Use [STRANGER_TEST.md](../STRANGER_TEST.md) for exact demonstration instructions, recording order and the form-field checklist. Ask the friend for consent and let them try without a tutorial. Record any help actually given.
- The saved Checkpoint 3 PDF lists **December 27, 11:59 PM IST**; the current machine date is December 28. Confirm acceptance with the organizer. No recording upload or form submission has been performed here.

---

# Historical archive — December 27 (not current readiness)

## Historical scope and verdict

**Offline preset + live Gazebo demonstration: READY TO RECORD.**
**Live Sarvam 105B + Gazebo/RViz2 demonstration (`http://127.0.0.1:8787`): READY TO RECORD.** (Verified with exactly two paid Sarvam planning calls; zero key disclosure.)

Existing uncommitted application changes and historical evidence were preserved. No project rebuild, package installation, commit, or key disclosure was performed. Free disk space on `/` was **336 MB** at the check after verification (down from 407 MB); no files were deleted.

Running recording applications:
- Live Sarvam dashboard: `http://127.0.0.1:8787` (`demo: false`, `authoritative_source: ros2_gazebo`, bridged via `astra_dashboard_bridge_live` on `ROS_DOMAIN_ID=66`).
- Offline fallback dashboard: `http://127.0.0.1:8786` (`demo: true`, `authoritative_source: ros2_gazebo`, bridged via `astra_dashboard_bridge` on `ROS_DOMAIN_ID=66`).
- Gazebo Classic GUI and RViz2 (ROS domain `66`; Gazebo master `http://127.0.0.1:11366`).
- Do **not** click controls in both dashboards simultaneously, as both share the same Gazebo/RViz2 fleet. The fleet was reset to `Ready` after the final live check (no teleportation; R1 near `(1.05, 2.33)`, R2 near `(1.16, 6.35)`, no active goals or obstacles).

## Completed implementation

- Finished the interrupted browser handlers: Pause, Reset and E-STOP bypass busy planning, speech and microphone operations. Stale responses cannot restore discarded plans or overwrite newer UI state. Media resources are cleaned up.
- Added server-side in-flight plan invalidation on safety actions and serialized approval dispatch against E-STOP/reset.
- Made offline source selection explicit and enforced server-side, including on a live-capable server. The response labels its actual planning source.
- Completed Gazebo execution for the already-added `pause` and `return_origin` mission kinds. Pause/resume preserves destination goals, captured origins and round-trip semantics.
- Replanning a paused mission does not resume it, in either standalone or Gazebo mode.
- E-STOP clears goals and approvals; resume/replan cannot release it. Existing explicit-new-mission/reset recovery behavior remains.
- Applied direct wheel velocity targets and finer ODE contact solving (0.001 s timestep, 1000 Hz target, 100 solver iterations) after observing delayed idle drift. These settings are checked into the robot/world files; installed assets point to the source, so no rebuild is needed.

## Verified evidence

- Full Python/ROS suite: **69 passed, no skips** before the physics adjustment — `recording_regression_final.txt`.
- Browser-handler regression suite: **19 passed** — `recording_dashboard_tests.txt`.
- Final affected ROS/config regressions: **17 passed** after the physics adjustment — `recording_physics_regression.txt`. No unaffected tests were repeated after that configuration-only edit.
- Browser: typed English round-trip command, compiled, reviewed and approved through the actual dashboard; no console errors observed. Clear mode/source labels, examples, status, phases, telemetry and safety controls were inspected.
- Both robots completed destination-and-return missions, including two obstacle injections, precise fractional origins and consecutive missions. Initial obstacle round trip: R1 return error 0.210 m; R2 0.215 m — `recording_live_host.json`.
- Browser-approved and consecutive missions: `recording_browser.3hO6Cw/report.json` and adjacent telemetry.
- **Recovered task #66:** `recording_controls.uuIhGj/report.json`. Real natural-language pause, paused replan, resume, return-origin, E-STOP approval invalidation and refused resume/replan after E-STOP all passed; final reset to Ready passed.
- After direct wheel-setpoint adjustment: navigation/obstacles and safety again passed — `recording_direct_drive.json`, `recording_controls_stable.UVPpmS/report.json`.
- **Final contact-solver verification:** `recording_stable_hold.33r9dsv5/report.json`. Both destinations visited; return error **R1 0.206 m, R2 0.199 m**, within 0.30 m acceptance. A **120-second Ready hold** maintained zero linear/angular command velocities; maximum drift **R1 0.0091 m, R2 0.0023 m**. Gazebo world poses agreed with dashboard poses within **0.00052 m**. No pose teleportation or fabricated telemetry was used.
- RViz runtime harness: both RobotModels passed, six links per model, no display errors, valid actual rendered PNG — `recording_rviz.txt`; render `/tmp/astra-rviz-evidence.ToPlGW/render.png`. The existing RViz window remains open. The helper's small verification build was reused; the application workspace was not rebuilt.
- Gazebo application-only capture: `recording_gazebo.png` (before the final physics tuning).

- **Live Sarvam 105B call #1 of 2 (English round trip + Pause/Resume + safe stop):** `evidence/live_sarvam_call1.json`.
  - Prompt (`en-IN`, non-preset): `"Please send both robots to inspect the north and south zones and then come back to where they started."`
  - Result: HTTP 200 in **0.33 s**, `source: "sarvam"`, `mission: "round_trip"`, `zone: "all"`. *(Honest note: Sarvam 105B returned the summary string in Tamil despite `lang: "en-IN"`; mission/zone classification and execution were exact. Running server was left untouched so no key re-entry is required.)*
  - Gazebo execution: phases `outbound → returning → done` for both robots; max displacement **R1 8.802 m, R2 8.614 m**.
  - Mid-flight Pause/Resume (free buttons): status `Paused`, 3 s drift **R1 0.0 m, R2 0.0 m**, resumed to `Running`.
  - Destination error: **R1 0.2141 m, R2 0.2062 m**.
  - Return-to-origin error: **R1 0.2116 m, R2 0.1876 m**.
  - Post-completion 5 s hold drift: **R1 0.0 m, R2 0.0071 m**; final status `Completed`.
- **Live Sarvam 105B call #2 of 2 (Hindi single-robot dispatch + latched E-STOP + Reset):** `evidence/live_sarvam_call2.json`.
  - Prompt (`hi-IN`, non-preset): `"कृपया सबसे पास वाले रोबोट को केंद्र क्षेत्र में भेजें।"`
  - Result: HTTP 200 in **0.39 s**, `source: "sarvam"`, `mission: "survey"`, `zone: "center"`, accurate Hindi summary.
  - Gazebo execution: closest robot **R1** moved **0.615 m** toward `center`; **R2** stayed standby (**0.006 m**).
  - E-STOP button stopped the fleet immediately (`Held`); `/api/resume` was refused (`"Resume blocked: EMERGENCY STOP is latched."`, stayed `Held`, 3 s drift **R1 0.0 m, R2 0.004 m**).
  - Reset returned fleet to `Ready` cleanly (no teleportation; R1 `(1.051, 2.325)`, R2 `(1.159, 6.346)`).

### Failed attempts retained honestly

- `recording_live_ros.json`: sandbox verifier could not discover host ROS topics. Host X11/DDS verification subsequently succeeded.
- `recording_hold_120s.jqb93lan/report.json`: the first prolonged hold failed (3.1 cm drift), despite short stop checks passing. This prompted the contact-solver fix; the final 120-second hold passed.
- `recording_physics_final.bhlam1za/report.json`: a helper required every starting pose to be over 0.05 m from integer coordinates. R1 started near `(1,1)`, so that fixture assertion failed after an actual successful round trip. The completed motion was recovered from its raw telemetry, not repeated or misreported as a passing helper run; the final report explains this.

## Latest checkpoint — language-independent robot selection & auto-language upgrade

- **Structured mission schema (`mission.py`, `sarvam_client.py`, `commands.py`, `connect.py`, `mission_navigator.py`):**
  Every mission explicitly represents `mission`, `zone`, `robot_count` (`0`/`1`/`2`), `robot_selection` (`nearest`/`r1`/`r2`/`both`/`active`/`none`), `return_to_origin` (`true`/`false`), `selected_robots` (resolved `["R1"]`, `["R2"]`, or `["R1","R2"]`), `summary`, and `detected_language`.
  - Root cause fixed: the schema previously lacked `robot_count`/`robot_selection`, so single-robot commands that produced `zone="all"` unconditionally moved both robots.
  - Cross-field validation rejects single-robot `zone="all"` (never silently expands to both), rejects dual-robot single-zone targets, and enforces `robot_selection` consistency throughout outbound navigation, return-to-origin, pause, resume, replanning, and single-robot hold.
  - Deterministic `nearest` policy: shortest reachable A* path (Manhattan fallback, tie-break `R1`). Resolved at `/api/plan` from live Gazebo poses and pinned into the approved command sent to ROS 2.
  - Mission review card (`index.html`) now displays **Selected robot(s)** (`R1 only (r1)`, `R2 only (nearest)`, `R1 and R2 (both)`, etc.) and **Return to origin** (`Yes`/`No`) before approval.
  - Automatic language detection dropdown removal and placeholder (`"Speak or type your mission in any supported language..."`) preserved.
- **Full regression suite (ROS 2 Humble sourced, 0 paid calls):**
  - **82 passed, 0 failed, 0 skipped** (`test_sarvam.py`, `test_connect.py`, `test_mission.py`, `test_ros_navigator.py`, `test_ros_config.py`).
  - **21 passed, 0 failed** (`node --test test_dashboard.js`).
- **Live Gazebo/RViz2 verification (`evidence/robot_selection_gazebo.json`, 0 paid calls):**
  - Ambiguous single-robot `zone="all"` rejected (`status: Ready`, zero motion).
  - **Single-robot `R1` only → `north` round trip:** `active_robots: ["R1"]`, R1 moved **9.125 m**, dest err **0.2138 m**, return err **0.2011 m**. Unselected R2 received no goal (`cmd_vel=0`), with **0.0721 m** residual ODE idle creep during the ~65 s trip (flagged by the script's strict 0.05 m check).
  - **Single-robot `R2` only → `south` round trip:** **PASS**. `active_robots: ["R2"]`, R2 moved **8.381 m**, dest err **0.2128 m**, return err **0.2013 m**. Unselected R1 drift **0.0179 m**.
  - **Dual-robot `both` → `all` round trip:** **PASS**. `active_robots: ["R1", "R2"]`, R1 moved **9.057 m** (return err **0.2147 m**), R2 moved **8.279 m** (return err **0.2010 m**).
- **Disk space:** **29 GB free** on `/` (70% used).

## Exact fresh-launch commands

Applications are already running. Do not launch a duplicate stack during recording. For a future clean start from an ordinary desktop Bash terminal:

```bash
cd ~/Projects/astra-connect
export DISPLAY=:1
export GAZEBO_MASTER_URI=http://127.0.0.1:11366
export GAZEBO_MODEL_DATABASE_URI=""
./start_astra.sh --demo --ros --port 8786 --domain 66
```

Open the printed dashboard URL. Gazebo and RViz2 launch automatically. If 8786 is occupied, the launcher picks another available port and prints it. For live Sarvam on a fresh launch, enter the key off-camera and replace the last command with:

```bash
read -rsp "Sarvam API key: " SARVAM_API_KEY; printf '\n'
SARVAM_API_KEY="$SARVAM_API_KEY" ./start_astra.sh --live --ros --port 8786 --domain 66
unset SARVAM_API_KEY
```

Never put the key in source, command history, screenshots, a commit or chat. The command above records only the variable name in history, not the hidden input.

For a **live Sarvam dashboard alongside the already-running Gazebo/RViz2 stack** (already active on port `8787`; keep the key-entry terminal off-camera):

```bash
# Terminal 1: second ROS 2 bridge targeting port 8787 (already running)
source /opt/ros/humble/setup.bash
source ~/Projects/astra-connect/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=66
ros2 run astra_connect_sim dashboard_bridge --ros-args -r __node:=astra_dashboard_bridge_live -p dashboard_port:=8787

# Terminal 2: hidden key entry (already running)
bash ~/Projects/astra-connect/tools/start_live_dashboard.sh 8787
```

## Exact recording sequence and demonstration sentences

### Verified live Sarvam 105B sentences (use on `http://127.0.0.1:8787`)

1. **English round trip (`en-IN`):** `Please send both robots to inspect the north and south zones and then come back to where they started.` → `round_trip / all`.
2. **Hindi single-robot dispatch (`hi-IN`):** `कृपया सबसे पास वाले रोबोट को केंद्र क्षेत्र में भेजें।` → `survey / center` (closest robot moves; other stays standby).

Each sentence goes through **Compile mission → Review → Approve & deploy**. During recording, direct **Pause**, **Resume**, **Replan**, **EMERGENCY STOP**, and **Reset** buttons are instant and make **zero** paid Sarvam calls.

### Verified offline fallback sentences (use on `http://127.0.0.1:8786`)

These are **offline curated sentences controlling real Gazebo robots** (zero API calls):

1. `Visit the northern and southern zones, then return to your starting positions.`
2. `Pause the mission.`
3. `Resume the paused mission.`

Each sentence goes through **Compile mission → Review → Approve & deploy**. The direct Pause/Resume/E-STOP buttons do not need compilation or paid API calls. `Return to your starting positions.` and `Return both robots to base.` were also verified and have distinct meanings.

## Simple Stranger Test sequence

1. Ask a person who has not used the project for consent to record. Record the screen; keep key-entry terminals off-camera. The actual Stranger Test must be performed by that person, not replaced with these automated checks.
2. Show the dashboard's honest mode label and real Gazebo/RViz windows. Let the person use the visible examples without coaching.
3. They select Round trip, compile, review and approve. Show both robots moving and the synchronized dashboard paths/telemetry.
4. They use Pause, optionally Replan A* while paused, then Resume. Paused robots remain stopped; goals remain available.
5. Let the mission finish at its captured origins. Optionally start another preset mission and press EMERGENCY STOP; Resume must not restart it. Reset clears the demo state without teleporting robot poses.
6. Note where the stranger got stuck and one improvement prompted by that observation. Upload a short consented recording with an accessible link as requested by the checkpoint form.

## Remaining limits

Simulation only, not physical robot hardware. Live Sarvam 105B returned a Tamil summary string on the `en-IN` call #1 despite accurate `round_trip / all` classification (Hindi `hi-IN` call #2 returned an accurate Hindi summary); the live server was left running untouched so no key re-entry is required. Offline mode requires exact supported sentences. Live human microphone/STT/TTS verification has not been performed. Residual numerical drift is nonzero; the final observation window is 120 seconds, not an indefinite hold guarantee. Free disk space dropped to **336 MB** (`/` at 100% used): keep the screen recording short or save it to external storage/another volume; no existing user files were deleted.
