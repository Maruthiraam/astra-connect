#!/usr/bin/env bash
# Optional live RViz check. Does not launch or stop the simulator or existing RViz.
set -eo pipefail
: "${ROS_DOMAIN_ID:?Set ROS_DOMAIN_ID to the running simulation domain}"
: "${DISPLAY:?Set DISPLAY to the X11 display for the verification window}"
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(cd -- "$here/../.." && pwd)
source /opt/ros/humble/setup.bash
if [[ -f "$root/ros2_ws/install/setup.bash" ]]; then
  source "$root/ros2_ws/install/setup.bash"
fi
set -u
build_dir=${RVIZ_VERIFY_BUILD_DIR:-/tmp/astra-rviz-verify-build}
cmake -S "$here" -B "$build_dir" -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build "$build_dir" -j2

evidence=$(mktemp -d /tmp/astra-rviz-evidence.XXXXXX)
mkdir -p "$evidence/home" "$evidence/ros-log" "$evidence/config" "$evidence/cache"
# Preserve X authentication before isolating preferences and all runtime artifacts.
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
export HOME="$evidence/home" ROS_LOG_DIR="$evidence/ros-log"
export XDG_CONFIG_HOME="$evidence/config" XDG_CACHE_HOME="$evidence/cache"
export ROS_HOME="$evidence/home/.ros"
printf 'EVIDENCE_DIR=%s\n' "$evidence"
cd -- "$evidence"
set +e
"$build_dir/astra_rviz_verify" \
  "$root/ros2_ws/src/astra_connect_sim/rviz/astra_connect.rviz" \
  "$evidence/render.png" "${RVIZ_VERIFY_WAIT_SECONDS:-15}" 2>&1 | tee "$evidence/status.log"
statuses=("${PIPESTATUS[@]}")
status=${statuses[0]}
if [[ ${statuses[1]} -ne 0 ]]; then status=2; fi
printf 'HARNESS_EXIT=%s EVIDENCE_DIR=%s\n' "$status" "$evidence"
exit "$status"
