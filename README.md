# ASTRA Connect

**Tell two robots what to do in an Indian language, check the plan, then approve it.**

ASTRA Connect is a multilingual, approval-gated mission coordinator for two **simulated** robots. A language model turns a request into a small, validated mission. A person approves it. Deterministic code then plans and drives the routes.

Built for the Sarvam Year-End Hackathon, Open Initiative track. **Simulation only: nothing here operates physical hardware.**

## Public browser demo — no installation

**[Launch ASTRA Connect → https://astra-connect.vercel.app](https://astra-connect.vercel.app)**

The public Vercel website is a separate, browser-only demonstration. No account, API key, Python, ROS 2 or software installation is required. Each visitor has an isolated simulation; it does not connect to the developer's robotics workspace or physical hardware.

### Your first mission

1. Open the website and select **Try demo**.
2. Click **Both robots · round trip**, or use the default builder and **Preview mission**.
3. Review the dashed routes and R1/R2 assignments. Neither robot moves yet.
4. Click **Approve & execute**. R1 Scout visits north and R2 Support visits south, then each returns to its captured starting position.
5. Try **Pause**, **Inject obstacle**, **Replan**, and **Resume**. **Emergency stop** latches motion off until **Reset**.

For an individual mission, choose **R1 · Scout only** or **R2 · Support only** and a destination. Uncheck **Return to starting position** to stay at the destination; after completion, **Return to origin** creates a new approval-gated return proposal. Labeled map zones select destinations. **Edit obstacles** lets you toggle eligible grid cells.

**Offline demo is free and deterministic, not AI.** It reuses 79 exact curated commands from `commands.py` and ports the standalone grid geometry and A* behavior from `mission.py`. Arbitrary/unsafe text is rejected rather than guessed. Once loaded, the simulator continues without network access; a fresh offline page load is not promised. Refreshing resets its in-memory state.

**Live Sarvam AI is disabled on the public deployment.** The separate server-side endpoint supports Saaras v4 auto-detect transcription, Sarvam 105B mission proposals, and Bulbul v3 voice feedback, but requires explicit owner configuration, private operator authorization, an exact HTTPS origin and durable shared request budgets. No paid calls were made for this deployment. See [live-mode security and configuration](docs/LIVE_SARVAM.md).

![Verified public ASTRA Connect website](docs/screenshots/desktop.png)

![Browser mission-control dashboard with approval-gated route preview](docs/screenshots/dashboard.png)

[Mobile arena screenshot](docs/screenshots/mobile.png) · [Deployment and verification details](docs/PUBLIC_WEB.md) · [Production HTTP evidence](docs/production-verification.json) · [Production browser-test evidence](docs/browser-verification.json)

### Key design contributions

- **Language proposes; humans authorize.** Structured mission validation and a visible approval gate separate interpretation from execution; the model never drives motors.
- **Explicit fleet assignment.** R1, R2, nearest or both, with no silent expansion of a single-robot request.
- **Deterministic, inspectable execution.** A* routes, obstacle replanning, captured-origin round trips, telemetry and an event log expose what the simulator actually does.
- **Free public access without an open paid proxy.** Isolated browser sessions and exact multilingual presets work without credentials; optional live access is private and budget-gated.

These are implemented design choices, not claims of research novelty, certified safety or measured superiority.

**For judges and first-time testers:** [three-minute public-demo walkthrough](DEMO_SCRIPT.md) · [submission checklist and genuine-feedback protocol](docs/EVALUATION.md) · [current checkpoint verification](docs/EVALUATION_VERIFICATION.md).

The comprehensive local Python, ROS 2, Gazebo and RViz2 documentation below remains applicable to the **local stack**, not the Vercel runtime. In particular, local button labels, axis orientation, approval-token expiry and Gazebo stop behavior differ. On the public website North is drawn at the top and Emergency stop requires **Reset**.

![Gazebo simulation with two robots, zone markers, walls and an injected obstacle](evidence/gazebo_estop_obstacle_20261227.png)

## Contents

- [Public browser demo](#public-browser-demo--no-installation)
- [Why it exists](#why-it-exists)
- [Try it in two minutes](#try-it-in-two-minutes)
- [What is implemented](#what-is-implemented)
- [How it works](#how-it-works)
- [Sarvam AI roles](#sarvam-ai-roles)
- [Missions and robot selection](#missions-and-robot-selection)
- [Safety design](#safety-design)
- [Walkthroughs](#walkthroughs)
- [Evidence](#evidence)
- [Limitations and known issues](#limitations-and-known-issues)
- [Possible applications](#possible-applications)
- [Comparison with other approaches](#comparison-with-other-approaches)
- [Reference](#reference)
- [Development](#development)

## Why it exists

Joysticks and command-line tools assume a trained operator, often one comfortable in English. In India, the person who knows what needs doing may think in Tamil, Hindi or Kannada, or mix them with English.

Plain speech is easier, but letting a language model drive motors is risky: it can mishear, guess or invent. ASTRA Connect separates the two jobs. **AI interprets; ordinary code and a human decide what moves.**

## Try it in two minutes

You need Git, Python 3.10+ and a browser. No API key, ROS 2 or Python packages.

```bash
git clone https://github.com/Maruthiraam/astra-connect.git
cd astra-connect
python3 connect.py --demo
```

1. Open `http://127.0.0.1:8770`.
2. Click **Round trip**, then **Compile mission**.
3. Read the preview. Nothing has moved yet.
4. Click **Approve & deploy**.
5. While the robots move, click **Inject obstacle**.
6. The status should end at `Completed`, with both robots back where they started.

> **Offline mode is not AI.** It accepts only curated whole sentences and fixed demo commands. Free-form requests need live mode.

## What is implemented

| Capability | Standalone 2-D grid | Gazebo + ROS 2 |
|---|---|---|
| Two robots: R1 Scout and R2 Support | Yes | Yes |
| Preview and approval before a mission | Yes | Yes |
| One or both robots, nearest-robot choice | Yes | Yes |
| A* path planning | Yes | Yes |
| Round trip to captured starting positions | Yes | Yes |
| Operator-injected obstacles and replanning | Grid cell | Spawned 3-D box |
| LiDAR-triggered stop and replan | No | In code, not verified |
| Pause, resume, hold, reset, emergency stop | Yes | Yes |
| RViz2 visualization | No | Yes |

Speech input and output need a live Sarvam key in either environment. Physical robot deployment is **not implemented**.

## How it works

```mermaid
flowchart TD
    OP["Operator: text or voice"] --> SRV["connect.py, localhost server"]
    SRV --> STT["Saaras v4: speech to text"]
    STT --> EDIT["Editable transcript"]
    EDIT --> LLM["Sarvam 105B: structured mission"]
    LLM --> VAL{"Schema and safety checks pass?"}
    VAL -->|"No"| REJ["Rejected or clarification requested"]
    VAL -->|"Yes"| PREV["Preview with pinned robot choice"]
    PREV --> APPR{"Human approves?"}
    APPR -->|"No"| DROP["Discarded"]
    APPR -->|"Yes"| SIM["Deterministic controller"]
    SIM --> GRID["Standalone 2-D grid"]
    SIM --> ROS["ROS 2 navigator and Gazebo"]
    GRID --> DASH["Dashboard"]
    ROS --> DASH
    DASH --> TTS["Bulbul v3: spoken status on request"]
```

Typed requests skip speech recognition. The language model never outputs wheel speeds, coordinates or paths. It can only fill in a fixed set of fields.

**Example.** “Send one robot to the north zone and return” becomes:

```json
{
  "mission": "round_trip",
  "zone": "north",
  "robot_count": 1,
  "robot_selection": "nearest",
  "return_to_origin": true,
  "summary": "Send the nearest robot to the north zone and bring it back."
}
```

The server then picks a concrete robot (`selected_robots: ["R1"]`), shows it to you, and keeps that choice fixed through execution.

## Sarvam AI roles

| Model | Job | Notes |
|---|---|---|
| **Saaras v4** | Speech recognition and language detection | Sent `language_code=unknown`; client accepts 23 language codes (22 Indian languages and `en-IN`). Up to 15 s per recording. |
| **Sarvam 105B** | Turns intent into a mission | Strict JSON schema. Handles native script, Latin transliteration and code-mixing by design. |
| **Bulbul v3** | Spoken fleet status | 11 languages, otherwise falls back to `en-IN`. Speaks fixed status phrases, not model-generated claims. |

This is more than a chatbot: the model's output is a proposal that must pass validation and approval before it affects the fleet.

There is no language dropdown; the dashboard shows the detected language. These are supported code paths, **not a measured accuracy level for every language** (see [Evidence](#evidence)).

## Missions and robot selection

| Mission | Zone | What happens |
|---|---|---|
| `survey` | `all`, `north`, `south`, `center` | Go to the waypoint and stay. No sensing or searching is performed. |
| `round_trip` | `all`, `north`, `south`, `center` | Go, then return to the position captured at approval. |
| `return` | `all` | Go to fixed base: R1 `(1,1)`, R2 `(1,6)`. |
| `return_origin` | `all` | Go back to the last captured mission start, not the base. |
| `pause` / `resume` | `all` | Pause and continue, keeping goals. |
| `hold` | `all` | Stop the selected robot(s) and clear their goals. |
| `replan` | `all` | Recompute routes without releasing a pause. |
| `none` | `all` | Unclear, negated or unsupported. Cannot be approved. |

| Selection | Meaning |
|---|---|
| `r1`, `r2` | Exactly that robot. The other gets no goal. |
| `nearest` | Shortest reachable A* path; Manhattan distance if no path is open; ties go to R1. |
| `both` | R1 goes north and R2 goes south when the zone is `all`. |
| `active` | The robots already on a mission, or those from the last one. |

A single-robot request is never silently widened to both. One robot asked to visit `all`, or two robots sent to one zone, is rejected.

| Zone | Cell |
|---|---|
| North | `(10,1)` |
| South | `(10,6)` |
| Center | `(6,4)` |

> The dashboard and RViz2 draw +Y upward, so the zone named **North appears at the bottom**. The names are labels, not compass directions.

## Safety design

| Mechanism | Without it |
|---|---|
| Human approval of each compiled mission | A misheard sentence could move a robot. |
| Mission preview with chosen robot | The wrong robot could move unnoticed. |
| Strict schema plus cross-field checks; duplicate JSON keys rejected | Malformed or contradictory model output could execute. |
| `none` for unclear or negated requests | “Do not go north” could be read as “go north”. |
| One pending plan, single-use token, 10-minute expiry | A stale or repeated approval could run. |
| Safety actions cancel in-flight compilations | A slow reply could reappear after you pressed stop. |
| Emergency stop clears goals and pending plans | Robots could continue or restart. |
| Localhost bind, `Host` check, CSRF token, content security policy | Another web page could try to send commands. |
| API key read only from the server's environment | The key could leak to the browser or repository. |

**Emergency stop.** Resume and replan cannot restart a stopped mission. In Gazebo, a latch stays set until you approve a new mission or reset.

**Direct controls.** Pause, Resume, Replan, Inject obstacle, Reset and E-STOP act immediately, without a preview.

**Not a certified safety system.** The emergency stop is software sent over HTTP and ROS 2. If the dashboard or bridge fails, the Gazebo navigator carries on with its current mission. Real hardware would need an independent physical stop and a watchdog. CSRF protection also does not defend against other programs already running on your computer.

## Walkthroughs

### 1. Offline demonstration

Follow [Try it in two minutes](#try-it-in-two-minutes). Then:

- Click **Ambiguous check**, then **Compile mission**. Expect “Clarification Needed” and a disabled approve button.
- Start a mission and click **EMERGENCY STOP**. Expect `Held`.
- Click **Reset**. Expect `Ready`.

### 2. Live multilingual demonstration

Needs a Sarvam API key, internet access and, for voice, a microphone. Calls are billable.

```bash
read -rsp "Sarvam API key (hidden; not saved): " SARVAM_API_KEY; printf '\n'
SARVAM_API_KEY="$SARVAM_API_KEY" ./start_astra.sh --live --standalone
unset SARVAM_API_KEY
```

Open the printed URL. Type or record, for example:

`कृपया सबसे पास वाले रोबोट को केंद्र क्षेत्र में भेजें।` (send the closest robot to the center)

Compile, check the preview, then approve. **Speak fleet status** reads the current state aloud. Never put a key in a file, commit or screenshot.

### 3. ROS 2, Gazebo and RViz2

Targets Ubuntu 22.04, ROS 2 Humble and Gazebo Classic 11.

```bash
sudo apt install ros-humble-gazebo-ros-pkgs ros-humble-rviz2 \
  ros-humble-robot-state-publisher ros-humble-xacro ros-humble-tf2-ros \
  python3-colcon-common-extensions

source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --symlink-install
cd ..
./start_astra.sh --demo --ros
```

The header should show `LIVE GAZEBO`. Run a **Round trip** as before and watch Gazebo, RViz2 and the dashboard together.

![RViz2 view with both robots, LiDAR points, planned paths and zone labels](evidence/rviz_checklist_20261227.png)

<details>
<summary>Launcher options</summary>

| Option | Effect |
|---|---|
| `--demo` / `--live` | Offline presets (default) or live Sarvam |
| `--standalone` | Skip ROS 2 and Gazebo |
| `--ros` | Fail if ROS 2 or the built workspace is missing |
| `--no-gui`, `--no-rviz` | Headless options |
| `--port N` | Preferred port (default 8770); tries the next 39 if busy |
| `--domain N` | `ROS_DOMAIN_ID` |

Without `--ros`, it falls back to the grid if ROS 2 or the workspace is missing. With no display it runs Gazebo headless. `Ctrl+C` stops only the processes it started. It checks for requirements but does not install them.

</details>

<details>
<summary>Second (live) dashboard beside a running Gazebo stack</summary>

```bash
# Terminal 1, from the repository root
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=66   # match the running stack
ros2 run astra_connect_sim dashboard_bridge --ros-args \
  -r __node:=astra_dashboard_bridge_live -p dashboard_port:=8787

# Terminal 2
bash tools/start_live_dashboard.sh 8787
```

Both dashboards control the same fleet, so use only one at a time.

</details>

<details>
<summary>Troubleshooting</summary>

| Symptom | Try |
|---|---|
| Port already in use | `python3 connect.py --demo --port 8771` |
| “Offline demo accepts only…” | Use a preset button, or run live mode. |
| Record voice is disabled | Use live mode, clear the offline checkbox and allow the microphone. |
| `--ros` reports a missing workspace | Run the `colcon build` step. |
| Header stays on the 2-D grid | Check `/tmp/astra_connect_<port>/ros2.log` and the ROS domain. |
| Status is `Blocked` | Click **Replan A\***, or **Reset**. |

</details>

### Dashboard controls

| Control | Purpose | Restriction |
|---|---|---|
| Record voice | Transcribe speech | Live mode only; disabled while a plan is pending |
| Compile mission | Build a preview | Does not move robots |
| Approve & deploy | Run the preview | Disabled for `none` |
| Reject / Discard | Drop the preview | |
| Preset buttons | Fill the request box | Still need compile and approval |
| Pause | Stop, keep goals | While running |
| Resume | Continue | When paused or blocked |
| Replan A* | New routes | When running, paused or blocked |
| Inject obstacle | Block a cell ahead | While running |
| Reset | Clear mission and obstacles | Does not teleport Gazebo robots |
| EMERGENCY STOP | Stop and clear goals | Always clickable |
| Speak fleet status | Spoken status | Live mode only |

### Simulation concepts

- **Standalone grid:** a 12 × 8 map in Python; robots move one cell per step.
- **Gazebo:** a physics simulator. **RViz2:** a viewer of what the robot software knows.
- **Differential drive:** two independently driven wheels; turning comes from a speed difference.
- **Velocity command (`cmd_vel`):** “drive this fast, turn this fast”.
- **LiDAR:** a scanner measuring distance to surfaces all round.
- **Odometry:** the robot's estimated pose. Here the simulator supplies **exact world pose**, so real robots would be less accurate.
- **TF frames:** named coordinate systems, such as map, robot body and LiDAR, and how they relate.
- **Namespaces:** `/r1` and `/r2` keep each robot's topics separate.
- **Coordinates:** one grid cell equals one metre in Gazebo.

While Gazebo reports to the dashboard, **its telemetry is authoritative** and the grid stops ticking. After 3 seconds without a heartbeat the dashboard shows the standalone grid again. The grid keeps its own state and does not mirror where the Gazebo robots are.

## Evidence

Results come from different dates and code versions. Read the last column.

| Check | Result | Source | Status |
|---|---|---|---|
| GitHub Actions on commit `b999129` | Passed, Python 3.10 and 3.12 | [workflow](.github/workflows/tests.yml) | Mocked APIs, ROS tests skip |
| Local audit, 28 Dec 2026, Python 3.12, no ROS | 71 passed, 11 skipped, 0 failed; dashboard 21/21 | Run commands in [Development](#development) | Mocked APIs |
| Full suite with ROS 2, 27 Dec | 82 passed; dashboard 21/21 | [summary](evidence/RECORDING_READINESS.md) | Recorded summary, mocked APIs |
| Live API smoke test, 26 Dec | 15/15 | [JSON](LIVE_VERIFICATION.json) | **Older schema**, synthetic speech |
| Live 105B + Gazebo, English | Planned in 0.33 s; round trip completed | [JSON](evidence/live_sarvam_call1.json) | **Older schema**; summary came back in Tamil |
| Live 105B + Gazebo, Hindi | Planned in 0.39 s; one robot moved; E-STOP held | [JSON](evidence/live_sarvam_call2.json) | **Older schema** |
| Destination error | About 0.21 m | [JSON](evidence/live_sarvam_call1.json) | Arrival threshold 0.22 m |
| Return error | About 0.19–0.22 m | [report](evidence/CHECKLIST_VERIFICATION_20261227.md) | Position only, not heading |
| Pause and resume | About 0.002 m drift over 3 s | [report](evidence/CHECKLIST_VERIFICATION_20261227.md) | Gazebo |
| 120 s idle hold | Max drift 0.0091 m | [JSON](evidence/recording_stable_hold.33r9dsv5/report.json) | Bounded window |
| RViz2 runtime | Both robot models loaded, no display errors | [log](evidence/recording_rviz.txt) | Gazebo |

**Robot selection in Gazebo** ([JSON](evidence/robot_selection_gazebo.json), offline, no paid calls):

| Case | Result |
|---|---|
| Single robot to `all` rejected | Pass |
| R1 only, north round trip | **Partial**: R1 succeeded; idle R2 drifted 0.072 m, above the 0.05 m limit |
| R2 only, south round trip | Pass |
| Both, round trip | Pass |

**Failed attempts kept on record:** an initial [120 s hold](evidence/recording_hold_120s.jqb93lan/report.json) drifted 3.1 cm and led to physics-solver tuning. The [recording readiness log](evidence/RECORDING_READINESS.md) explains this and two other failed harness runs.

Two latency samples are not a benchmark. Robot selection has no statistical accuracy figure. All distances are simulated.

## Limitations and known issues

**Known issue: return to origin in Gazebo mode.** After a mission has completed, a return-to-origin request that names no robot (including the offline preset) compiles with an empty robot list, so the robots do not move. The bridge does not forward `active_robots` to the dashboard. In live mode, naming the robot (“R1, return to your starting position”) avoids the empty list; this workaround has not been run in Gazebo.

Other limitations:

- Simulation only. No physical robot support.
- The current mission schema, auto language detection and speech fallback have been tested with mocks, **not re-run against live Sarvam APIs**.
- No recorded test with a human voice and microphone.
- Schema validation cannot prove the model understood you. Read the preview.
- LiDAR discovery of unknown obstacles is not verified.
- Planning is sequential A*, not optimal multi-robot planning. Deadlocks stop as `Blocked`.
- Close-quarters yielding and collision behaviour have not been stress-tested.
- Gazebo shows slow idle creep despite zero velocity commands. Earlier notes report about 1.24 m over 16 minutes; no dedicated evidence file for that figure was found.
- Repeated missions can accumulate position offset, since each captures the current position.
- Gazebo Classic 11 is past end of life (January 2025).
- The Python `connect.py` server is for local use, not public deployment. The separate browser website and gated Node function are the public deployment.

## Possible applications

These are **ideas, not deployments**. All need real hardware, localisation, obstacle sensing, independent safety stops and field testing.

| Area | Problem | Possible contribution | Also needed |
|---|---|---|---|
| Search and rescue | Teams cannot reach every area | Spoken dispatch to sectors | Mapping, victim detection, weak-network operation |
| Disaster response | Mixed-language crews | Approval-gated multilingual tasking | Rugged robots, offline AI |
| Industrial inspection | Repetitive rounds | Spoken inspection requests | Inspection sensors, site integration |
| Warehousing | Staff are not programmers | Simple task assignment | Traffic management, safety certification |
| Hazardous monitoring | Keeping people away | Remote mission approval | Secure remote access, gas or radiation sensors |
| Agriculture | Operators prefer local languages | Zone-based field tasks | Outdoor navigation, GPS |
| Remote operations | Low bandwidth, delay | Send missions, not joystick input | Authentication, encryption, link-loss behaviour |

A route to real robots: hardware driver and watchdog, then localisation and mapping, then Nav2-style navigation, then multi-user security, then supervised trials.

## Comparison with other approaches

These are architectural differences, not measured superiority claims.

| Approach | Typical trade-off | ASTRA Connect |
|---|---|---|
| Joystick | Precise, needs continuous skilled control | Mission-level requests; no fine manual control |
| Hardcoded commands | Predictable, rigid | Flexible wording, fixed set of actions |
| Conventional voice control | Often fixed phrases or one language | Model-based intent across languages |
| Direct LLM-to-robot | Very flexible, hard to bound | Model output limited to a validated schema plus approval |
| Mission-planning consoles | Powerful, needs training | Far simpler, far less capable |

## Reference

<details>
<summary>HTTP API</summary>

Served on `127.0.0.1` only. Every `POST` needs the `X-Connect-Token` header, which is embedded in the page at `/`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/`, `/api/state`, `/api/examples` | Dashboard, fleet state, presets |
| GET | `/api/ros/commands` | Drain ROS command queue (token) |
| POST | `/api/transcribe` | Audio to text (max 8 MB) |
| POST | `/api/plan` | `{"text": "...", "source": "sarvam"}` or `"offline_presets"` |
| POST | `/api/approve`, `/api/cancel` | `{"id": "<plan id>"}` |
| POST | `/api/pause`, `/api/resume`, `/api/replan`, `/api/obstacle`, `/api/estop`, `/api/reset` | Controls; send `{}` |
| POST | `/api/speak` | Status audio (WAV) |
| POST | `/api/ros/heartbeat` | Telemetry from the bridge |

</details>

<details>
<summary>ROS 2 topics</summary>

```mermaid
flowchart LR
    DASH["connect.py"] <--> BR["dashboard_bridge"]
    BR -->|"mission and safety commands"| NAV["mission_navigator"]
    NAV -->|"fleet_status"| BR
    NAV -->|"cmd_vel"| GZ["Gazebo robots r1 and r2"]
    GZ -->|"odom and scan"| NAV
    NAV -->|"paths and markers"| RV["RViz2"]
```

| Topic | Type |
|---|---|
| `/astra_connect/mission_cmd`, `/astra_connect/obstacle_cmd` | `std_msgs/String` (JSON) |
| `/astra_connect/estop`, `/astra_connect/pause` | `std_msgs/Bool` |
| `/astra_connect/reset_cmd` | `std_msgs/Empty` |
| `/astra_connect/fleet_status` | `std_msgs/String` (JSON) |
| `/astra_connect/zones` | `visualization_msgs/MarkerArray` |
| `/r1/cmd_vel`, `/r2/cmd_vel` | `geometry_msgs/Twist` |
| `/r1/odom`, `/r2/odom` | `nav_msgs/Odometry` |
| `/r1/scan`, `/r2/scan` | `sensor_msgs/LaserScan` |
| `/r1/planned_path`, `/r2/planned_path` | `nav_msgs/Path` |

The older, read-only `ros_telemetry.py` publishes `/astra_connect/state` and `/astra_connect/{r1,r2}/pose`.

</details>

<details>
<summary>Mission schema and key parameters</summary>

Required from the model: `mission`, `zone`, `robot_count` (0, 1, 2), `robot_selection`, `return_to_origin`, `summary`, `detected_language`. No other properties are allowed. The server adds `selected_robots`. See [`sarvam_client.py`](sarvam_client.py) and [`mission.py`](mission.py).

| Parameter | Value |
|---|---|
| Grid | 12 × 8 |
| Standalone step | about 0.48 s |
| Arrival tolerance (Gazebo) | 0.22 m |
| Maximum drive speed | 0.68 m/s |
| Robot yield distance | 0.68 m (R2 yields) |
| LiDAR | 90 samples, 10 Hz, 0.18–6 m |
| Front obstacle stop | under 0.28 m within ±18°; replan after 1.5 s |
| Heartbeat timeout | 3 s |
| Launch arguments | `gui`, `rviz`, `with_dashboard`, `dashboard_port` |
| Environment | `SARVAM_API_KEY`, `ROS_DOMAIN_ID` |

</details>

## Development

```text
connect.py          Localhost server and API
mission.py          Validation, A*, standalone fleet
sarvam_client.py    Saaras, 105B and Bulbul client
commands.py         Offline presets
index.html          Dashboard
start_astra.sh      Launcher
ros2_ws/src/        ROS 2 package, robot model, world, RViz config
test_*              Tests
tools/              Runtime verification helpers
evidence/           Logs, reports and screenshots
```

```bash
# Without ROS 2 (ROS tests skip); no network or key needed
python3 -m unittest -v
node --test test_dashboard.js

# With ROS 2, after building the workspace
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
python3 -m unittest -v
```

`python3 verify_live.py` makes **billable** API calls.

- **Platforms:** standalone needs Python 3.10+ (CI runs on Ubuntu with 3.10 and 3.12); the full simulation targets Ubuntu 22.04 with Humble. Other systems are untested.
- **Dependencies:** standalone uses only the Python standard library. ROS dependencies are listed in [`package.xml`](ros2_ws/src/astra_connect_sim/package.xml); apt versions are not pinned. Node.js 22+ also builds and tests the public website and runs its optional serverless Sarvam endpoint; it is not required to run the standalone Python demo.
- **Contributing:** no formal guide yet. Open an issue or pull request, add tests for behaviour changes, and never commit keys or audio.
- **License:** there is **no `LICENSE` file**. The ROS package metadata says MIT, but that does not clearly license the whole repository.

The [demo script](DEMO_SCRIPT.md) starts with a current, no-cost three-minute public-browser walkthrough and retains the older local-stack script as a clearly labeled archive. No demo video link is published here.

Sarvam API docs: [speech to text](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) · [chat completions](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2) · [text to speech](https://docs.sarvam.ai/api-reference/text-to-speech/convert)
