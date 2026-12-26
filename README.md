# Astra Connect
Sarvam Year-End Hackathon · Open Initiative.

A simulation-first multilingual human–robot mission coordinator. Instead of translating speech into motor commands, Astra compiles a bounded mission, asks for consent, assigns robots to virtual zones, and executes collision-checked A* movement. A dynamic obstacle button demonstrates replanning. The fleet's verified simulated state is rendered on a live dashboard and can be read aloud. This is a 2-D discrete simulation, not a real rescue deployment, perception system, physical communication link, or Gazebo environment.

## Quick start (Ubuntu 22.04, Python 3.10+)
No package installation needed.
```bash
cd ~/Projects/astra-connect
python3 connect.py --demo
```
Open http://127.0.0.1:8770. Select a language, then click **Round trip → Compile mission → Approve & deploy**. R1 visits north and R2 visits south, then both return to their own mission-start positions. Inject an obstacle early while moving; observe the event, replanned paths, and outbound/returning/done phases. **Completed** means the return legs finished too. Survey all, pause/resume, hold, reset, and return-to-base remain available.

Offline mode accepts curated whole-sentence examples in English, Tamil, Hindi, Kannada, Telugu and Malayalam; it is **not AI or free-form interpretation**. Voice is disabled. Legacy `demo survey`, `demo return`, `demo hold` still work; added commands include `demo round_trip` and `demo round_trip center` (also north/south/all). Use live mode for arbitrary multilingual requests.

## Live Sarvam mode
Stop demo (Ctrl+C). Copy the complete key from Indus privately. In the terminal execute the first line alone, paste the key invisibly at the prompt, then run the remaining lines.
```bash
read -rsp "Enter Sarvam API key: " SARVAM_API_KEY
export SARVAM_API_KEY
echo
python3 connect.py
```
Use the same URL. Choose a language and record a short voice command (up to 15 seconds), review the transcript, compile, review the mission, then approve. Try Tamil: `வடக்கு பகுதிக்குச் சென்று திரும்பி வா.` or code-mixed `North zone ku poi thirumbi va.` These request a north round trip, not an immediate return to base. The app sends typed text and recordings to Sarvam only when the operator requests those features. It sends a fixed localized status phrase on Speak fleet status. Use a localhost browser with MediaRecorder and mic permission. API key stays server-side; never put it in a source file, command argument, screenshot, or GitHub issue.

## Optional ROS 2 telemetry link
Run in a separate terminal, after the local app is running:
```bash
source /opt/ros/humble/setup.bash
cd ~/Projects/astra-connect
python3 ros_telemetry.py
```
In another ROS-sourced terminal:
```bash
ros2 topic echo /astra_connect/state
ros2 topic echo /astra_connect/r1/pose
```
The bridge publishes state and simulated grid poses (one cell = one illustrative unit). It does not issue motor commands; ROS 2/Gazebo/ESP32 physical control is not implemented or validated. ROS 2 bridge requires rclpy, std_msgs and geometry_msgs on the user's Ubuntu machine.

## Test
```bash
python3 -m unittest -v
```
The offline suite covers route finding, both robots, single-zone assignment, round trips to non-base origins, return, obstacles on both legs, 140 obstacle-timing scenarios, blocked/resume behavior, pause/hold/reset, all 24 localized presets, approval/cancellation/expiry, and mocked HTTP requests and failure handling for all three Sarvam services. Default tests use no live credentials. The app runs on localhost only and authorizes POST with a per-process token. Do not expose this server publicly.

For an explicit **billable live smoke test**, with `SARVAM_API_KEY` set:
```bash
python3 verify_live.py --all-languages
```
The recorded run passed all 15 checks: six-language round-trip interpretation, simpler missions, unknown-location refusal, Tamil single-zone and code-mixed input, Bulbul WAV generation, Saaras transcription, and speech → plan → simulated round trip with an obstacle. See [LIVE_VERIFICATION.json](LIVE_VERIFICATION.json). Speech input was synthesized by Bulbul, not recorded from a human microphone. This is a smoke test, not a language-accuracy benchmark, acoustic evaluation, or hardware test. Keys, transcripts and audio are not saved by this script.

GitHub Actions is prepared in `.github/workflows/tests.yml` for Python 3.10/3.12 offline tests and Python/JavaScript syntax checks. It has not run remotely in this workspace. See [CHECKPOINT_2.md](CHECKPOINT_2.md) for the submission draft and demo script.

## Sarvam dependencies
- Saaras v4: https://docs.sarvam.ai/api-reference/speech-to-text/transcribe
- Sarvam 105B: https://docs.sarvam.ai/api-reference/chat/chat-completions-v2
- Bulbul v3: https://docs.sarvam.ai/api-reference/text-to-speech/convert

The client uses `saaras:v4`, `sarvam-105b` and `bulbul:v3` (`shubh` voice). Bulbul's documented request field is `language_code`. Provider output is validated; malformed/truncated mission JSON, invalid WAVs and API failures do not start missions. There is no silent offline fallback.

## Mission semantics

Only `mission`, `zone`, and `summary` fields are accepted. Mission kinds:
- `survey`: visit a destination and remain there.
- `round_trip`: visit the destination, then return to each assigned robot's position captured at approval, not necessarily its base.
- `return`: both robots go to their fixed bases without an outbound visit.
- `hold`: stop both and clear assignments.
- `none`: unsupported/unclear request; cannot be approved.

For survey/round trip, `all` means R1 → north `(10,1)` and R2 → south `(10,6)`, not center. A single zone (`north`, `south`, `center`) goes to the closest reachable robot; the other stays on standby. Bases are `(1,1)` and `(1,6)`; center is `(6,4)`. A* replans around walls, injected obstacles and the other robot's current position every tick. If no collision-free movement is possible, the fleet stops as **Blocked**, never declares success. This is not a general optimal multi-agent planner; some blocked situations require reset.

**Obstacle detection is simulated:** the operator injects a virtual obstacle on a route. Stale displayed paths are cleared and A* replans on the next tick. No camera/LiDAR perception is implemented. The dashboard counter counts injected obstacles, not every A* invocation.

## Project layout and demonstration limits

`commands.py` holds multilingual presets; `sarvam_client.py` implements the three API clients; `mission.py` owns deterministic execution; `connect.py` and `index.html` provide the localhost dashboard. `verify_live.py` is opt-in; `test_*.py` runs offline. See the submission draft for architecture and a short presentation script.

Browser approval → obstacle injection → two-robot round-trip completion was exercised in the offline dashboard. Human microphone capture and audible speaker playback still need a manual rehearsal. ROS 2 runtime and physical hardware were not tested; the telemetry-only bridge is unchanged. Do not present synthetic speech or grid simulation as hardware evidence.

If live access fails, check credentials, credits, model access and connectivity privately, or explicitly restart with `--demo`. If the port is occupied, use `--port 8771` and the printed address. Inject obstacles early; reset clears them. Never bypass validation to make a demonstration appear successful. `.gitignore` excludes environment files, common recordings, keys and local agent metadata; inspect staged files before publishing.
