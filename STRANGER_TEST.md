# Astra Connect — live demonstration and Stranger Test

**Simulation only. No physical robot hardware is controlled.**

Use [the current readiness evidence](evidence/RECORDING_READINESS.md), not an old READY verdict. The organizer's saved form asks for a short recording of a new person trying the project, not a polished developer walkthrough in place of that test. This guide supersedes the historical `DEMO_SCRIPT.md` language-dropdown and multi-compile sequence without replacing that file.

## 1. Before recording — builder/operator only

1. Confirm the live dashboard says **Live Sarvam** and **LIVE GAZEBO · gazebo_classic**, both robots have current odometry/LiDAR, and the fleet is `Ready`. `Offline demo` or `Local presets` is not live AI. Do not use controls in two dashboards sharing the fleet.
2. Keep the actual desktop dashboard, Gazebo and RViz2 visible. In RViz2 check `map`, both RobotModels and scans, with no persistent red display errors. A process running alone is not proof that the rendered view is healthy.
3. Keep credentials and private terminals out of the capture. Enter the Sarvam key only through the hidden prompt in your own terminal:
   ```bash
   bash /home/shri/Projects/astra-connect/tools/start_live_dashboard.sh 8787
   ```
   This starts only the live dashboard. It requires the existing simulator and a bridge targeting 8787; see README. Do not launch another Gazebo stack over a running one.
4. Open `http://127.0.0.1:8787` in your desktop browser. Allow microphone access only when you click **Record voice**. Check the selected microphone and speaker/headphone volume off-camera.
5. Plan the API budget: **at most two live 105B planning calls for this verification session**, failed calls included conservatively. Do not double-click Compile or retry after an uncertain response. Recording another live mission after using the allowance requires fresh approval. Saaras transcription and Bulbul speech are separate metered calls, not free buttons.
6. Ask your friend for recording consent. Prefer screen-only capture with their voice if they consent; no name or face is required. Check that the capture includes browser audio and their microphone. Do not invent feedback or coach the friend through the task.
7. The saved Checkpoint 3 PDF lists **December 27, 11:59 PM IST**. The resumption machine date is December 28. Confirm the organizer still accepts the submission; local preparation does not establish that the form is open.

## 2. Exact technical verification sequence

These are operator test instructions, **not a script to hand to the stranger**. If the friend is available, capture their real attempt in the same two-call allowance rather than spending two rehearsal calls and silently spending more to record.

### Call 1 — spoken English, exactly one explicitly named robot

Say into **Record voice**:

> Send only robot one to the north zone, then return it to the exact place where it started. Keep robot two stationary.

1. Stop recording (automatic limit: 15 seconds). Inspect the **Saaras transcript** and automatic language badge. The UI has no language dropdown. Do not compile if robot number, north destination, or return requirement was lost. Record a recognition failure honestly rather than presenting an edited transcript as untouched recognition.
2. Click **Compile mission once**. Before approval require: `mission=round_trip`, `zone=north`, `robot_count=1`, `robot_selection=r1`, `selected_robots=[R1]`, `return_to_origin=true`, English detected language and an appropriate English summary. This sentence is a proposed live test, not a claim of an already successful live result.
3. Keep the review card visible briefly: neither robot may start before approval. If anything is wrong, **Reject / Discard**; do not deploy a wrong plan merely to complete the video.
4. The human clicks **Approve & deploy**. Capture R1's `outbound → returning → done` phases, while R2 has no goal and remains stationary. Capture origin markers and completion, not just outbound motion. Typical verified offline north trip duration is about 58 seconds; allow actual completion, not a fixed editing deadline.
5. Acceptance: only R1 receives nonzero velocity commands; R2's displacement stays below 0.05 m over the mission; R1 reaches the north waypoint within 0.35 m and its captured origin within 0.30 m. Capture telemetry to support the claim. The controller's arrival tolerance is 0.22 m; do not claim a zero-error return.

### Call 2 — spoken Indian-language/English code mix, opposite robot

Use a language the speaker genuinely knows. Example candidate phrases (not live-verified claims):

- Tamil/English: **“Robot two mattum south zone-ku poi, start panna idathukku thirumbi varanum. Robot one anga irukkattum.”**
- Hindi/English: **“Sirf robot two ko south zone mein bhejo, phir usi shuruaati jagah par wapas lao. Robot one ko mat hilao.”**

Repeat transcription → review → one compile → human approval. Require `round_trip / south / robot_count=1 / robot_selection=r2 / selected_robots=[R2] / return_to_origin=true`, with the detected primary Indian language. R1 must remain stationary. Observe the full outbound-and-return sequence. Do not generalize two successful examples into an all-language accuracy claim.

### Safety and voice feedback — no extra planning needed

- During one approved trip, click **Pause**, show both robots stopped, optionally **Replan A*** while paused, then **Resume**. Replanning must not release pause or lose the captured origin.
- After a completed trip, click **Speak fleet status** once. Confirm that Bulbul audio is audible, matches the actual state, and uses the detected language. Unsupported TTS languages should explicitly fall back to English. A valid WAV response alone does not prove the user heard it.
- Demonstrate **EMERGENCY STOP** and then **Resume**: the fleet must stay `Held`. Do not claim a moving emergency stop if it was pressed only after completion. An optional moving safety demonstration can use an explicitly labelled offline preset, with human approval, without another paid planning call.
- **Reset** clears goals, obstacles and the latch; it does not teleport robots to fixed bases. A new approved mission can also release the E-STOP latch under the existing application contract. Keep that behavior visible and truthful.

## 3. Recording order

1. **Consent and context (10–15 seconds):** identify this as a simulated fleet and show dashboard, Gazebo and RViz2; keep keys out of frame.
2. **Uncoached attempt:** hand the ready dashboard to the friend. Give no tutorial. Let them use the visible controls/examples and choose an allowed mission. Keep the first attempt, including hesitation and mistakes.
3. **Review and human approval:** show the transcript, detected language, selected robot, destination and return requirement. Record whether the friend finds and understands approval unaided.
4. **Full mission evidence:** keep both robots visible through outbound, return and completion. Include Pause/Resume if the friend uses them. Do not cut around unexpected movement or failure and imply uninterrupted success.
5. **Feedback:** capture localized status playback and ask, after their attempt, what was unclear or surprising. Preserve their actual words; distinguish your interpretation from their quote.
6. **Close:** show the honest outcome, the safety control and one observed usability issue. A second language attempt is optional if it fits the remaining two-call allowance. The form says “short recording”; it does not impose the former script's three-minute schedule.

## 4. Final submission checklist

Based on the local **Checkpoint 3: The Stranger Test** PDF:

- [ ] Confirm the organizer accepts the submission after the saved deadline.
- [ ] Full name and the same registration email, entered by the participant.
- [ ] Project name: **Astra Connect**; track: **Open Initiative**, if still the registered track.
- [ ] One-line description: “An approval-gated multilingual mission coordinator for two simulated robots, using Sarvam speech and structured planning with ROS 2/Gazebo.”
- [ ] Who tried it: a truthful relationship such as “a college friend”; no name is needed.
- [ ] “Could they use it without your help?”: select **Yes**, **With a little help**, or **Not yet** from what actually happened.
- [ ] Describe where they actually got stuck or what surprised them.
- [ ] Name one fix made or planned **because of that observed feedback**. Do not relabel pre-test engineering fixes as user feedback.
- [ ] Upload the consented short recording to a supported service; ensure anyone with the link can view it and test access signed out.
- [ ] Inspect recording and repository for secrets. Do not upload a key-entry terminal or raw credentials.
- [ ] Confirm the intended fixes are committed/pushed and state exactly which branch contains them. Do not claim new GitHub Actions results until observed.
- [ ] Submit the real recording URL and actual answers at the form URL printed in the saved PDF: https://tally.so/r/X5qPvY . Its present availability has not been checked.
- [ ] Keep the submission confirmation if the form provides one. Preparing files or uploading a video is not itself proof of submission.
