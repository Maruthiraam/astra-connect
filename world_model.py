"""Structured authoritative world model for ASTRA Connect.

Distinguishes measured, simulated, estimated, and unavailable telemetry across
both standalone 2-D grid mode and live ROS 2 / Gazebo Classic mode.
"""
import copy
import math
import threading
import time
from typing import Any, Dict, List, Optional

from mission import BASES, H, ROBOT_IDS, WALLS, W, ZONES

PROVENANCE_VALUES = ("measured", "simulated", "estimated", "unavailable")


def _tagged(value: Any, provenance: str) -> Dict[str, Any]:
    if provenance not in PROVENANCE_VALUES:
        raise ValueError(f"Invalid provenance: {provenance}")
    return {"value": value, "provenance": provenance}


def _coord_record(coord: Optional[Any], label: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if coord is None:
        return None
    if isinstance(coord, dict) and "x" in coord and "y" in coord:
        return {
            "x": round(float(coord["x"]), 3),
            "y": round(float(coord["y"]), 3),
            "label": coord.get("label", label),
        }
    if isinstance(coord, (list, tuple)) and len(coord) >= 2:
        x, y = float(coord[0]), float(coord[1])
        resolved_label = label or _infer_zone_label(x, y)
        return {"x": round(x, 3), "y": round(y, 3), "label": resolved_label}
    return None


def _infer_zone_label(x: float, y: float) -> Optional[str]:
    for name, (zx, zy) in ZONES.items():
        if math.hypot(x - zx, y - zy) <= 0.35:
            return name
    for idx, (bx, by) in enumerate(BASES):
        if math.hypot(x - bx, y - by) <= 0.35:
            return f"R{idx + 1}_base"
    return None


class WorldModel:
    """Thread-safe, continuously updated fleet and environment world model."""

    def __init__(self):
        self._lock = threading.RLock()
        self._robots: Dict[str, Dict[str, Any]] = {}
        self._environment: Dict[str, Any] = {
            "width": W,
            "height": H,
            "static_walls": sorted(WALLS),
            "dynamic_obstacles": [],
            "zones": {k: list(v) for k, v in ZONES.items()},
            "bases": {"R1": list(BASES[0]), "R2": list(BASES[1])},
        }
        self._authoritative_source = "standalone"
        self._fleet_status = "Ready"
        self._safety_latched = False
        self._updated_at = time.time()
        self._init_defaults()

    def _init_defaults(self):
        roles = {"R1": "Scout", "R2": "Support"}
        for idx, rid in enumerate(ROBOT_IDS):
            bx, by = BASES[idx]
            self._robots[rid] = {
                "id": rid,
                "role": roles[rid],
                "capabilities": ["navigation", "lidar_2d", "survey", "assist", "exploration"],
                "position": {"x": float(bx), "y": float(by), "provenance": "simulated"},
                "orientation_yaw": _tagged(0.0, "simulated"),
                "original_position": {"x": float(bx), "y": float(by), "provenance": "simulated"},
                "current_destination": None,
                "previous_destination": None,
                "active_mission_id": None,
                "completed_missions": [],
                "planned_trajectory": [],
                "velocity": {"linear": 0.0, "angular": 0.0, "provenance": "simulated"},
                "battery_level": _tagged(None, "unavailable"),
                "connection_status": "simulated",
                "sensor_availability": {"odom": "simulated", "lidar": "unavailable"},
                "obstacle_info": {"front_blocked": False, "lidar_min_m": None, "nearby_obstacles": []},
                "mission_progress": {"fraction": 0.0, "phase": "idle", "distance_m": 0.0},
                "states": {
                    "paused": False,
                    "stopped": True,
                    "blocked": False,
                    "emergency_stop": False,
                    "stalled": False,
                },
            }

    def update_from_state(
        self,
        fleet_snapshot: Dict[str, Any],
        ros_status: Optional[Dict[str, Any]] = None,
        memory_snapshot: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Synchronize world model from authoritative telemetry + memory."""
        with self._lock:
            now = time.time()
            self._updated_at = now
            ros_connected = bool(ros_status and ros_status.get("connected"))
            ever_connected = bool(ros_status and ros_status.get("ever_connected"))
            safety_latched = bool(ros_status and ros_status.get("safety_latched"))
            self._safety_latched = safety_latched

            if ros_connected:
                self._authoritative_source = "ros2_gazebo"
                self._fleet_status = ros_status.get("status") or fleet_snapshot.get("status", "Ready")
                dyn_obs = list(ros_status.get("obstacles", []))
            elif ever_connected:
                self._authoritative_source = "ros2_disconnected"
                self._fleet_status = "Blocked"
                dyn_obs = list(ros_status.get("obstacles", []))
            else:
                self._authoritative_source = "standalone"
                self._fleet_status = fleet_snapshot.get("status", "Ready")
                dyn_obs = list(fleet_snapshot.get("dynamic_obstacles", []))

            if safety_latched:
                self._fleet_status = "Blocked"

            self._environment["dynamic_obstacles"] = dyn_obs
            mem_robots = (memory_snapshot or {}).get("robots", {})
            active_mission_id = (memory_snapshot or {}).get("active_mission_id")
            fleet_robots = {r["id"]: r for r in fleet_snapshot.get("robots", []) if "id" in r}
            ros_robots = (ros_status or {}).get("robots", {})

            for idx, rid in enumerate(ROBOT_IDS):
                cur = self._robots[rid]
                mem_r = mem_robots.get(rid, {})
                prev_dest = _coord_record(mem_r.get("previous_destination")) or cur["previous_destination"]
                completed = list(mem_r.get("completed_missions", cur["completed_missions"]))

                if ros_connected and rid in ros_robots:
                    rr = ros_robots[rid]
                    odom_ok = bool(rr.get("odom_received", True))
                    pos_prov = "measured" if odom_ok else "unavailable"
                    rx = float(rr.get("x", cur["position"]["x"]))
                    ry = float(rr.get("y", cur["position"]["y"]))
                    yaw = float(rr.get("yaw", 0.0))
                    vel_lin = rr.get("linear_vel")
                    vel_ang = rr.get("angular_vel")
                    vel_prov = "measured" if vel_lin is not None else "estimated"
                    if vel_lin is None:
                        vel_lin = 0.25 if rr.get("phase") not in (None, "idle", "done") and self._fleet_status == "Running" else 0.0
                        vel_ang = 0.0

                    bat_val = rr.get("battery_level")
                    bat_prov = rr.get("battery_provenance", "measured" if bat_val is not None else "unavailable")
                    if bat_val is None:
                        bat_prov = "unavailable"

                    lidar_min = rr.get("lidar_min")
                    lidar_prov = "measured" if lidar_min is not None else "unavailable"
                    goal_rec = _coord_record(rr.get("goal"))
                    orig_rec = _coord_record(rr.get("origin"))
                    phase = str(rr.get("phase", "idle"))
                    front_blocked = bool(rr.get("front_blocked", False))
                    stalled = bool(rr.get("stalled", False))
                    paused = self._fleet_status == "Paused"
                    estop = safety_latched or str(rr.get("status", "")).lower().startswith("emergency")
                    stopped = estop or paused or phase in ("idle", "done")

                    # Track destination transitions cleanly
                    if cur["current_destination"] and goal_rec and (
                        abs(cur["current_destination"]["x"] - goal_rec["x"]) > 0.05
                        or abs(cur["current_destination"]["y"] - goal_rec["y"]) > 0.05
                    ):
                        prev_dest = cur["current_destination"]

                    progress = _compute_progress(
                        (rx, ry),
                        (orig_rec["x"], orig_rec["y"]) if orig_rec else None,
                        (goal_rec["x"], goal_rec["y"]) if goal_rec else None,
                        phase,
                    )
                    cur.update({
                        "position": {"x": round(rx, 3), "y": round(ry, 3), "provenance": pos_prov},
                        "orientation_yaw": _tagged(round(yaw, 4), pos_prov),
                        "original_position": (
                            {"x": orig_rec["x"], "y": orig_rec["y"], "provenance": pos_prov}
                            if orig_rec
                            else cur["original_position"]
                        ),
                        "current_destination": goal_rec or _coord_record(mem_r.get("current_destination")),
                        "previous_destination": prev_dest,
                        "active_mission_id": active_mission_id if goal_rec else None,
                        "completed_missions": completed,
                        "planned_trajectory": [list(p) for p in rr.get("path", [])],
                        "velocity": {"linear": round(float(vel_lin), 3), "angular": round(float(vel_ang or 0.0), 3), "provenance": vel_prov},
                        "battery_level": _tagged(bat_val, bat_prov),
                        "connection_status": "connected" if odom_ok else "stale",
                        "sensor_availability": {"odom": pos_prov, "lidar": lidar_prov},
                        "obstacle_info": {
                            "front_blocked": front_blocked,
                            "lidar_min_m": round(float(lidar_min), 3) if lidar_min is not None else None,
                            "nearby_obstacles": dyn_obs,
                        },
                        "mission_progress": {
                            "fraction": progress,
                            "phase": phase,
                            "distance_m": round(float(rr.get("distance_m", 0.0)), 3),
                        },
                        "states": {
                            "paused": paused,
                            "stopped": stopped,
                            "blocked": front_blocked or rr.get("status") == "Waiting: blocked",
                            "emergency_stop": estop,
                            "stalled": stalled,
                        },
                    })
                elif ever_connected and not ros_connected:
                    cur.update({
                        "connection_status": "disconnected",
                        "sensor_availability": {"odom": "unavailable", "lidar": "unavailable"},
                        "velocity": {"linear": None, "angular": None, "provenance": "unavailable"},
                        "battery_level": _tagged(None, "unavailable"),
                        "states": {
                            "paused": False,
                            "stopped": True,
                            "blocked": True,
                            "emergency_stop": safety_latched,
                            "stalled": False,
                        },
                    })
                elif rid in fleet_robots:
                    fr = fleet_robots[rid]
                    px, py = float(fr["pos"][0]), float(fr["pos"][1])
                    goal_rec = _coord_record(fr.get("goal"))
                    orig_rec = _coord_record(fr.get("origin"))
                    phase = str(fr.get("phase", "idle"))
                    paused = self._fleet_status == "Paused"
                    estop = str(fr.get("status", "")) == "Emergency stop"
                    blocked = str(fr.get("status", "")) == "Waiting: blocked" or (self._fleet_status == "Blocked" and goal_rec is not None)
                    stopped = estop or paused or phase in ("idle", "done")
                    path = fr.get("path", [])
                    yaw = 0.0
                    if len(path) >= 2:
                        yaw = math.atan2(path[1][1] - path[0][1], path[1][0] - path[0][0])

                    if cur["current_destination"] and goal_rec and (
                        abs(cur["current_destination"]["x"] - goal_rec["x"]) > 0.05
                        or abs(cur["current_destination"]["y"] - goal_rec["y"]) > 0.05
                    ):
                        prev_dest = cur["current_destination"]

                    progress = _compute_progress(
                        (px, py),
                        (orig_rec["x"], orig_rec["y"]) if orig_rec else None,
                        (goal_rec["x"], goal_rec["y"]) if goal_rec else None,
                        phase,
                    )
                    bat_val = fr.get("battery_level")
                    bat_prov = "simulated" if bat_val is not None else "unavailable"
                    cur.update({
                        "position": {"x": round(px, 3), "y": round(py, 3), "provenance": "simulated"},
                        "orientation_yaw": _tagged(round(yaw, 4), "estimated" if len(path) >= 2 else "simulated"),
                        "original_position": (
                            {"x": orig_rec["x"], "y": orig_rec["y"], "provenance": "simulated"}
                            if orig_rec
                            else cur["original_position"]
                        ),
                        "current_destination": goal_rec or _coord_record(mem_r.get("current_destination")),
                        "previous_destination": prev_dest,
                        "active_mission_id": active_mission_id if goal_rec else None,
                        "completed_missions": completed,
                        "planned_trajectory": [list(p) for p in path],
                        "velocity": {
                            "linear": 1.0 if (not stopped and not blocked and len(path) >= 2) else 0.0,
                            "angular": 0.0,
                            "provenance": "simulated",
                        },
                        "battery_level": _tagged(bat_val, bat_prov),
                        "connection_status": "simulated",
                        "sensor_availability": {"odom": "simulated", "lidar": "unavailable"},
                        "obstacle_info": {
                            "front_blocked": blocked,
                            "lidar_min_m": None,
                            "nearby_obstacles": dyn_obs,
                        },
                        "mission_progress": {
                            "fraction": progress,
                            "phase": phase,
                            "distance_m": float(fr.get("steps", 0)),
                        },
                        "states": {
                            "paused": paused,
                            "stopped": stopped,
                            "blocked": blocked,
                            "emergency_stop": estop,
                            "stalled": False,
                        },
                    })

    def get_robot(self, robot_id: str) -> Dict[str, Any]:
        rid = robot_id.upper()
        with self._lock:
            if rid not in self._robots:
                raise ValueError(f"Unknown robot: {robot_id}")
            return copy.deepcopy(self._robots[rid])

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy({
                "authoritative_source": self._authoritative_source,
                "fleet_status": self._fleet_status,
                "safety_latched": self._safety_latched,
                "updated_at": self._updated_at,
                "environment": self._environment,
                "robots": self._robots,
            })

    def summary_for_llm(self) -> Dict[str, Any]:
        """Return a compact, accurate world-state snapshot for bounded LLM reasoning."""
        with self._lock:
            robots_out = {}
            for rid, r in self._robots.items():
                robots_out[rid] = {
                    "id": rid,
                    "role": r["role"],
                    "capabilities": r["capabilities"],
                    "position": [r["position"]["x"], r["position"]["y"]],
                    "position_provenance": r["position"]["provenance"],
                    "original_position": (
                        [r["original_position"]["x"], r["original_position"]["y"]]
                        if r["original_position"]
                        else None
                    ),
                    "current_destination": r["current_destination"],
                    "previous_destination": r["previous_destination"],
                    "battery_percent": r["battery_level"]["value"],
                    "battery_provenance": r["battery_level"]["provenance"],
                    "connection_status": r["connection_status"],
                    "states": r["states"],
                    "phase": r["mission_progress"]["phase"],
                    "progress": r["mission_progress"]["fraction"],
                }
            return {
                "authoritative_source": self._authoritative_source,
                "fleet_status": self._fleet_status,
                "safety_latched": self._safety_latched,
                "zones": self._environment["zones"],
                "bases": self._environment["bases"],
                "dynamic_obstacles": self._environment["dynamic_obstacles"],
                "robots": robots_out,
            }


def _compute_progress(
    pos: tuple,
    origin: Optional[tuple],
    goal: Optional[tuple],
    phase: str,
) -> float:
    if phase == "done":
        return 1.0
    if goal is None:
        return 0.0
    dist_rem = math.hypot(pos[0] - goal[0], pos[1] - goal[1])
    if dist_rem <= 0.25:
        return 1.0
    if origin is None:
        return 0.0
    total = math.hypot(origin[0] - goal[0], origin[1] - goal[1])
    if total < 1e-3:
        return 1.0
    return round(max(0.0, min(0.99, 1.0 - dist_rem / total)), 2)
