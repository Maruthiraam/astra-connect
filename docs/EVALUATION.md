# ASTRA Connect — evaluation and stranger-testing kit

**Public demo:** https://astra-connect.vercel.app

**Source:** https://github.com/Maruthiraam/astra-connect

**Walkthrough:** [three-minute demonstration](../DEMO_SCRIPT.md)

**Evidence:** [current verification](EVALUATION_VERIFICATION.md), [historical deployment record](PUBLIC_WEB.md)

## What to evaluate

ASTRA Connect separates language interpretation, mission validation, explicit human approval and deterministic simulated execution. The public website runs a two-robot grid simulation in an isolated browser tab. It does not operate hardware or a remote ROS fleet.

The free mode uses exact curated multilingual sentences and a mission builder, **not AI**. Optional Saaras v4 → Sarvam 105B → Bulbul v3 integration is implemented behind a private server-side boundary, but remains disabled. Mocked contract tests do not establish real model quality, microphone accuracy or production credential readiness.

## Submission checklist

### Prepared in the repository

- [x] Public URL, project purpose, screenshots and first-mission instructions are prominent in the README.
- [x] Browser and local Python/ROS/Gazebo environments are distinguished.
- [x] Mission assignment, preview/approval, route planning, origins, obstacles and stop controls are documented.
- [x] No-cost three-minute public demonstration instructions are available.
- [x] Safety, privacy, paid-access boundaries and known limitations are stated.
- [x] A reproducible verification report distinguishes automated checks from genuine user research.
- [x] A consent-based stranger-testing protocol and blank feedback record are provided below.

### Owner actions before final submission

- [ ] Confirm the event's current eligibility, track, deadline, required fields and judging rules in the actual submission portal. No portal submission or rule check is claimed here.
- [ ] Confirm any third-party asset permissions and choose an explicit repository license. There is no root LICENSE; ROS package metadata alone does not license the whole project.
- [ ] Record and review a real three-minute screen demonstration; no published video currently exists. Keep credentials, personal tabs and notifications off camera.
- [ ] Collect genuine first-use feedback from people who did not build the project. Do not label agent/browser automation as stranger testing.
- [ ] Test on at least one physical phone and another browser engine; Chromium responsive emulation is not a physical-device test.
- [ ] Reopen the public URL from a fresh/private browser immediately before submitting. Confirm **Live Sarvam AI LOCKED**, first-mission completion and Reset after emergency stop.
- [ ] Attach actual evidence and feedback only, including failures and unresolved issues. Do not promise physical safety, arbitrary offline language comprehension or guaranteed deadlock-free planning.
- [ ] If live AI is required by the event, obtain explicit owner approval for a small monetary/request budget and a separate private test. Do not enable unrestricted public paid access.

## Three-minute demonstration

Use [DEMO_SCRIPT.md](../DEMO_SCRIPT.md). It names the actual public UI controls and does not require installations, credentials, microphone permissions or paid requests. Keep the page in the foreground: hidden tabs pause a running mission. On a phone, scroll below the composer to see the arena and its safety controls.

## Genuine stranger-testing protocol

### Recruit and obtain consent

Aim initially for 3–5 consenting adults who have not used ASTRA Connect, with a mix of desktop and phone users. This is a small usability sample, not a statistical claim about all operators or language communities.

Send only the public URL and this neutral invitation:

> We are testing the clarity of a simulated robot-control website, not your ability. It uses no physical robots and the free demo makes no paid AI calls. Please try it without coaching and tell us what confuses you. You may stop at any time. May we take anonymous notes? Recording is optional and needs your separate permission.

Use participant IDs such as P01, not names. Do not ask for an API key, account, microphone recording or private operator token. No hidden analytics or automatic feedback collection is added. Share a recording or exact quote only with permission; agree on storage, who can access it and a deletion date before collecting it.

### First-use tasks (approximately 5–8 minutes)

1. **Understanding:** “What do you think this website does? Is it controlling real robots?” Ask before explaining the product.
2. **First mission:** “Make both robots visit their destinations and return.” Do not name buttons. Observe whether the participant notices the approval step and can explain what is about to move.
3. **Assignment:** After Reset, “Send only the support robot to the south zone and leave it there.” Observe whether they find robot selection and turn off return-to-start. Ask what the other robot should do.
4. **Recovery:** “Bring that robot back to where this mission started.” Observe whether they understand that **Return to origin** needs approval.
5. **Obstacle and pause:** Start a fresh round trip. “Pause it, put an obstacle in its path, update the route, then continue.” Observe whether they distinguish Pause, Replan and Resume.
6. **Safety:** “Stop this mission so Resume cannot restart it.” Observe Emergency stop and Reset discovery. Explain simulation-only safety afterward, not as a hint before the task.
7. **Language boundary:** “Try a request of your own, then one of the supplied examples.” Record whether exact-preset restrictions and the locked live mode make sense. Do not ask them to unlock it.
8. **Navigation:** “Find what you would need to run the local robotics version and one important limitation.” On mobile, record scrolling/discoverability problems rather than silently helping.

If stuck, allow up to 60 seconds before asking whether they want a hint. Record the hint verbatim and label the task **assisted**, not successful unassisted. Stop immediately if they ask. Any timed result must come from an actual session; automated accelerated clocks are not human task times.

### Ask neutral follow-up questions

- What did you expect each control to do? What surprised you?
- What made it clear or unclear which robot would move and when?
- How do Pause, Hold and Emergency stop differ in your understanding?
- Did you think the free commands were AI? What led you to that conclusion?
- Where would you expect to find the next action on your phone?
- What is the single most confusing part? What would you change first?
- How confident are you that you can repeat the task, from 1 to 5, and why?

Do not ask leading questions such as “Was the safety feature impressive?” or coach people into positive testimonials.

### Blank feedback record — copy for each real session

```text
Participant ID:
Date/time and tested site version/checkpoint:
Consent to anonymous notes: yes/no
Separate recording/quote permission: yes/no/not requested
Device, operating system, browser/version, viewport if known:
Prior robotics/programming experience (optional):
Task:
Expected action, in participant's own words:
Observed actions:
Outcome: unassisted / assisted / failed / not attempted
Elapsed time (only if actually measured):
Hints supplied:
Exact quote (only if consented; otherwise paraphrase and label it):
Error message or reproduction steps:
Confidence 1–5 and explanation:
Observer interpretation (separate from observation):
Proposed fix and severity:
Evidence filename (redacted; optional):
Agreed access/deletion date:
Retest outcome: not run / observed result
```

### Report honestly and prioritize

Publish aggregate results with denominators: e.g. “2 of 4 participants completed without hints,” only after four real observations. Separate unassisted success, assisted success, failure and not attempted. Report device distribution, exclusions, observed task times and dissenting feedback. With permission, retain redacted raw notes so claims can be checked.

Treat unexpected motion before approval, ineffective emergency stop, exposed credentials or unauthenticated paid access as release blockers. Next fix task-blocking confusion and inaccessible controls. Cosmetic requests can wait. Reproduce reported defects in a separate deployment checkout, add regression tests and retest with a consenting participant; do not overwrite ongoing ROS/Gazebo development.

**No genuine participant sessions or testimonials were collected by this automated review.** Fill this record only after people actually participate.

## Live Sarvam readiness gate — keep closed

Before any approved paid trial, review [LIVE_SARVAM.md](LIVE_SARVAM.md): dedicated server-side credentials, private operator authorization, exact HTTPS origin, durable shared minute/day reservations, provider-side spending controls and alerts. Validate Redis permissions/Lua operation privately; the current mocked tests are not a real Upstash check. Choose a strict owner-approved budget before testing human speech or current model behavior. A request-count cap is not a guaranteed monetary cap.

The public demo remains useful without that trial. Do not run `verify_live.py`, provide operator credentials to visitors, or change `LIVE_SARVAM_ENABLED` merely to complete this checklist.
