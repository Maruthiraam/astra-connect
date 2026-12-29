# Public website deployment

## Current evaluation follow-up

PR #1 was already merged as `f905870c94de443c9c5f11c5fcb1ecd28ab8ba1d` when the deployment checkpoint was resumed. See [current verification](EVALUATION_VERIFICATION.md), the [submission and stranger-testing guide](EVALUATION.md), and the [three-minute walkthrough](../DEMO_SCRIPT.md). The sections below preserve the original deployment record; their test counts and deployment-specific URL are historical.

## Original verified production

- Public website: **https://astra-connect.vercel.app**
- Vercel project: `astra-connect`, scope `hare-shri-raams-projects`.
- Verified deployment: `https://astra-connect-r2ps15ved-hare-shri-raams-projects.vercel.app` (the stable public alias above is the visitor-facing URL).
- Source branch: `deploy/public-web`, originally based on remote main `306341be5717`.
- Isolated development directory: `/home/shri/Projects/astra-connect-deploy`.
- The original `/home/shri/Projects/astra-connect` checkout and its uncommitted robotics changes were not edited.

The existing production deployment passed verification without changes to its application assets, so no replacement deployment was necessary. Later documentation, screenshots and verification tooling do not change its browser runtime.

## Implementation boundaries

`web/` contains the public landing page, responsive mission-control dashboard and dependency-free simulation engine. `tools/build-web.mjs` publishes an explicit static output directory, `dist/`, including the historical Gazebo image and live-mode documentation. The old root `index.html`, `connect.py`, `mission.py`, `sarvam_client.py`, ROS workspace and local startup scripts remain unchanged.

The browser owns an independent fleet per tab. Only deterministic grid ticks move robots; the SVG reads the actual fleet state. A* uses the original 12×8 arena and deterministic ordering. Sequential occupancy checks prevent collisions and head-on swaps. Mission previews pin assignments, require approval and are invalidated when relevant state changes. Single-robot commands do not silently expand to two robots. Origins are captured when a destination mission is approved.

Supported controls: destination selection, R1/R2/nearest/both assignment, surveys and round trips, approved return to origin, pause/resume, hold, reset, latched emergency stop, dynamic obstacle editing/injection, replanning, visible routes, progress and bounded event logs. Background tabs pause running missions. E-stop requires Reset, deliberately stricter than the historical local controller.

Exact multilingual offline presets are generated from `commands.py`:

```bash
python3 -B tools/export_web_presets.py --check
# Regenerate after intentionally changing the Python preset source:
python3 -B tools/export_web_presets.py
```

## Run and test locally

Use Node.js 22+ and Python 3.10+ for the parity tests:

```bash
npm ci
npm run check
npm test
npm run build
npx playwright install chromium
npm run test:browser
npm run dev
```

The local website is served at `http://localhost:4173`. The development server intentionally reports live Sarvam as disabled; it is not a production API server. No Python or ROS processes are required to serve the browser demonstration.

To repeat checks against the public deployment without paid calls:

```bash
ASTRA_TEST_URL=https://astra-connect.vercel.app npm run test:browser
ASTRA_TEST_URL=https://astra-connect.vercel.app node tools/verify-public.mjs
```

The verification script checks public HTTP access, security headers, disabled live status, rejection of unauthenticated paid actions, private-file/ROS-route absence, and byte-for-byte equality of deployed assets with `dist/`. Build first if comparing a fresh checkout. Its POST check only runs after confirming live mode is disabled, and supplies no operator credential.

## Verification results

| Check | Result |
|---|---|
| JavaScript syntax and static build | Passed |
| Browser engine tests | 16 passed, including Python A* parity, 79 presets and 140 obstacle-timing scenarios |
| Server-side Sarvam security/contract tests | 14 passed with mocked provider/Redis traffic |
| Local Chromium browser suite | 11 passed |
| Production Chromium browser suite | 11 passed: 8 public-demo scenarios plus 3 intercepted/mock live-mode scenarios |
| Existing Python mission, HTTP and Sarvam regressions | 64 passed |
| Existing local dashboard regressions | 21 passed |
| Production HTTP/security/assets verification | Passed; `/api/sarvam` reports `enabled: false`; unauthenticated POST returns 503 |
| Paid Sarvam calls during implementation/verification | 0 |

Production browser scenarios cover page loading without console errors, approval gating, dual movement and completed round trips, explicit R2-only movement with stationary R1, pause/resume, return-origin approval, obstacles/replanning, hold, E-stop/reset, exact multilingual commands, invalid text, offline operation after loading, map selection, independent visitors and locked live mode. Responsive layout was checked at widths 360, 390, 768 and 1440 pixels. Engine tests cover R1, R2 and nearest selection across all single destinations, blocked routes, no collisions/swaps and non-base origins. Three browser tests intercept the live endpoint to verify private headers, stale-response cancellation and invalid/rate-limited responses; they do not verify paid model behavior.

Evidence: [production HTTP checks](production-verification.json), [browser results](browser-verification.json), and [screenshots](screenshots/). Screenshots show the actual production site. Test clocks accelerate deterministic ticks; this is not a recording of a real human's first-use time.

## Vercel settings and publication

`vercel.json` sets no framework preset, `npm ci` installation, `npm run build`, and `dist` output. `api/sarvam.mjs` is a separate Node function with a 60-second maximum. The site uses same-origin assets and a restrictive Content Security Policy; no persistent ROS 2/Gazebo/RViz2 process runs in Vercel.

The project was created and deployed through authenticated Vercel CLI. A future authorized update can be deployed from this directory with:

```bash
npx vercel deploy --prod --yes --project astra-connect --scope hare-shri-raams-projects
```

No Git auto-deployment integration was configured. Pushing the deployment branch preserves `main`; merging and connecting automatic deployment are separate owner decisions. The optional new web CI workflow was omitted at the owner's request to avoid granting additional GitHub OAuth workflow permission. Existing repository workflows are unchanged. Web tests remain available through the commands above; remote CI results are not claimed here.

Do not configure live credentials for the free public demo. Live setup is documented in [LIVE_SARVAM.md](LIVE_SARVAM.md); server-side configuration, private authorization, shared minute/day limits and an operational provider spending cap must be reviewed before enabling it. Requests are counted globally using atomic Redis reservations. Failure of the limiter fails closed. Request-count limits are not monetary budget guarantees.

## Remaining limitations

- Simulation only. No physical robots, remote ROS bridge, sensor findings or safety certification.
- Sequential A* is not a completeness-guaranteed or globally optimal multi-agent planner. Blocked configurations stop safely and can need obstacle removal/replan/reset.
- Offline natural-language input is exact-preset matching, not arbitrary language understanding. Builder controls are always deterministic.
- Fresh page loading requires connectivity; no service worker/offline installation is included. State resets on refresh and is not shared between visitors.
- Real Sarvam speech/model/audio behavior and real Upstash credentials/Lua execution were not exercised; live mode remains disabled. The voice-feedback status template is English; supported detected languages select the voice, with an explicit English fallback for unsupported codes.
- No demonstration video was available in the repository. Historical Gazebo evidence is labeled as historical, not a live stream.
- The local ROS/Gazebo/RViz2 runtime was not rebuilt or rerun for this web-only deployment.
- Automated browser coverage uses Chromium; other browser engines and actual physical mobile devices were not tested.
