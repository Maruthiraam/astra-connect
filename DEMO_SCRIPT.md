# Astra Connect — 3-Minute Hackathon Demonstration Script

**Track:** Sarvam Year-End Hackathon · Open Initiative  
**Goal:** Show multilingual speech input → Sarvam structured mission compilation → human approval → autonomous navigation → dynamic obstacle avoidance → return to mission origin → emergency safety → localized voice feedback.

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
