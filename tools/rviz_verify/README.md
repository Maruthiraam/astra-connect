# Optional RViz runtime verification (ROS 2 Humble / Qt5)

This small standalone C++ harness loads the **existing, unchanged**
`ros2_ws/src/astra_connect_sim/rviz/astra_connect.rviz` with installed
`rviz_common`, `rviz_default_plugins`, and Qt5. It creates its own RViz window,
sets `use_sim_time=true`, lets RViz receive live topics for approximately 15
wall-clock seconds, then prints recursive display status and robot link
properties. It does not start or stop Gazebo, the existing RViz, or ROS nodes
other than its own. No package installation or network download is needed.

## Run against an already-running simulation

From this directory, with access to the same X11 session and DDS domain:

```bash
ROS_DOMAIN_ID=64 DISPLAY=:1 bash run.sh
```

`GAZEBO_MASTER_URI` is not used by this ROS 2 subscriber. Keep the simulation's
usual value in the environment if desired. The wrapper sources installed Humble
and the local workspace overlay, builds under `/tmp/astra-rviz-verify-build`, and
prints a fresh `/tmp/astra-rviz-evidence.XXXXXX` directory containing:

- `status.log`: exact configuration path/SHA-256, environment domain/display,
  simulation time, every status property, robot link poses, and PASS/FAIL summary;
- `render.png`: **only this harness's Ogre render target**, not the desktop or
  any other application, obtained using RViz `captureScreenShot()`;
- isolated HOME/config/cache and ROS log directories, so existing RViz preferences
  and configuration are not overwritten.

Optional environment variables: `RVIZ_VERIFY_WAIT_SECONDS` (integer 1–120,
otherwise 15) and `RVIZ_VERIFY_BUILD_DIR` (absolute build path, preferably `/tmp`).
A sandbox that blocks X11 or DDS needs explicit host access for the run. The
program opens a visible window and exits by itself after the observation period.
Do not interact with its RViz tools during evidence capture.

Exit **0** requires both `R1 Model` and `R2 Model` to be enabled, have actual
status properties with all levels `Ok`, and contain loaded link pose properties;
all reported display statuses must be free of `Error`. Simulation time must be
nonzero, and the PNG must decode as a nontrivial image (at least 100×100 and more
than eight sampled colors). Exit **1** means a runtime check failed; exit **2**
means invalid arguments/setup failure. Missing model displays fail closed.
Warnings in other displays are printed but do not alone fail the check.

This is a final-snapshot render/status check, not a navigation test, an assertion
that every optional topic produced messages, a pixel-perfect visual regression,
or a guarantee against later TF failures. Startup time-source-change warnings
can occur before the final healthy snapshot. RViz debug output can also show
missing preferred icon formats followed by normal fallback; distinguish those
from actual `STATUS ... level=Error` entries.

## Build or invoke manually

```bash
source /opt/ros/humble/setup.bash
source ../../ros2_ws/install/setup.bash
cmake -S . -B /tmp/astra-rviz-verify-build -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build /tmp/astra-rviz-verify-build -j2
# Prefer run.sh for isolated runtime settings and log capture.
# Binary syntax: astra_rviz_verify CONFIG.rviz NEW_OUTPUT.png [WAIT_SECONDS=15]
```

The binary refuses to overwrite an existing PNG. A manual invocation must retain
the sourced ROS environment (including Ogre library paths) and should use an
isolated HOME/config/cache as in `run.sh`.
