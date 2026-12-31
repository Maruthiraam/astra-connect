# Astra Connect

Sarvam Year-End Hackathon · Open Initiative.

A simulation-first, approval-gated multilingual human–robot mission coordinator. Instead of translating speech directly into motor commands, Astra Connect compiles natural-language requests into a strictly validated mission proposal, previews deterministic robot assignments, requests explicit human approval, and executes collision-checked A\* navigation across two simulated robots (`R1` Scout and `R2` Support).

Astra Connect runs in two clearly separated modes:
1. **Standalone 2-D grid simulation** (`connect.py`) — zero external dependencies, works even if ROS 2 or Gazebo is not installed.
2. **Optional ROS 2 Humble + Gazebo Classic 11 integration** (`ros2_ws/src/astra_connect_sim`) — two namespaced differential-drive mobile robots with 2-D LiDAR, Gazebo arena matching the grid geometry, dynamic obstacle spawning, RViz2 visualization, and live telemetry bridged back to the dashboard.

This repository is simulation-only and does **not** drive physical robot hardware.

## Final release and public preview

- **Functional local application:** this `release/final-20261229` branch runs the Python dashboard, genuine Sarvam APIs and optional ROS 2/Gazebo/RViz2 stack. Use the local application for live speech-to-robot footage.
- **Public preview:** https://astra-connect.vercel.app is the existing, separate browser-only demonstration. It remains unchanged. Its offline presets are not live Sarvam and do not control the local Gazebo fleet.
- **Submission:** [SUBMISSION.md](SUBMISSION.md) contains the current final-form fields and honest readiness checklist. [DEMO_SCRIPT.md](DEMO_SCRIPT.md) contains the two-minute recording sequence and launch commands.
- **Current verification:** see [TEST_RESULTS.txt](TEST_RESULTS.txt) and [recovery evidence](evidence/RECOVERY_20261231.md). Historical results below are dated, not substitutes for current human microphone and audible-playback acceptance.
- **Voice acceptance remains a human gate:** support in API request schemas and mocked tests does not prove speech recognition accuracy in every language or audible playback. Offline presets, typed live-provider calls, synthetic recordings and genuine microphone tests are separate evidence classes.

---

## System architecture

```mermaid
flowchart LR
    OP["Operator\n(Browser UI / Voice)"] -->|HTTP + CSRF token| SRV["connect.py\nLocalhost Server"]
    SRV -->|audio · language_code=unknown| STT["Saaras v4\nAuto-Detect STT"]
    SRV -->|text · lang=auto| LLM["Sarvam 105B\nStructured Mission Plan"]
    SRV -->|status text · detected lang| TTS["Bulbul v3\nText-to-Speech (11 langs)"]
    LLM --> VAL["Strict Schema Validator\n(mission, zone, robot_count,\nrobot_selection, return_to_origin,\nsummary, detected_language)"]
    VAL --> APPR["Human Approval Gate\n(Shows Selected Robot(s) +\nApprove / Reject / E-STOP)"]
    APPR --> CTRL["mission.py\nDeterministic Fleet Controller (A*)"]
    CTRL --> DASH["index.html\nMission Control Dashboard"]
    CTRL <-->|optional HTTP bridge| BR["dashboard_bridge\n(ROS 2 Node)"]
    BR <--> NAV["mission_navigator\n(ROS 2 Node)"]
    NAV <--> GZ["Gazebo Classic 11\n/r1 & /r2 Diff-Drive + LiDAR"]
    NAV --> RVIZ["RViz2\nTF, Scans, Paths, Zones"]
```

## Sarvam AI integration

```mermaid
flowchart TD
    MIC["Browser MediaRecorder\n(up to 15s, auto-detect)"] -->|POST /api/transcribe\nX-Language: unknown| SAARAS["saaras:v4\nmode=transcribe · auto-detect"]
    SAARAS --> TXT["Editable Transcript +\nDetected Language Badge"]
    TXT -->|POST /api/plan\n(auto or explicit language hint)| S105B["sarvam-105b\nstrict JSON schema"]
    S105B --> SCHEMA{"Valid mission & robot\nselection invariants?"}
    SCHEMA -->|none / ambiguous / invalid| CLAR["Clarification Banner\n(Approval Disabled)"]
    SCHEMA -->|valid executable| PREVIEW["Mission Preview\n+ Pinned Robot Assignment\n(R1 only | R2 only | R1 & R2)"]
    PREVIEW -->|Approve & Deploy| EXEC["Fleet Controller / ROS 2 Navigator"]
    EXEC -->|Verified Snapshot| BULBUL["bulbul:v3 (shubh, WAV)\nDetected-Language Feedback\n(en-IN fallback if unsupported)"]
```

- **Automatic detection by default, optional language hint:** the dashboard offers Auto and 11 explicit language choices, while retaining a separate read-only detected-language indicator. Record up to 15 seconds, play the actual recording back locally, review the recognized transcript, then compile. Microphone denial/device failures are explained explicitly.
- **Opt-in spoken feedback:** enable “Speak mission status changes” for Bulbul responses to observed Running/Paused/Completed/Blocked/Held transitions, or use “Speak fleet status” explicitly. The option is off by default, uses credits, does not retry automatically, and discards responses made stale by safety actions or changed telemetry.
- **Saaras v4 (STT):** passes `language_code="unknown"` for automatic detection across 23 Sarvam BCP-47 codes (22 Indian languages + `en-IN`), returning `transcript`, `language_code`, and `language_probability`.
- **Sarvam 105B (Planning):** the restored bounded tool-calling interpreter receives measured world state and mission memory, resolves robot assignments and returns a validated proposal. It is prompted for native scripts, transliteration and code-mixed commands across the supported languages; this is not an accuracy guarantee. A compilation can make up to eight reasoning requests plus one strict-schema fallback. Every proposal still requires approval.
- **Bulbul v3 (TTS):** speaks verified fleet status in the detected language across all 11 supported Bulbul v3 codes (`en-IN`, `hi-IN`, `bn-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `od-IN`). Unsupported detected languages fall back safely to `en-IN` with explicit response headers (`X-Spoken-Language`, `X-Language-Fallback`).

## ROS 2 topic architecture

```mermaid
flowchart LR
    DASH["connect.py\n:8770"] <-->|"GET /api/state\nPOST /api/ros/heartbeat"| BR["astra_dashboard_bridge"]
    BR -->|"/astra_connect/mission_cmd\n(std_msgs/String JSON)"| NAV["astra_mission_navigator"]
    BR -->|"/astra_connect/estop\n(std_msgs/Bool)"| NAV
    BR -->|"/astra_connect/pause\n(std_msgs/Bool)"| NAV
    BR -->|"/astra_connect/obstacle_cmd\n(std_msgs/String JSON)"| NAV
    BR -->|"/astra_connect/reset_cmd\n(std_msgs/Empty)"| NAV
    NAV -->|"/astra_connect/fleet_status\n(std_msgs/String JSON)"| BR
    NAV -->|"/r1/cmd_vel, /r2/cmd_vel\n(geometry_msgs/Twist)"| GZ["Gazebo Classic 11\n/r1 & /r2"]
    GZ -->|"/r1/odom, /r2/odom\n(nav_msgs/Odometry)"| NAV
    GZ -->|"/r1/scan, /r2/scan\n(sensor_msgs/LaserScan)"| NAV
    NAV -->|"/r1/planned_path, /r2/planned_path\n(nav_msgs/Path)"| RVIZ["RViz2"]
    NAV -->|"/astra_connect/zones\n(visualization_msgs/MarkerArray)"| RVIZ
```

Legacy read-only telemetry bridge (`ros_telemetry.py`) remains available and publishes `/astra_connect/state`, `/astra_connect/r1/pose`, and `/astra_connect/r2/pose`.

---

## Mission semantics & language-independent robot selection

Sarvam 105B returns a strict, language-independent structured mission with: `mission`, `zone`, `robot_count` (`0`/`1`/`2`), `robot_selection` (`nearest`/`r1`/`r2`/`both`/`active`/`none`), `return_to_origin` (`bool`), `summary`, and `detected_language`. The backend resolves concrete `selected_robots` (`["R1"]`, `["R2"]`, or `["R1", "R2"]`) from live Gazebo poses (when connected) and pins them into the approved command displayed before execution and dispatched to ROS 2.

| Mission | Allowed `zone` | `return_to_origin` | Behavior |
|---|---|---|---|
| `survey` | `all`, `north`, `south`, `center` | `false` | Visit destination waypoint and remain there. |
| `round_trip` | `all`, `north`, `south`, `center` | `true` | Visit destination, then return each assigned robot to its own position captured at approval. |
| `return` | `all` | `false` | Selected robot(s) (`r1`, `r2`, or `both`) return directly to fixed bases `(1,1)` / `(1,6)`. |
| `return_origin` | `all` | `true` | Selected robot(s) (`r1`, `r2`, `both`, or `active` from the last destination mission) return directly to captured mission origins (rejected after reset). |
| `pause` | `all` | `false` | Pause active robot(s) without dropping goals or captured origins. |
| `hold` | `all` | `false` | Stop selected robot(s) immediately; single-robot hold keeps the other robot's mission intact. |
| `resume` | `all` | `false` | Continue a paused or blocked mission from current positions (blocked while E-STOP is latched). |
| `replan` | `all` | `false` | Recompute obstacle-aware A\* paths for active robots without dropping goals or releasing pause. |
| `none` | `all` | `false` | Ambiguous, negated, unsupported, or unsafe request — cannot be approved; asks for clarification. |

### Robot-selection policy (enforced identically across all languages)
- `r1`: controls **only R1** (`robot_count=1`); R2 stays stationary (`cmd_vel = 0`).
- `r2`: controls **only R2** (`robot_count=1`); R1 stays stationary (`cmd_vel = 0`).
- `nearest`: controls **exactly 1 robot** (`robot_count=1`) — shortest reachable A\* path to the target zone, Manhattan-distance fallback, deterministic tie-break `R1`.
- `both`: controls **both R1 and R2** (`robot_count=2`; `R1 -> north (10,1)`, `R2 -> south (10,6)`).
- `active`: applies `pause`, `resume`, `replan`, or `return_origin` to currently assigned / last-origin robot(s) (`robot_count=0`).
- **Never silently expands:** single-robot requests with `zone="all"` or unspecified destination, and dual-robot requests targeting a single-cell zone, are rejected for clarification.
- **Emergency Stop (`POST /api/estop`)** is latched, bypasses busy UI/API calls, invalidates in-flight compiles, halts both robots, and refuses `resume`/`replan` until an explicit new mission or reset.

---

## Installation & quick start

### One-command startup (recommended)

[start_astra.sh](start_astra.sh) checks dependencies, picks an available localhost port starting at `8770`, waits for dashboard readiness, automatically launches ROS 2 Humble + Gazebo Classic 11 + RViz2 + `dashboard_bridge` when built (or falls back to standalone 2-D grid if unavailable or headless), and cleanly shuts down only its own process group on `Ctrl+C`:

```bash
cd ~/Projects/astra-connect
./start_astra.sh              # Offline demo + ROS 2 / Gazebo / RViz2 (if installed)
./start_astra.sh --standalone # Standalone 2-D grid only (no ROS 2/Gazebo)
./start_astra.sh --no-gui --no-rviz  # Headless Gazebo (gzserver only)
```

For live Sarvam mode, configure the ignored local `.env` through hidden terminal input (owner-only mode `0600`; existing files are never overwritten):

```bash
python3 tools/configure_sarvam.py
export GAZEBO_MASTER_URI=http://127.0.0.1:11366
export GAZEBO_MODEL_DATABASE_URI=""
./start_astra.sh --live --ros --port 8787 --domain 66
```

Open the URL printed by the launcher; it chooses a free port if necessary. Gazebo and RViz2 require a desktop display. On a headless machine add `--no-gui --no-rviz`. Never launch another stack over a running recording session. No credit purchase is performed.

**Bound paid testing before launch:** set `export SARVAM_MAX_CALLS=6` only after approving that allowance (or `0` to prohibit provider requests). The backend reserves one count before each outbound STT, reasoning or TTS request, including failed/uncertain attempts, and rejects excess requests locally. The limit is thread-safe, shared across endpoints, and resets on process restart; it is not a durable account-wide billing limit. Unset means no local cap. Direct startup also accepts `python3 connect.py --sarvam-max-calls 6`. Leave automatic spoken feedback off for a bounded test; one compilation is not necessarily one paid request.

Alternatively, use a key only in the launcher environment (never put its value in command history, commits, screenshots or chat):

```bash
read -rsp "Sarvam API key (hidden; not saved): " SARVAM_API_KEY; printf '\n'
SARVAM_API_KEY="$SARVAM_API_KEY" ./start_astra.sh --live --ros --port 8787 --domain 66
unset SARVAM_API_KEY
```

Use **one controlling dashboard and one bridge per ROS domain**. To switch between offline and live provider modes, stop the owned launcher with Ctrl+C, then relaunch with `--demo` or `--live`. Do not attach a second control bridge: its independent heartbeat could mask loss of the first controller. On a live server, the dashboard's **Use offline presets** checkbox exercises ROS without spending Sarvam credits.

When ROS 2 / Gazebo is connected, **Gazebo telemetry is the authoritative source of truth** on the dashboard (`authoritative_source: "ros2_gazebo"`). Standalone grid ticking pauses automatically, and dashboard actions (`approve`, `pause`, `resume`, `replan`, `obstacle`, `estop`, `reset`) are dispatched via the token-protected `/api/ros/commands` queue through `dashboard_bridge` → `mission_navigator` → `/r1/cmd_vel` & `/r2/cmd_vel`. After any ROS connection, losing telemetry **never falls back to standalone simulation**. It blocks execution, clears pending approvals/stale queued motion, preserves only explicitly stale internal poses, and requires restored telemetry plus Reset. The dashboard hides unavailable live poses instead of showing imaginary movement. The navigator separately requires an authenticated dashboard lease renewed through the bridge; after 3 seconds without it, a steady-clock watchdog stops both robots and clears goals even if Gazebo time is paused. Reconnection alone does not resume motion.

### Manual standalone dashboard (Ubuntu 22.04, Python 3.10+)

No package installation is required:

```bash
cd ~/Projects/astra-connect
python3 connect.py --demo
```

Open `http://127.0.0.1:8770`. If the port is busy, pass `--port 8771`.

### Building the optional ROS 2 Humble + Gazebo Classic 11 workspace

Requires ROS 2 Humble, `ros-humble-gazebo-ros-pkgs`, `ros-humble-rviz2`, `ros-humble-robot-state-publisher`, `ros-humble-xacro`, `ros-humble-tf2-ros`, `ros-humble-nav-msgs`, `ros-humble-visualization-msgs`, and `colcon`.

```bash
source /opt/ros/humble/setup.bash
cd ~/Projects/astra-connect/ros2_ws
colcon build --symlink-install
source install/setup.bash
```

---

## Demonstration instructions

Use [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for the current two-minute live recording sequence and [SUBMISSION.md](SUBMISSION.md) for the final form. [STRANGER_TEST.md](STRANGER_TEST.md) preserves the earlier checkpoint's uncoached-user protocol; its historical two-call allowance and older form/deadline are not the final submission instructions.

---

## Verified test results

Full recording readiness log and JSON evidence live in [evidence/RECORDING_READINESS.md](evidence/RECORDING_READINESS.md).

### December 28 resumption — historical physics evidence

Starting from pushed commit `b999129`, with no rebuild:
- Fixed the ROS dashboard bridge dropping `active_robots` from heartbeats. Completed single-robot missions now retain the correct selection for an approved return-to-origin request.
- Reproduced **0.1340 m idle drift over 120 seconds** with the iterative ODE solver; retained the failed report in [evidence/resume_gazebo_baseline.t7zscu6o/report.json](evidence/resume_gazebo_baseline.t7zscu6o/report.json).
- Switched only the ODE solver from `quick` to `world` (direct solver), keeping timestep, collision geometry, controller, approval and safety semantics unchanged. The existing symlink installation loads the change on simulator restart, without building.
- [Post-fix Gazebo evidence](evidence/resume_gazebo_direct_solver.cta3nkpb/report.json): R1-only north round trip and R2-only south round trip both passed. The unselected robot received zero velocity commands, no goal, and had **0.000 m displacement at dashboard millimetre resolution** in each run. Return errors were **0.2112 m / 0.2106 m**, within the 0.30 m acceptance threshold.
- A **180-second post-mission Ready hold** measured **0.000 m drift and 0.000 rad yaw change** at dashboard resolution for both robots. Gazebo world/dashboard disagreement was at most **0.000217 m**. This is a bounded observation, not a promise of mathematically exact or indefinite immobility.
- Regression evidence: **83 Python/ROS tests passed without skips** after the bridge fix; **19 affected ROS/config tests passed** after the final physics edit; **21 dashboard tests passed**. See `evidence/resume_regression_python_final.txt`, `evidence/resume_physics_regression.txt`, and `evidence/resume_regression_dashboard.txt`.
- **Live human speech, current Sarvam model behavior, audible Bulbul playback and the actual Stranger Test still require operator interaction.** Offline physics checks and mocked API tests do not establish those results. That earlier session used a two-call planning allowance. The final-release task separately authorizes genuine testing against existing credits; no additional credits are purchased.

### Offline automated regression suite (ROS 2 Humble sourced, mocked Sarvam)

```bash
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
python3 -B -m unittest -v test_sarvam test_connect test_mission test_ros_navigator test_ros_config test_setup
node --test test_dashboard.js
```

- **Python + ROS 2 suite at `b999129` (historical):** **82 passed, 0 failed, 0 skipped** (covers strict JSON schema, auto language detection across 23 STT / 11 TTS codes, `robot_count`/`robot_selection`/`return_to_origin` invariants, single-robot vs dual-robot assignment, active `return_origin`, single-robot `hold`, obstacle replanning, in-flight safety invalidation, CSRF/Host checks, and ROS 2 coordinate/URDF/RViz contracts).
- **Dashboard JS suite at `b999129` (historical):** **21 passed, 0 failed** (covers removed language dropdown, exact placeholder, auto-detect transcription/planning, selected-robot preview, and safety cancellation/cleanup of async planning, mic, and audio).

### Live Sarvam 105B + Gazebo Classic 11 / RViz2 verification (pre-schema-upgrade baseline)

Recorded in [evidence/live_sarvam_call1.json](evidence/live_sarvam_call1.json) and [evidence/live_sarvam_call2.json](evidence/live_sarvam_call2.json) on `http://127.0.0.1:8787` with `ROS_DOMAIN_ID=66`:
- **Call #1 (`en-IN` round trip, non-preset):** `"Please send both robots to inspect the north and south zones and then come back to where they started."` → HTTP 200 in **0.33 s**, `round_trip / all`. Both robots moved (`R1: 8.802 m`, `R2: 8.614 m`), mid-flight Pause/Resume held `0.0 m` drift over 3 s, destination errors `R1 0.2141 m / R2 0.2062 m`, return-to-origin errors `R1 0.2116 m / R2 0.1876 m`, post-completion 5 s drift `R1 0.0 m / R2 0.0071 m` (`Completed`). *(Note: prior to the auto-language prompt update, Sarvam returned a Tamil summary string for this `en-IN` call.)*
- **Call #2 (`hi-IN` single-robot dispatch + E-STOP latch, non-preset):** `"कृपया सबसे पास वाले रोबोट को केंद्र क्षेत्र में भेजें।"` → HTTP 200 in **0.39 s**, `survey / center`, accurate Hindi summary. Closest robot `R1` moved `0.615 m` while `R2` stayed standby (`0.006 m`). E-STOP latched `Held`; `Resume` refused (`"Resume blocked: EMERGENCY STOP is latched."`, 3 s drift `R1 0.0 m / R2 0.004 m`); `Reset` returned cleanly to `Ready`.

### Live Gazebo/RViz2 robot-selection verification (post-fix, 0 paid calls)

Recorded in [evidence/robot_selection_gazebo.json](evidence/robot_selection_gazebo.json):
- **Ambiguous single-robot `zone="all"`:** **PASS** — rejected (`status: Ready`, zero motion).
- **`R1` only → `north` round trip:** `active_robots: ["R1"]`, `R1` moved **9.125 m** (dest err `0.2138 m`, return err `0.2011 m`); unselected `R2` had no goal (`cmd_vel = 0`) with **0.0721 m** residual ODE idle creep during the ~65 s trip (flagged by the script's strict `0.05 m` threshold).
- **`R2` only → `south` round trip:** **PASS** — `active_robots: ["R2"]`, `R2` moved **8.381 m** (dest err `0.2128 m`, return err `0.2013 m`); unselected `R1` drift **0.0179 m**.
- **Dual-robot `both` → `all` round trip:** **PASS** — `active_robots: ["R1", "R2"]`, `R1` moved **9.057 m** (return err `0.2147 m`), `R2` moved **8.279 m** (return err `0.2010 m`).

### Stability & visualization evidence

- **120-second Ready hold** after direct wheel-velocity and ODE contact-solver tuning ([evidence/recording_stable_hold.33r9dsv5/report.json](evidence/recording_stable_hold.33r9dsv5/report.json)): zero `cmd_vel`, max drift **R1 0.0091 m, R2 0.0023 m**, Gazebo world-to-dashboard agreement **≤ 0.00052 m**.
- **RViz2 runtime harness** ([evidence/recording_rviz.txt](evidence/recording_rviz.txt)): both RobotModels loaded (6 links each), valid rendered frame, zero display errors.

### Checkpoint 2 live Sarvam API smoke test (`15/15` passed — baseline)

Recorded previously in [LIVE_VERIFICATION.json](LIVE_VERIFICATION.json) using synthetic Bulbul speech.

---

## Known limitations

- **Simulation only:** no physical robot hardware is operated or claimed.
- **Post-upgrade live Sarvam verification:** the newly added `robot_count`/`robot_selection`/`return_to_origin`/`detected_language` Sarvam 105B schema, Saaras v4 `language_code="unknown"` auto-detection, and Bulbul v3 auto-language TTS fallback were verified with mocked HTTP/unit tests to conserve paid API credits (not yet re-run against the live Sarvam APIs).
- **Live human microphone/STT/TTS rehearsal** has not been performed in this session.
- **Physics observation window:** historical iterative-solver idle creep was reproduced and addressed with the direct ODE solver. The latest 180-second hold and both single-robot runs showed no drift at dashboard millimetre resolution; longer holds and arbitrary configurations are not guaranteed. Do not hide unexpected movement with pose resets or fabricated telemetry.
- **Offline mode** uses strict whole-sentence curated presets (not AI); live mode is required for arbitrary multilingual instructions.
- **Sequential A\*** is not a globally optimal multi-agent planner; deadlocked configurations stop safely as `Blocked` and may require `Replan` or `Reset`.
- **Localhost server** is intended for local demonstration only, not public internet deployment.

---

## Agentic Multi-Robot Intelligence Upgrade

ASTRA Connect has been upgraded from a fixed-template command translator into a context-aware agentic mission orchestration system:

- **Structured World Model (`world_model.py`):** Continuously tracks per-robot capabilities, pose, orientation, original position, current/previous destinations, planned trajectory, velocity, battery level, connection status, sensor availability, obstacles, mission progress, and safety states (`paused`, `stopped`, `blocked`, `emergency_stop`, `stalled`). Explicitly tags telemetry provenance as `measured`, `simulated`, `estimated`, or `unavailable` (never fabricating battery or sensor values).
- **Persistent Contextual Mission Memory (`mission_memory.py`):** Persists per-robot current/previous destinations, conversation history, mission lifecycle (`proposed`, `approved`, `executing`, `completed`, `failed`, `cancelled`), and an undo snapshot stack across consecutive commands and restarts, reconciling with live ROS 2 state on reconnect.
- **Bounded Sarvam Reasoning & Tool Calling (`sarvam_client.py`, `agent_tools.py`, `agent_planner.py`):** Supplies world state and mission memory to `sarvam-105b` with validated tools (`get_fleet_status`, `get_robot_state`, `get_destinations`, `get_map_info`, `select_robot`, `validate_path`, `plan_mission`, `assign_goals`, `coordinate_robots`, `pause_mission`, `resume_mission`, `cancel_mission`, `request_clarification`). Separates LLM reasoning from deterministic planning, validation, human approval, and execution.
- **Multi-Robot Planning & Cooperative Execution (`planner.py`, `mission.py`, `mission_navigator.py`):**
  - **Destination exchange:** Atomically snapshots both `R1` and `R2` destinations before modifying either robot (resolving cross-robot references such as Tamil `"ஆர் 1, ஆர் 2-வோட டெஸ்டினேஷனுக்கு போகணும். ஆர் 2, ஆர் 1-ஓட டெஸ்டினேஷனுக்கு போகணும்."`).
  - **Cooperative Space-Time A\*:** Avoids vertex and edge-swap collisions and resolves head-on deadlocks via deterministic yielding.
  - **Closed-loop execution:** `Observe → Interpret → Plan → Validate → Execute → Monitor → Evaluate → Replan` with bounded replanning (`MAX_REPLANS_PER_TASK = 5`), conditional assist (`if_r1_blocked`), failure task redistribution (`on_robot_failure`), cooperative area exploration, single-robot pause (`Pause R1 while R2 continues`), and safe compensating undo.
- **Latest Verification (current working tree):**
  - **Python + ROS 2 Humble suite (`python3 -m pytest test_ros_navigator.py test_ros_config.py test_mission.py test_connect.py test_sarvam.py test_agentic.py test_setup.py` with `/opt/ros/humble/setup.bash` sourced):** **147 passed, 0 failed, 0 skipped**. Includes navigation safety regression tests (LiDAR wait/bounded replan, empty-path guard after failed peer detours, unselected-robot yield exclusion, destination-swap cooperative navigation, fractional destination/return accuracy, conditional deadlock recovery, dashboard watchdog latch).
  - **Dashboard JS suite (`node test_dashboard.js`):** **47 passed, 0 failed**.
  - Full results: [TEST_RESULTS.txt](TEST_RESULTS.txt).

---

## Evidence classification

| Class | Meaning | Covered by | Example |
|-------|---------|------------|---------|
| **Verified** | Observed against genuine live ROS 2 Humble + Gazebo Classic 11 + RViz2 + dashboard telemetry | `recovery_20261231_ros_missions*.json`, `recovery_20261231_watchdog_final.json` | Round trip, survey, return-to-origin, pause/resume, E-STOP, dynamic obstacle + replan, pose agreement |
| **Simulated** | Deterministic local 2-D grid fleet, no ROS/Gazebo | `test_mission.py`, `test_connect.py` | Standalone `connect.py --demo` preview and execution |
| **Mocked** | Offline fixtures; no network, no paid Sarvam calls | `test_sarvam.py`, `test_dashboard.js` | Saaras/105B/Bulbul contracts, mic/audio, safety cleanup |
| **Unverified** | Requires human participation or live credits; not claimed | — | Human microphone capture, noisy STT accuracy, audible Bulbul playback, live model behavior after schema upgrade |

No production-readiness claim is made. This is a simulation-only hackathon prototype; it does not drive physical hardware.

---

## Sarvam API references

- Saaras v4: https://docs.sarvam.ai/api-reference/speech-to-text/transcribe
- Sarvam 105B: https://docs.sarvam.ai/api-reference/chat/chat-completions-v2
- Bulbul v3: https://docs.sarvam.ai/api-reference/text-to-speech/convert
