# Live agentic multi-robot verification — 2026-12-30

Branch: `release/final-20261229` (base commit `b999129`; uncommitted agentic work preserved, not merged to `main`).

Stack verified: dashboard `http://127.0.0.1:8789`, `ROS_DOMAIN_ID=67`, Gazebo Classic 11 + RViz2 + ROS 2 Humble, launched with:

```bash
export DISPLAY=:1 GAZEBO_MASTER_URI=http://127.0.0.1:11367 GAZEBO_MODEL_DATABASE_URI=""
./start_astra.sh --live --ros --port 8789 --domain 67
```

`results.json` aggregates all 14 scenarios (14/14 passed). Each `S*.json` contains the original command, resolved objective/target, world-state snapshot, plan/tasks, sampled trajectory, final poses/errors, safety metrics (minimum inter-robot distance, minimum LiDAR clearance, wall-cell intrusions, max observer velocity), outcome/pass flag, failure reasons (empty when passed), and screenshot paths. The 54 PNG captures in this directory are a mix of mid-motion/final Gazebo, mid/final RViz2, and dashboard captures (dashboard captures for S01, S06, S10, S11 and S13).

## Provenance distinction

- **S02 is the one new live paid Sarvam 105B `/api/plan` call in this verification:** Tamil destination-exchange command submitted through the dashboard, response `source=sarvam`, detected language `ta-IN`. No further paid Sarvam calls were made after this scenario.
- **S01 and S03–S14 (including the S13 post-restart Tamil follow-up) are `offline_presets`:** deterministic preset/parser planning executing live on the ROS 2 / Gazebo fleet. They are not AI/Sarvam calls and must not be presented as live Sarvam output.
- **Existing earlier live Sarvam reasoning evidence is preserved untouched:** `evidence/live_agentic_20261230/sarvam_live_results.json` (7/7 OK, including G1/G2/G3/G4/tool-call transcripts). It was not re-run or overwritten.
- Historical older evidence under `evidence/` is separate and not substituted for these runs.

## Scenarios (all executed live on the domain-67 Gazebo fleet)

| ID | Scenario | Planning provenance | Result | Key measurements |
|---|---|---|---|---|
| S01 | Survey north/south | offline preset | PASS | 30.33 s; final R1 [9.791,1.010] err .209 m, R2 [9.796,5.990] err .204 m; min separation 4.088 m; 0 wall intrusions |
| S02 | Tamil destination exchange (live Sarvam) | **live Sarvam 105B** | PASS | 15.12 s; `ta-IN`, `source=sarvam`; final R1 [9.796,5.984] err .205 m, R2 [10.000,1.201] err .201 m; min separation 0.916 m; 0 wall intrusions |
| S03 | Safe undo after exchange | offline preset + MissionMemory undo | PASS | 16.35 s; R1 [9.792,1.020] err .209 m, R2 [10.003,5.792] err .208 m; min sep 0.790 m |
| S04 | Reverse intersecting exchange | offline preset | PASS | 15.10 s; R1 [9.791,5.981] err .210 m, R2 [10.000,1.211] err .211 m; min sep 0.970 m |
| S05 | G4 return to origin | offline parser | PASS | 16.62 s; returned to captured origins; R1 err .205 m, R2 err .211 m; min sep 0.740 m |
| S06 | G1 nearest to centre + hold other | offline parser | PASS | R1 selected via shortest reachable A* path; R1 [5.792,3.975] err .209 m; R2 drift 0.000 m / excursion 0.000 m; 17.14 s |
| S07 | Nearest available to north | offline selection | PASS | R1 selected; final [9.791,1.013] err .209 m; unselected R2 drift 0.000 m; 30.24 s |
| S08 | Pause R1, R2 continues, resume R1 | offline preset | PASS | While paused R1 `Paused` drift 0.000 m over 4 s; R2 `Moving` advanced 1.264 m; final errors .207/.209 m; 35.30 s |
| S09 | Dynamic obstacle + bounded replanning | offline preset + live `/api/obstacle` cell [4,3] | PASS | 1 replan; completed 37.56 s; final errors .207/.201 m; min sep 2.811 m; 0 wall intrusions |
| S10 | Latched E-STOP + recovery | offline preset + live `/api/estop` | PASS | Held, 0.000 m drift while latched and after refused resume/replan, goals cleared; fresh return mission completed 13.60 s; final errors .208/.212 m |
| S11 | Conditional failover `if_r1_blocked` | offline parser + live obstacle trap around R1 base cell [1,1] | PASS | R1 failed/stalled after neighbors [[2,1],[0,1],[1,2],[1,0]] blocked; R2 took over and reached [9.787,1.011] err .213 m; `Conditional reassignment completed task after R1 failed.`; 32.15 s |
| S12 | G2 sequential exchange (R1 first) | offline parser | PASS | R2 did not start own task before R1 finished (distance to its target 5.079 m, own goal never seen); R2 yielded occupied destination; final errors .209/.209 m; 20.76 s |
| S13 | Backend restart + mission-memory reconciliation | offline presets; dashboard restarted mid-mission | PASS | Wrapper/dashboard killed and new dashboard started while ROS navigator/bridge/gzserver PIDs survived; downtime 0.21 s; active mission reconciled and completed (29.07 s, final errors .211/.207 m); post-restart Tamil exchange followed successfully (offline parser, 14.91 s, errors .205/.203 m) |
| S14 | Cooperative area exploration | offline preset | PASS | Split waypoints across R1/R2; completed 38.83 s; final R1 [9.787,1.012] err .213 m, R2 [9.796,6.011] err .204 m; min sep 1.190 m |

All scenarios reported 0 wall-cell intrusions; minimum LiDAR clearance across sampled trajectories was 0.185 m (the arena's configured clearance floor).

## Defects found and fixed during live verification

1. **Conditional failover hang (S11):** `mission_navigator.py` `on_scan` cleared `blocked_since` whenever `front_blocked` was false, so a fully trapped robot with an empty path never reached the 2 s no-path failure timeout. Removed that clearing; added regression `test_scan_callback_does_not_clear_no_path_blocked_since`.
2. **Sequential exchange repeated yielding (S12):** an already finished idle peer kept being asked to yield the destination. `_yield_idle_peer` now ignores peers in `done`/`failed` phase as well as active-goal/paused peers; added regression `test_finished_yield_peer_does_not_yield_repeatedly`. The live driver was also corrected to ignore the prior mission's terminal status and to sample R2's own-goal observation only after the sequential mission actually starts.
3. Earlier fixes still present and tested: deterministic peer detour, conditional recovery restoring `Running`, and idle-peer yielding off an incoming robot's destination.

## Automated regression evidence

- Full Python/ROS suite: `source /opt/ros/humble/setup.bash && python3 -m pytest --ignore=google-cloud-sdk -q` → **131 passed, 1 warning** (`pytest_full.txt`). Warning is an existing Python 3.11 `ConstructUnits` private-attribute warning in `test_ros_config.py`.
- Dashboard JS suite: `node test_dashboard.js` → **47 passed, 0 failed** (`node_test_dashboard.txt`).
- Targeted navigator suite during fixes: `test_ros_navigator.py` → **32 passed**.

## Limits and caveats

- All Sakvam tests in the unit suite are mocked; only S02 in this archive (plus the preserved earlier 7-call reasoning archive) represents live Sarvam API use.
- S11's R1 failure was deliberately induced with four live `/api/obstacle` cells around R1's base, not by hardware failure.
- G1 nearest-to-centre uses deterministic shortest reachable A* path length, not Euclidean straight-line distance; from the bases this selects R1 (8 steps to center) over R2 and records that rationale.
- Live human microphone/STT, audible Bulbul playback, and the human Stranger Test remain unverified by this run.
- Final clean stack snapshot after verification: `final_stack_state.json` (`Ready`, domain 67); memory backup: `astra_memory_after.json`.
