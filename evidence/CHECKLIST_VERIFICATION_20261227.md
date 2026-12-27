# Live checklist verification — 2026-12-27

## Outcome and scope

Fresh verification succeeded against **actual Gazebo Classic, gzclient and RViz2**, not just unit tests. Both simulated robots completed three destination-and-return missions through the dashboard HTTP/approval pipeline. One of the consecutive missions was typed, compiled and approved in the managed browser. The next mission ran without reset, capturing new fractional origins.

All pre-existing Antigravity/Tirion edits, historical evidence and application files were preserved. This session added only verification helpers and new evidence. No packages were installed, no GitHub operations were performed, and no paid API calls were made. The launcher used `--demo` with `SARVAM_API_KEY` removed from its environment.

**Unresolved checklist item:** background tasks #76/#77 cannot be retrieved here. `task_output` reports that they do not belong to this session; current history and the open-session list contain no owning session. Existing `ros_verification.json`, `rviz_verification.txt` and regression evidence were preserved, but are not represented as recovered task results.

## Regression and live counts

- Full discovery with Humble sourced: **58 tests passed, 0 failures, 0 skips**, 5.086 seconds. Output: `checklist_regression_20261227.txt`.
- **3 completed two-robot round trips / 6 successful returns**. First run included two obstacle injections; next two were consecutive without reset.
- **2 RViz runtime harness runs passed**. Both RobotModel displays enabled; six links and seven healthy status entries per model; zero display errors; nontrivial actual render PNGs.
- Additional live checks passed: pause/resume, latched E-STOP, refused resume after E-STOP, physical obstacle spawn, browser Reset, physical obstacle deletion, marker cleanup and clean process shutdown.
- Both new Python verification helpers passed syntax checks and were executed successfully. `git diff --check` passed. No application regression failures required production-code changes.

## Fractional origins, tolerance and no-circling evidence

The production controller threshold remains **0.22 m**. Verification acceptance is **Euclidean position error <= 0.30 m**, relative to each mission's captured origin, not a rounded grid cell or fixed base. This is not a claim of zero physical position error or return to the original heading.

| Run | Robot | Captured origin (m) | Final dashboard pose (m) | Error (m) |
|---|---|---|---|---|
| Obstacle round trip, 85.3 s | R1 | (1.613, 1.005) | (1.703, 1.193) | 0.208 |
| Obstacle round trip, 85.3 s | R2 | (1.595, 6.006) | (1.692, 6.191) | 0.209 |
| Browser-approved, 57.3 s | R1 | (2.8827575583, 1.0114921159) | (2.905, 1.220) | 0.209691 |
| Browser-approved, 57.3 s | R2 | (1.6993782369, 6.2036306171) | (1.787, 6.385) | 0.201426 |
| Consecutive, 58.2 s | R1 | (2.9055779926, 1.2214804313) | (2.928, 1.429) | 0.208727 |
| Consecutive, 58.2 s | R2 | (1.7871907624, 6.3857782415) | (1.890, 6.564) | 0.205749 |

The first run compares sampled dashboard origins. For the consecutive runs, the verifier records the **unrounded final waypoint of each ROS return Path**, retaining the exact captured fractional target; the JSON report contains full floating-point values. Destination phases were observed near north `(10,1)` and south `(10,6)` before accepting returns.

After each consecutive mission, the verifier observed five seconds of `Completed` state and fresh `/cmd_vel` messages: linear and angular commands were zero throughout. Maximum position drift was **0.001415 m**, and maximum yaw change was **0.003 rad**. Thus no post-completion circling was observed in these windows.

There were 99 and 84 samples with both robots commanded to translate simultaneously. Minimum observed robot separation was 3.142 m and 3.206 m respectively. This verifies simultaneous travel on these routes, not adversarial close-quarters peer-yield behavior.

## Safety, obstacles and reset

- First round trip: obstacles `(3,3)` and `(5,6)` injected on outbound/return progression; two replans; both robots completed successfully.
- Additional safety run confirmed real Gazebo model `dyn_obs_3_3` at `(3,3,0.36)`, rather than only a dashboard overlay. Replanned paths excluded the obstacle cell, and the MarkerArray included `dynamic_obstacles`.
- Pause: zero commands; maximum three-second drift **0.002237 m**.
- E-STOP: five seconds of zero commands, maximum drift **0.002237 m**. Resume after E-STOP remained `Held`; no translation during the additional three-second observation.
- Browser Reset: `Ready`, zero commands, dynamic obstacles cleared, stale trail/obstacle namespaces removed. A fresh Gazebo query confirmed `dyn_obs_3_3` no longer existed.
- The first deletion-verification assertion was too strict: Gazebo emits its missing-model diagnostic on **stdout with exit 0**, not empty stdout. That failed harness result is preserved in `checklist_reset.TlUHUp/report.json`; `checklist_reset_confirmed.nTvu4v.json` records the corrected interpretation and a fresh query. No application change was needed.

## Representation and ROS graph

- Dashboard remained in authoritative `ros2_gazebo` mode. Browser screenshots captured live returning phases, latched E-STOP and final Ready state; browser console had no entries.
- At stationary snapshots, independent `gz model -p` world coordinates agreed with odometry, dashboard telemetry and robot label markers. Largest recorded world/dashboard difference in the consecutive-mission snapshots was **0.000582 m** (the test limit was 0.03 m).
- Final browser telemetry displayed `(2.62,1.19)` and `(2.84,7.04)`, consistent with reset-check Gazebo poses `(2.61886,1.19406)` and `(2.83704,7.03843)` after UI rounding.
- Both TF trees resolved from `map` through namespaced `odom`, `base_footprint`, `base_link`, both wheels, caster and LiDAR links.
- Each robot supplied 90-sample LiDAR scans in its own `lidar_link` frame, valid finite ranges, two finite wheel joint positions, proper odometry frames and nonempty planned paths in `map` during missions.
- Marker keys were unique. Observed namespaces: `bases`, `zones`, `walls`, `labels`, `robot_labels`, `robot_trails`, `dynamic_obstacles`. Reset snapshots retained only the static namespaces and robot labels, with a leading DELETEALL snapshot action.
- RViz rendered both actual RobotModels, scans, paths and markers without display errors. The saved PNGs are real render captures, not illustrations.

## Offline language execution

Browser input: `Visit the northern and southern zones, then return to your starting positions.` → Compile mission → Approve & deploy → both Gazebo robots completed a round trip.

The next consecutive mission used the existing curated phrase `Send both robots to their assigned destinations and return.` through the same approval API. The safety run used `Survey the northern and southern zones.` This tests the existing deterministic offline preset interface, **not arbitrary language understanding or live speech services**.

## Evidence index

- Regression: `checklist_regression_20261227.txt`
- Obstacle round trip / graph / original safety checks: `checklist_live_baseline.xohjca.json`
- Consecutive missions, exact targets, stop windows and consistency: `checklist_extended.38b9AP/report.json`
- Full consecutive-run samples: `checklist_extended.38b9AP/telemetry.jsonl` (**641 samples**)
- Physical obstacle, pause and E-STOP: `checklist_safety.lvYFHk/report.json` and adjacent `telemetry.jsonl`
- Reset and deletion: `checklist_reset.TlUHUp/` plus `checklist_reset_confirmed.nTvu4v.json`
- RViz runtime logs: `checklist_rviz.NFvQUF.txt`, `checklist_rviz_active.mmCnUh.txt`
- Gazebo screenshots: `gazebo_checklist_20261227.png`, `gazebo_estop_obstacle_20261227.png`
- RViz screenshots: `rviz_checklist_20261227.png`, `rviz_checklist_second_20261227.png`
- Runtime logs: `checklist_launch_ros_20261227.log`, `checklist_dashboard_20261227.log`, `checklist_shutdown_ros_20261227.log`
- Dashboard screenshots are attached to this session, not saved as workspace PNGs. SHA-256: navigating `57128a4bb0d2f2f74d87cc0283a6c9fa024a6beaeaf86dc32fd98267fe3e452c`; E-STOP `ff0856b50fb0a130022513103f6741b1be6a083b23d24b526706d24800522e8e`; Ready `fa17763282bbb23724ba85f0e7a1001fe5e86dfda33c910e6ee7f2c4226fa41a`.
- A sandbox-only connection-refused attempt is preserved separately as `checklist_live_baseline.YIZ8uL.json`; successful checks shared the host's X11 and local DDS/HTTP environment.

## Exact launch and verification commands

The existing built workspace was reused; no installation or rebuild was needed.

```bash
cd ~/Projects/astra-connect
runtime=$(mktemp -d /tmp/astra-checklist.XXXXXX)
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
export DISPLAY=:1
export HOME="$runtime/home" ROS_LOG_DIR="$runtime/ros-log" ROS_HOME="$runtime/home/.ros"
export XDG_CONFIG_HOME="$runtime/config" XDG_CACHE_HOME="$runtime/cache"
export GAZEBO_MASTER_URI=http://127.0.0.1:11365
export GAZEBO_MODEL_DATABASE_URI=""
mkdir -p "$HOME" "$ROS_LOG_DIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
env -u SARVAM_API_KEY ./start_astra.sh --demo --ros --port 8786 --domain 65
```

Open the dashboard at `http://127.0.0.1:8786`. The launcher may choose a higher port if this one is occupied; use its printed port in verification commands. `DISPLAY=:1` and the pre-existing XAUTHORITY were valid on this host.

In another terminal, from the repository root:

```bash
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=65
export GAZEBO_MASTER_URI=http://127.0.0.1:11365
python3 -B -m unittest discover -v
python3 -B tools/verify_ros.py --port 8786 --mission
output=$(mktemp -d "$PWD/evidence/checklist_repeat.XXXXXX")
python3 -B tools/verify_checklist.py --port 8786 --output "$output"
# When WAITING_FOR_BROWSER_APPROVAL appears, compile and approve the
# English round-trip sentence above in the dashboard. The verifier
# observes that mission and approves the next consecutive one itself.
ROS_DOMAIN_ID=65 DISPLAY=:1 bash tools/rviz_verify/run.sh
```

`tools/capture_gazebo.py WINDOW_ID NEW.png` is an optional application-only X11 capture helper; it validates the Gazebo window title and captures its compositor pixmap without other applications or desktop content. Window IDs must be obtained fresh, not reused from this run.

## Remaining limitations / defects

No application failure was observed in the exercised scenarios. Task #76/#77 provenance remains unrecovered. Collision/contact instrumentation, adversarial robot encounters, unmodeled obstacle discovery, prolonged endurance, arbitrary NLP and real microphone/audio were not verified. Stop observations were bounded (five seconds after completion), and finite return tolerance can accumulate position offsets over repeated missions because each new mission captures its then-current position.

Historical README/TEST_RESULTS counts were deliberately not rewritten. Use this report for this fresh run. After evidence collection, the launcher shut down cleanly; independent process and socket checks found no remaining gzserver, gzclient or RViz2 and no dashboard listener on port 8786. Existing user processes were not stopped.
