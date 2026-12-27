# Astra Connect

Sarvam Year-End Hackathon · Open Initiative.

A simulation-first, approval-gated multilingual human–robot mission coordinator. Instead of translating speech directly into motor commands, Astra Connect compiles natural-language requests into a strictly validated mission proposal, previews deterministic robot assignments, requests explicit human approval, and executes collision-checked A\* navigation across two simulated robots (`R1` Scout and `R2` Support).

Astra Connect runs in two clearly separated modes:
1. **Standalone 2-D grid simulation** (`connect.py`) — zero external dependencies, works even if ROS 2 or Gazebo is not installed.
2. **Optional ROS 2 Humble + Gazebo Classic 11 integration** (`ros2_ws/src/astra_connect_sim`) — two namespaced differential-drive mobile robots with 2-D LiDAR, Gazebo arena matching the grid geometry, dynamic obstacle spawning, RViz2 visualization, and live telemetry bridged back to the dashboard.

This repository is simulation-only and does **not** drive physical robot hardware.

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
    TXT -->|POST /api/plan\n(no manual lang dropdown)| S105B["sarvam-105b\nstrict JSON schema"]
    S105B --> SCHEMA{"Valid mission & robot\nselection invariants?"}
    SCHEMA -->|none / ambiguous / invalid| CLAR["Clarification Banner\n(Approval Disabled)"]
    SCHEMA -->|valid executable| PREVIEW["Mission Preview\n+ Pinned Robot Assignment\n(R1 only | R2 only | R1 & R2)"]
    PREVIEW -->|Approve & Deploy| EXEC["Fleet Controller / ROS 2 Navigator"]
    EXEC -->|Verified Snapshot| BULBUL["bulbul:v3 (shubh, WAV)\nDetected-Language Feedback\n(en-IN fallback if unsupported)"]
```

- **No manual language selector:** the dashboard removes the language dropdown and displays a read-only `Detected language` indicator. Input placeholder: `"Speak or type your mission in any supported language..."`.
- **Saaras v4 (STT):** passes `language_code="unknown"` for automatic detection across 23 Sarvam BCP-47 codes (22 Indian languages + `en-IN`), returning `transcript`, `language_code`, and `language_probability`.
- **Sarvam 105B (Planning):** extracts a language-independent structured mission directly from native scripts, Latin transliteration, and code-mixed phrases (English, Tamil, Hindi, Kannada, Telugu, Malayalam, Bengali, Marathi, Gujarati, Punjabi, Odia, and other Sarvam-supported languages), returning `summary` in the detected language.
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

For live Sarvam mode with hidden local key entry (never paste keys into files, commits, history, or screenshots):

```bash
read -rsp "Sarvam API key (hidden; not saved): " SARVAM_API_KEY; printf '\n'
SARVAM_API_KEY="$SARVAM_API_KEY" ./start_astra.sh --live --ros --port 8787 --domain 66
unset SARVAM_API_KEY
```

To attach a **live Sarvam dashboard on port `8787`** beside an already-running Gazebo/RViz2 stack (e.g. offline fallback on `8786`):

```bash
# Terminal 1: second ROS 2 bridge targeting port 8787
source /opt/ros/humble/setup.bash
source ~/Projects/astra-connect/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=66
ros2 run astra_connect_sim dashboard_bridge --ros-args -r __node:=astra_dashboard_bridge_live -p dashboard_port:=8787

# Terminal 2: hidden key entry for connect.py on port 8787
bash ~/Projects/astra-connect/tools/start_live_dashboard.sh 8787
```

When ROS 2 / Gazebo is connected, **Gazebo telemetry is the authoritative source of truth** on the dashboard (`authoritative_source: "ros2_gazebo"`). Standalone grid ticking pauses automatically, and dashboard actions (`approve`, `pause`, `resume`, `replan`, `obstacle`, `estop`, `reset`) are dispatched via the token-protected `/api/ros/commands` queue through `dashboard_bridge` → `mission_navigator` → `/r1/cmd_vel` & `/r2/cmd_vel`. When disconnected, the dashboard switches cleanly back to `Standalone 2-D grid`.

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

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for the complete 3-minute hackathon walkthrough covering multilingual speech input, mission compilation, human approval, autonomous navigation, dynamic obstacle replanning, return to origin, E-STOP, and localized voice feedback.

---

## Verified test results

Full recording readiness log and JSON evidence live in [evidence/RECORDING_READINESS.md](evidence/RECORDING_READINESS.md).

### Offline automated regression suite (ROS 2 Humble sourced, mocked Sarvam)

```bash
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
python3 -B -m unittest -v test_sarvam.py test_connect.py test_mission.py test_ros_navigator.py test_ros_config.py
node --test test_dashboard.js
```

- **Python + ROS 2 suite:** **82 passed, 0 failed, 0 skipped** (covers strict JSON schema, auto language detection across 23 STT / 11 TTS codes, `robot_count`/`robot_selection`/`return_to_origin` invariants, single-robot vs dual-robot assignment, active `return_origin`, single-robot `hold`, obstacle replanning, in-flight safety invalidation, CSRF/Host checks, and ROS 2 coordinate/URDF/RViz contracts).
- **Dashboard JS suite:** **21 passed, 0 failed** (covers removed language dropdown, exact placeholder, auto-detect transcription/planning, selected-robot preview, and safety cancellation/cleanup of async planning, mic, and audio).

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
- **Residual ODE idle creep:** while `cmd_vel` stays exact `0.0`, Gazebo ODE exhibits slow residual creep over long idle periods (passed `≤ 0.0091 m` in the 120 s hold check, but `R2` showed `0.0721 m` during `R1`'s ~65 s single-robot run and `~1.24 m` over ~16 minutes of idle simulation).
- **Offline mode** uses strict whole-sentence curated presets (not AI); live mode is required for arbitrary multilingual instructions.
- **Sequential A\*** is not a globally optimal multi-agent planner; deadlocked configurations stop safely as `Blocked` and may require `Replan` or `Reset`.
- **Localhost server** is intended for local demonstration only, not public internet deployment.

---

## Sarvam API references

- Saaras v4: https://docs.sarvam.ai/api-reference/speech-to-text/transcribe
- Sarvam 105B: https://docs.sarvam.ai/api-reference/chat/chat-completions-v2
- Bulbul v3: https://docs.sarvam.ai/api-reference/text-to-speech/convert
