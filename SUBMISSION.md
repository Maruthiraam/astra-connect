# ASTRA Connect — final submission information

**Final form:** https://tally.so/r/GeLR4p  
**Operator deadline:** 29 December 2026, 23:59 IST. The form currently states “Dec 30, 12:00 AM IST.” Use the earlier deadline.

The form and its publicly delivered field definitions were inspected during recovery. **No form was submitted, video uploaded, or personal registration information invented.** Only the team leader submits, once per team.

## Links

- Public repository: https://github.com/Maruthiraam/astra-connect (anonymous browser access and Public label verified).
- Final local implementation branch: `release/final-20261229`. Use the published branch and commit reported at handoff; do not assume the default branch contains the final local fixes.
- Live link: https://astra-connect.vercel.app (existing public preview opened successfully; unchanged).
- Demo video link: **USER MUST RECORD, UPLOAD AND INSERT A PUBLICLY VIEWABLE LINK.**
- Social media posts: **USER MUST INSERT 1–2 ACTUAL POST LINKS.** This is a required field in the final form.

## Prepared answers

### Project name / track

**ASTRA Connect** / **Open Initiative** (confirm it matches the registration).

### Your project in one line

An approval-gated multilingual mission coordinator for two simulated robots, using Sarvam speech and structured planning with ROS 2/Gazebo.

### What problem does it solve, and for whom?

Robotics students and operators may express a task more naturally in an Indian language or a mix of languages than in robot commands. ASTRA Connect makes that intent inspectable: it turns speech into a small mission proposal, shows exactly which simulated robot will move, and requires approval before deterministic execution. It is an educational simulation prototype, not a certified industrial safety system or deployed hardware controller.

### How does it work?

A browser records real microphone audio for up to 15 seconds. The local Python server sends it to Saaras v4 and returns the transcript for review. Sarvam 105B maps the text to a constrained mission schema. Validation checks mission, zone, robot count/selection and return semantics; the user sees pinned robot assignments before approval. The ROS 2 bridge dispatches the approved plan to an A* navigator, Gazebo simulates differential-drive robots, and actual odometry/LiDAR feed the dashboard and RViz2. Bulbul v3 can speak observed fleet status. Emergency stop and a steady-clock dashboard-heartbeat watchdog clear active goals. Lost ROS telemetry never silently becomes standalone simulated success.

### Which Sarvam products or models did you use, and for what?

- **Saaras v4 (`saaras:v4`)**: speech-to-text, automatic language detection or an explicit language hint, via `/speech-to-text`.
- **Sarvam 105B (`sarvam-105b`)**: structured mission interpretation, via `/v2/chat/completions`. Its output is validated and approval-gated, not sent directly to motors.
- **Bulbul v3 (`bulbul:v3`, speaker `shubh`)**: WAV status speech, via `/text-to-speech`, using the supported `language_code` field. Status comes from telemetry rather than a model's claim of success.

Use the current results in `TEST_RESULTS.txt` to describe **what was actually live-tested**. Mocked regressions, synthetic-input provider tests and human-microphone tests are different evidence classes.

### Which Indian languages does it support?

The UI offers Auto plus English, Hindi, Telugu, Tamil, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi and Odia. The STT boundary accepts 23 provider language codes; Bulbul output supports the 11 listed UI languages and explicitly falls back to English for others. This is supported integration behavior, **not a measured accuracy claim across all languages**. Select appropriate form checkboxes and state the actually tested subset from the final evidence. Code-mixing depends on provider recognition and interpretation and still requires human review.

### Login details or steps to try it

The public live link requires no login and demonstrates approval-gated **offline browser simulation**. Choose Try demo, preview a round trip, review the robot assignments and approve it. It does not connect to the local Gazebo fleet and has no public paid Sarvam proxy.

For the genuine voice/ROS version, clone the repository's final-release branch, follow README installation, privately configure your own Sarvam API key with `python3 tools/configure_sarvam.py`, then run `./start_astra.sh --live --ros --port 8787 --domain 66` from a desktop terminal. Open the printed localhost URL, record a command, review its transcript and plan, approve, and observe the actual trip and spoken status. The video demonstrates the configured local installation. Never put credentials in this form.

### Anything else you want the judges to know?

The deployed preview and local robotics application are intentionally different. The final local branch preserves the existing preview rather than replacing its deployment under deadline pressure. All motion is inside simulation. Verification artifacts distinguish provider tests, human-audio acceptance, mocked regressions and historical results. Reset clears goals and safety state without teleporting robots. The current evidence and remaining limitations are documented in README and TEST_RESULTS.txt.

## Fields the participant must supply truthfully

- Full name and the same email used for registration.
- Solo/team choice. For a team: team name, teammate 1 name/email are required; teammate 2 and 3 fields are optional in the delivered form.
- The actual demo video URL and 1–2 actual social-post links.
- Whether the TTS feedback form has really been submitted. The form links to https://tally.so/r/jex4QY when answering No; do not claim feedback was sent without doing it.
- Final “I confirm” that the repository is public and **all** links open without access requests. Test the video/social links signed out before checking this.

## Mandatory readiness gates

| Gate | Evidence / action |
|---|---|
| Public repository | Anonymous GitHub access and Public label verified; publish final branch and identify exact commit. |
| Accurate README | Updated for current local UI, safety/watchdog behavior and public-preview separation; match final test evidence. |
| Genuine Sarvam integration | Run live tests with existing credits only; never substitute mocked results. See final evidence for actual status. |
| Working demonstration | Actual local microphone, Gazebo motion/return and audible feedback must appear in the recorded take. Video link remains participant-owned. |
| No exposed secrets | Ignored owner-only `.env`; exact current-key and selected-pattern scan recorded. Scan is bounded assurance, not proof against every possible secret. |
| Submission information | Technical answers prepared here; identity, video, social links and final form confirmation remain participant actions. |

## Last-mile order

1. Finish the actual human speech rehearsal; reject any incorrect robot or zone before approval.
2. Record using `DEMO_SCRIPT.md`; inspect and upload the genuine clip.
3. Test repository, preview, video and social-post links signed out.
4. Enter the prepared answers and truthful personal fields at the final form, review, then submit before the deadline.
5. Save the real confirmation. A prepared Markdown file or successful Git push is **not** a submission receipt.
