#!/usr/bin/env bash
# Astra Connect — one-command startup script.
# Launches the localhost dashboard and (when ROS 2 Humble + built workspace exist)
# Gazebo Classic 11, RViz2, mission_navigator, and dashboard_bridge.
# Cleanly terminates ONLY processes started by this script.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="demo"          # demo | live
USE_ROS="auto"       # auto | yes | no
GUI="true"
RVIZ="true"
START_PORT=8770
ROS_DOMAIN="${ROS_DOMAIN_ID:-0}"

usage() {
  cat <<EOF
Usage: ./start_astra.sh [options]

Options:
  --demo         Start offline preset mode (default; no Sarvam key needed)
  --live         Start live Sarvam mode (requires SARVAM_API_KEY in env)
  --standalone   Skip ROS 2 / Gazebo even if installed
  --ros          Require ROS 2 / Gazebo integration
  --no-gui       Run Gazebo Classic headless (gzserver only)
  --no-rviz      Do not launch RViz2
  --port N       Preferred starting localhost port (default: 8770)
  --domain N     ROS_DOMAIN_ID for ROS 2 nodes (default: current or 0)
  -h, --help     Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --demo) MODE="demo"; shift ;;
    --live) MODE="live"; shift ;;
    --standalone) USE_ROS="no"; shift ;;
    --ros) USE_ROS="yes"; shift ;;
    --no-gui) GUI="false"; shift ;;
    --no-rviz) RVIZ="false"; shift ;;
    --port) START_PORT="$2"; shift 2 ;;
    --domain) ROS_DOMAIN="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required but not found." >&2
  exit 1
fi

# Load the operator's ignored local credentials only for explicitly live mode.
if [[ "$MODE" == "live" && -z "${SARVAM_API_KEY:-}" && -f "$ROOT/.env" ]]; then
  set -a
  source "$ROOT/.env"
  set +a
fi
if [[ "$MODE" == "live" && -z "${SARVAM_API_KEY:-}" ]]; then
  echo "ERROR: run python3 tools/configure_sarvam.py or export SARVAM_API_KEY first." >&2
  exit 1
fi

# Detect available localhost port starting at START_PORT
PORT="$(python3 - "$START_PORT" <<'PY'
import socket, sys
start = int(sys.argv[1])
for p in range(start, start + 40):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", p))
            print(p)
            raise SystemExit(0)
        except OSError:
            pass
raise SystemExit(1)
PY
)" || { echo "ERROR: Could not find an available port near ${START_PORT}." >&2; exit 1; }

# Determine ROS 2 / Gazebo availability
ROS_READY="false"
if [[ "$USE_ROS" != "no" ]]; then
  if [[ -f /opt/ros/humble/setup.bash && -f "$ROOT/ros2_ws/install/setup.bash" ]]; then
    ROS_READY="true"
  elif [[ "$USE_ROS" == "yes" ]]; then
    echo "ERROR: ROS 2 Humble or built workspace ($ROOT/ros2_ws/install/setup.bash) not found." >&2
    echo "Build first: source /opt/ros/humble/setup.bash && cd $ROOT/ros2_ws && colcon build --symlink-install" >&2
    exit 1
  else
    echo "INFO: ROS 2 Humble or built workspace not found; falling back to standalone 2-D grid."
  fi
fi

# If no X11/Wayland display is available, automatically disable Gazebo GUI & RViz2.
if [[ "$ROS_READY" == "true" && -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
  if [[ "$GUI" == "true" || "$RVIZ" == "true" ]]; then
    echo "INFO: No display detected (DISPLAY/WAYLAND_DISPLAY unset); launching Gazebo headless without RViz2."
    GUI="false"
    RVIZ="false"
  fi
fi

DASH_PID=""
ROS_PGID=""
LOG_DIR="${TMPDIR:-/tmp}/astra_connect_${PORT}"
mkdir -p "$LOG_DIR"

cleanup() {
  local code=$?
  trap - EXIT INT TERM
  echo ""
  echo "Shutting down Astra Connect..."
  if [[ -n "$ROS_PGID" ]]; then
    kill -TERM -- "-$ROS_PGID" 2>/dev/null || true
    for _ in 1 2 3 4 5; do
      kill -0 -- "-$ROS_PGID" 2>/dev/null || break
      sleep 0.5
    done
    kill -KILL -- "-$ROS_PGID" 2>/dev/null || true
  fi
  if [[ -n "$DASH_PID" ]]; then
    kill -TERM "$DASH_PID" 2>/dev/null || true
    wait "$DASH_PID" 2>/dev/null || true
  fi
  echo "Shutdown complete."
  exit "$code"
}
trap cleanup EXIT INT TERM

DASH_ARGS=("$ROOT/connect.py" "--port" "$PORT")
if [[ "$MODE" == "demo" ]]; then
  DASH_ARGS+=("--demo")
fi

echo "Starting Astra Connect dashboard (${MODE}) on http://127.0.0.1:${PORT} ..."
python3 "${DASH_ARGS[@]}" >"$LOG_DIR/dashboard.log" 2>&1 &
DASH_PID=$!

# Readiness check for dashboard HTTP server
READY="false"
for _ in $(seq 1 40); do
  if ! kill -0 "$DASH_PID" 2>/dev/null; then
    echo "ERROR: Dashboard exited early. Log:" >&2
    cat "$LOG_DIR/dashboard.log" >&2
    exit 1
  fi
  if python3 - "$PORT" <<'PY' >/dev/null 2>&1
import sys, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/state", timeout=0.5) as r:
    raise SystemExit(0 if r.status == 200 else 1)
PY
  then
    READY="true"
    break
  fi
  sleep 0.2
done

if [[ "$READY" != "true" ]]; then
  echo "ERROR: Dashboard did not become ready on port ${PORT}." >&2
  cat "$LOG_DIR/dashboard.log" >&2
  exit 1
fi
echo "Dashboard ready: http://127.0.0.1:${PORT}"

if [[ "$ROS_READY" == "true" ]]; then
  echo "Starting ROS 2 Humble + Gazebo Classic 11 (gui=${GUI}, rviz=${RVIZ}, ROS_DOMAIN_ID=${ROS_DOMAIN}) ..."
  # Launch ROS 2 in its own session/process group so cleanup kills ONLY this stack.
  setsid bash -c "
    set -eo pipefail
    source /opt/ros/humble/setup.bash
    source '$ROOT/ros2_ws/install/setup.bash'
    export ROS_DOMAIN_ID='$ROS_DOMAIN'
    exec ros2 launch astra_connect_sim astra_gazebo.launch.py \
      gui:='$GUI' rviz:='$RVIZ' with_dashboard:=true dashboard_port:='$PORT'
  " >"$LOG_DIR/ros2.log" 2>&1 &
  ROS_PGID=$!

  # Wait briefly for Gazebo odometry heartbeat to appear on dashboard
  ROS_OK="false"
  for _ in $(seq 1 50); do
    if ! kill -0 -- "-$ROS_PGID" 2>/dev/null; then
      echo "WARNING: ROS 2 launch exited early. Check $LOG_DIR/ros2.log" >&2
      tail -n 20 "$LOG_DIR/ros2.log" >&2 || true
      ROS_PGID=""
      break
    fi
    if python3 - "$PORT" <<'PY' >/dev/null 2>&1
import json, sys, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/state", timeout=0.5) as r:
    st = json.load(r)
    ros = st.get("ros", {})
    ok = ros.get("connected") and all(ros.get("robots", {}).get(k, {}).get("odom_received") for k in ("R1", "R2"))
    raise SystemExit(0 if ok else 1)
PY
    then
      ROS_OK="true"
      break
    fi
    sleep 0.5
  done

  if [[ "$ROS_OK" == "true" ]]; then
    echo "ROS 2 + Gazebo ready: both robots reporting live /odom and /scan to dashboard!"
  else
    echo "INFO: ROS 2 stack is still starting or running headless; logs at $LOG_DIR/ros2.log"
  fi
fi

echo ""
echo "Astra Connect is running."
echo "  Dashboard: http://127.0.0.1:${PORT}"
echo "  Logs:      $LOG_DIR"
echo "  Press Ctrl+C to stop cleanly."
echo ""

wait "$DASH_PID"
