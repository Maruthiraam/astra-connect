# ASTRA Connect — three-minute public demonstration

**Open:** https://astra-connect.vercel.app

**Mode:** Offline demo / FREE. No installations, microphone, credentials or paid calls.

**Preparation:** Use a fresh browser tab, confirm Ready and Live Sarvam AI LOCKED, and keep the page visible. On mobile, scroll between the composer and the arena/controls. Rehearse once without hiding failures. The timeline is a presenter schedule, not a measured first-user completion time.

## 0:00–0:25 — Purpose and boundaries

Show the landing page and select **Try demo**.

> “ASTRA Connect is an approval-gated coordinator for two simulated robots. Language interpretation is separate from execution: a person reviews the mission, and deterministic code plans the route. This public version is a browser simulation, not physical hardware. Today's free commands are curated presets, not live AI.”

## 0:25–0:50 — Preview is not execution

Select **Both robots · round trip**. Point out R1 → north, R2 → south and the dashed routes. Do not approve immediately; show that both remain at their bases. Explain that each assigned robot returns to the position captured when the mission starts. Then select **Approve & execute**.

## 0:50–1:20 — Obstacle recovery without releasing pause

While moving, select **Pause**, **Inject obstacle**, then **Replan**. Show that positions stay fixed while routes update and the replan counter increases. Select **Resume** and watch for **Completed**, both origins and 100% progress.

If the mission is blocked, show the actual status and explain recovery rather than claiming completion. Remove an editable obstacle and Replan, or Reset and demonstrate a fresh route. Sequential A* is not a completeness-guaranteed multi-agent planner.

## 1:20–1:55 — One robot, explicit return

Select **Reset**. Choose **R2 · Support only**, **South zone**, and uncheck **Return to starting position**. Select **Preview mission**, review that R1 stays stationary, then **Approve & execute**. After Completed, select **Return to origin**. It creates a new proposal, not instant movement; approve it and show R2 returning while R1 stays still.

## 1:55–2:25 — Latched stop and refusal

Reset, select **Both robots · round trip**, approve, and press **Emergency stop** while moving. Show **Emergency stopped**, cleared assignments and disabled Resume. Explain that Reset is required. Reset; enter `come back` and choose **Preview command**. Show the clarification/error and absence of an executable proposal; do not claim the system inferred a destination.

## 2:25–2:45 — Multilingual boundary and Sarvam roles

Select **தமிழ் · North & return** and inspect its proposal without claiming a live model call. Select **Discard proposal**, then **Live Sarvam AI LOCKED** to show the disabled notice.

> “Optional private live mode uses Saaras v4 for transcription, Sarvam 105B for structured proposals and Bulbul v3 for explicitly labeled status snapshots. Provider keys stay server-side; private operator authorization and shared budgets gate paid requests. It is disabled today. Mocked tests do not establish real speech accuracy.”

## 2:45–3:00 — Evidence and next step

Show the README's public link, screenshots and [current verification](docs/EVALUATION_VERIFICATION.md). Distinguish public grid checks from historical local ROS/Gazebo evidence. Close with: “No physical safety certification or real deployment is claimed. We are now collecting consented first-use feedback about clarity, approval and recovery.” Use the [feedback protocol](docs/EVALUATION.md); do not imply that participants have already been tested.

**Recording checklist:** hide credentials and notifications; show the real outcome; keep the public URL visible at least once; disclose any cut or accelerated segment; verify the final video is accessible before attaching it. No video URL is claimed until a real recording is published.

---

## Historical local-stack script — retained for reference only

**Not the current public-demo instructions.** The archive below predates auto-language detection and later verification: its language-dropdown step, selected-language wording and test counts are obsolete. It also describes optional paid/local tooling not enabled by this walkthrough. Consult the current README before using that stack; a paid trial requires separate owner approval. The original text is retained to preserve documentation history.

**Historical track:** Sarvam Year-End Hackathon · Open Initiative

**Historical goal:** Show multilingual speech input → Sarvam structured mission compilation → human approval → autonomous navigation → dynamic obstacle avoidance → return to mission origin → emergency safety → localized voice feedback.

---

## Pre-demo setup (before recording)

1. Launch everything with one command (auto-detects port, ROS 2 Humble, Gazebo Classic 11, RViz2, and display):
   - **Live Sarvam + Gazebo + RViz2 (recommended for final video):** Export `SARVAM_API_KEY` privately in a terminal off-camera, then run `./start_astra.sh --live`.
   - **Offline demo + Gazebo + RViz2 (no API key needed):** Run `./start_astra.sh` and state clearly on camera that mission presets are offline curated phrases.
   - **Standalone 2-D grid only:** Run `./start_astra.sh --standalone`.
2. Open the printed URL (default `http://127.0.0.1:8770`) at desktop width alongside Gazebo Classic and RViz2. Confirm the header shows `LIVE GAZEBO · gazebo_classic` (or `Standalone 2-D grid`) and `Ready`.
3. Do **not** show any terminal containing API keys or credentials.

---

## Script timeline (3:00 total)

### 0:00 – 0:25 | Problem & Safety Architecture
- **Show:** Astra Connect dashboard header, Interactive Fleet Map, and ROS 2 / Gazebo Bridge panel.
- **Say:**  
  *"Astra Connect is a multilingual, approval-gated mission coordinator for multi-robot fleets. Instead of letting an LLM directly drive motors, it compiles spoken Indian-language intent into a strictly validated mission proposal, previews robot assignments, and waits for explicit human approval before executing deterministic A\* navigation."*

### 0:25 – 0:55 | Multilingual Speech Input & Sarvam Compilation
- **Action:**
  1. Select **தமிழ் (ta-IN)** (or Hindi/Kannada/Telugu/Malayalam).
  2. Click **Record voice** and speak: *"வடக்கு பகுதிக்குச் சென்று திரும்பி வா"* (or *"North zone ku poi thirumbi va"*). *(In offline mode, click the **Code-mixed TA/EN** quick scenario prompt.)*
  3. Review the Saaras v4 transcript in the text box.
  4. Click **Compile mission**.
- **Point out:** Sarvam 105B returns `{mission: "round_trip", zone: "north", summary: "..."}` — **not** immediate return-to-base (`return`). Highlight the deterministic assignment preview: *"R1 (closest) → north (10,1); R2 → standby. Then each assigned robot returns to its position captured at approval."*

### 0:55 – 1:15 | Clarification & Safety Refusal Check
- **Action:** Briefly click **Reject / Discard**, then click **Ambiguous check** (`Come back`) and **Compile mission**.
- **Point out:** The review card turns amber (**Clarification Needed**), `mission` is `none`, and **Approve & deploy** is disabled. Ambiguous or negated requests never execute an unsafe mission. Click **Reject / Discard**.

### 1:15 – 2:05 | Approval, Autonomous Navigation & Dynamic Obstacle Replanning
- **Action:**
  1. Select **Round trip** preset (all zones) → **Compile mission** → **Approve & deploy**.
  2. Wait ~1 second until both `R1` and `R2` are moving outbound.
  3. Click **Inject obstacle**.
  4. Point to the hatched orange obstacle on the fleet map, the updated dashed A\* replanned paths, and the live event log entry.
  5. *(Optional)* If Gazebo + RViz2 are open, show both namespaced robots (`/r1`, `/r2`) physically driving around the spawned obstacle and streaming live `/odom` and `/scan` markers back to the dashboard.
- **Say:**  
  *"Notice the outbound phase badges, recorded trajectories, and dynamic obstacle marker. On the next tick, A\* recomputes collision-checked routes around the injected obstacle while checking robot-to-robot separation."*

### 2:05 – 2:30 | Return to Mission Origin & Emergency Stop
- **Action:**
  1. Let both robots reach `north (10,1)` and `south (10,6)`, transition to **`returning`**, display the dashed white **origin rings**, and finish at **`Completed`** back at their individual starting positions.
  2. Start a second short mission (e.g., `Survey all`) and click **EMERGENCY STOP** mid-run.
- **Point out:** **E-STOP** immediately halts both robots, clears goals and pending approvals, logs `EMERGENCY STOP` in red, and does not require a confirmation dialog.

### 2:30 – 2:50 | Localized Voice Feedback (Bulbul v3)
- **Action:** Click **Speak fleet status** (live mode only).
- **Say:**  
  *"Bulbul v3 reads back status derived directly from the verified fleet snapshot in the operator's selected language — never a hallucinated completion claim."*

### 2:50 – 3:00 | Verification & Limitations Close
- **Show:** `README.md` verified test section (`46/46` offline tests, `15/15` Checkpoint 2 live API checks, ROS 2 Humble + Gazebo Classic 11 headless verification).
- **Say:**  
  *"Everything runs reproducibly offline or with live Sarvam models, with optional ROS 2 Humble and Gazebo Classic 11 integration. It is simulation-only — no physical hardware commands."*
