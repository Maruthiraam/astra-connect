# ASTRA Connect — two-minute final recording

**Simulation only. Record genuine local footage, not the public preview as live AI.**
The separate original voxel explainer may precede this footage; label it an illustration. Do not let it replace evidence of microphone capture, Sarvam interpretation or actual Gazebo movement.

## Launch once, before recording

Use the URL printed by the running launcher (the recovery tests use **http://127.0.0.1:8787**); do not launch a duplicate. Check its mode: `--demo` deliberately disables live speech. Stop the owned offline launcher before launching the live stack below. Never run two control bridges in one ROS domain.

Fresh launch from a desktop Bash terminal:

```bash
cd ~/Projects/astra-connect
# Only if the ignored .env does not already exist; hidden input, off-camera:
python3 tools/configure_sarvam.py
export GAZEBO_MASTER_URI=http://127.0.0.1:11366
export GAZEBO_MODEL_DATABASE_URI=""
# Only after approving this paid-request allowance:
export SARVAM_MAX_CALLS=6
./start_astra.sh --live --ros --port 8787 --domain 66
```

The helper deliberately refuses to overwrite an existing `.env`. For an already-configured machine skip that helper. The launcher prints its actual port and logs directory. Ctrl+C stops only its own stack. On another installation build first:

```bash
source /opt/ros/humble/setup.bash
cd ~/Projects/astra-connect/ros2_ws
colcon build --symlink-install
```

Before capture: close the key-entry terminal, show dashboard + Gazebo/RViz2, confirm **Sarvam live**, **LIVE GAZEBO**, fresh R1/R2 telemetry and `Ready`. Select the actual microphone, allow browser permission, test speaker volume and screen-recording audio. Avoid simultaneous control from another browser or verification script.

## Exact live command

Default language: **Automatic detection**. For a clear English baseline say:

> Send only robot one to the north zone, then return it to its starting position. Keep robot two stationary.

For a Hindi/English code-mixed take, a speaker fluent in that mix can say:

> Sirf robot two ko south zone mein bhejo, phir usi starting position par wapas lao.

These are test instructions, not claims that a particular human recording passed. Keep the unedited transcript visible. If recognition is wrong, show the failure or record a clearly identified new take; do not present edited text as successful untouched STT.

## 2:00 live-footage timeline

| Time | Genuine on-screen action | Narration |
|---|---|---|
| 0:00–0:10 | Show local dashboard and Gazebo, both robots stationary. | “ASTRA Connect turns multilingual speech into a reviewed mission for two simulated robots. AI proposes; a person approves.” |
| 0:10–0:25 | Click **Record voice**, speak the command above, then **Stop recording**. Show local recording playback and actual Saaras transcript. | “Saaras v4 transcribes my microphone recording. I can inspect the recognized speech before it controls anything.” |
| 0:25–0:40 | **Compile mission** once. Show selected robot, `round_trip`, destination and return requirement; click **Approve & deploy** only if correct. | “Sarvam 105B produces this validated plan. Only R1 is selected; R2 stays idle. Nothing moves before approval.” |
| 0:40–1:35 | Keep Gazebo and dashboard visible throughout outbound → returning → done. Briefly Pause/Resume only if timing permits. | “The deterministic ROS 2 controller follows A* routes. These positions come from Gazebo odometry, not an animated prediction. It reaches the destination and returns to the position captured at approval.” |
| 1:35–1:50 | Wait for actual `Completed`, then click **Speak fleet status**, or capture already-enabled automatic feedback. | “Bulbul v3 speaks the observed fleet status. Completion is not announced until telemetry confirms it.” |
| 1:50–2:00 | Show Emergency Stop and limitations; if pressed after completion, describe it only as a latched stop. | “Emergency stop clears goals. Dashboard loss also stops motion through a steady-clock watchdog. This is simulation, not physical robot hardware.” |

**Do not cut before actual return to origin to meet a timestamp.** If latency or motion exceeds the window, retain the full take, or explicitly label any time compression. A shorter original intro is preferable to fabricated completion. Do not play music over the speech evidence.

For bounded verification leave **Speak mission status changes** off. Click **Speak fleet status** once after telemetry confirms completion. One compilation may use several provider requests; `SARVAM_MAX_CALLS` counts all requests, including failures, rather than UI clicks. If the allowance is exhausted, stop and obtain approval before any new allowance or restart. A six-request cap does not guarantee two complete speech trials.

## Short safety appendix, if time remains

After the full live trip, select **Use offline presets (no API calls)** and visibly label this separate safety test as offline planning + live Gazebo. Click **Survey all → Compile mission → Approve & deploy**, wait for real movement, then **EMERGENCY STOP**. Press **Resume**: it must remain Held. **Reset** clears the latch but does not teleport robots. Do not claim a moving-stop test when the robots were already stationary.

## Recording and submission checks

- Include actual microphone audio and browser Bulbul playback; a valid WAV file alone does not prove audible output.
- Keep keys, `.env`, authentication prompts and private information out of frame.
- Show selected and unselected robots, destination arrival, return and real completion.
- Inspect the exported video, upload it, and test the view link signed out.
- [SUBMISSION.md](SUBMISSION.md) is a historical submission worksheet; its December 2026 deadlines are not current instructions. Confirm any submission requirements independently. The public preview remains separate from the local robotics application.
- If any live stage fails, retain the failed evidence and state the limitation rather than substituting mock responses.
