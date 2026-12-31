"""ROS 2 Humble multi-robot mission navigator for Gazebo Classic 11."""
import heapq
import json
import math
import time

import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, Twist
from nav_msgs.msg import Odometry, Path
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, Empty, String
from visualization_msgs.msg import Marker, MarkerArray
from gazebo_msgs.srv import DeleteEntity, SpawnEntity

W, H = 12, 8
WALLS = frozenset({(4, 0), (4, 1), (4, 2), (4, 4), (4, 5), (4, 6), (7, 1), (7, 2), (7, 3), (7, 5), (7, 6)})
BASES = {"r1": (1, 1), "r2": (1, 6)}
ZONES = {"north": (10, 1), "south": (10, 6), "center": (6, 4)}
KINDS = {"survey", "round_trip", "return", "return_origin", "pause", "hold", "resume", "replan"}
ZONE_ALL_ONLY = {"return", "return_origin", "pause", "hold", "resume", "replan"}
ARRIVAL_TOLERANCE_M = 0.22
MAX_TRAIL = 260


def astar(start, goal, blocks):
    blocked = set(blocks) - {start}
    if goal in blocked:
        return []
    q = [(0, 0, start)]
    cost = {start: 0}
    parent = {}
    while q:
        _, g, p = heapq.heappop(q)
        if g != cost[p]:
            continue
        if p == goal:
            path = [p]
            while p in parent:
                p = parent[p]
                path.append(p)
            return list(reversed(path))
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            n = (p[0] + dx, p[1] + dy)
            if not (0 <= n[0] < W and 0 <= n[1] < H) or n in blocked:
                continue
            if g + 1 < cost.get(n, 10**9):
                cost[n] = g + 1
                parent[n] = p
                heapq.heappush(q, (g + 1 + abs(goal[0] - n[0]) + abs(goal[1] - n[1]), g + 1, n))
    return []


def yaw_from_quat(q):
    siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
    cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    return math.atan2(siny_cosp, cosy_cosp)


def normalize_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def obstacle_box_sdf(name):
    return f"""<?xml version='1.0'?>
<sdf version='1.6'>
  <model name='{name}'>
    <static>true</static>
    <link name='link'>
      <collision name='c'><geometry><box><size>0.60 0.60 0.72</size></box></geometry></collision>
      <visual name='v'>
        <geometry><box><size>0.60 0.60 0.72</size></box></geometry>
        <material><ambient>0.95 0.44 0.14 1</ambient><diffuse>1.0 0.48 0.16 1</diffuse></material>
      </visual>
    </link>
  </model>
</sdf>"""


class AstraMissionNavigator(Node):
    def __init__(self):
        super().__init__("astra_mission_navigator")
        self.declare_parameter("require_dashboard_heartbeat", True)
        self.require_dashboard_heartbeat = bool(self.get_parameter("require_dashboard_heartbeat").value)
        self.dashboard_timeout_s = 3.0
        self.last_dashboard_heartbeat = None
        self.dashboard_fault_latched = False
        self.robots = {}
        for ns in ("r1", "r2"):
            bx, by = float(BASES[ns][0]), float(BASES[ns][1])
            self.robots[ns] = {
                "id": ns.upper(),
                "ns": ns,
                "odom_received": False,
                "x": bx,
                "y": by,
                "yaw": 0.0,
                "last_x": bx,
                "last_y": by,
                "distance_m": 0.0,
                "lidar_min": None,
                "front_min": None,
                "front_blocked": False,
                "blocked_since": None,
                "goal": None,
                "origin": None,
                "path": [],
                "trail": [[round(bx, 3), round(by, 3)]],
                "phase": "idle",
                "status": "Waiting for Gazebo odom",
                "linear_vel": 0.0,
                "angular_vel": 0.0,
                "paused": False,
                "active_task_id": None,
                "return_after": False,
                "replan_attempts": 0,
                "stalled": False,
            }
        self.pending_tasks = []
        self.conditional_tasks = []
        self.completed_task_ids = set()
        self.conditional_recovery_used = False
        self.dynamic_obstacles = set()
        self.spawned_names = []
        self.status = "Ready"
        self.estop_latched = False
        self.has_origin = False
        self.active_robots = set()
        self.origin_robots = set()
        self.mission = None
        self.replans = 0
        self.last_event = "Navigator initialized; waiting for /r1/odom and /r2/odom."

        self.cmd_pubs = {ns: self.create_publisher(Twist, f"/{ns}/cmd_vel", 10) for ns in ("r1", "r2")}
        self.path_pubs = {ns: self.create_publisher(Path, f"/{ns}/planned_path", 10) for ns in ("r1", "r2")}
        self.status_pub = self.create_publisher(String, "/astra_connect/fleet_status", 10)
        self.marker_pub = self.create_publisher(MarkerArray, "/astra_connect/zones", 10)

        for ns in ("r1", "r2"):
            self.create_subscription(Odometry, f"/{ns}/odom", lambda msg, n=ns: self.on_odom(n, msg), 10)
            self.create_subscription(LaserScan, f"/{ns}/scan", lambda msg, n=ns: self.on_scan(n, msg), 10)

        self.create_subscription(String, "/astra_connect/mission_cmd", self.on_mission_cmd, 10)
        self.create_subscription(Bool, "/astra_connect/estop", self.on_estop, 10)
        self.create_subscription(Bool, "/astra_connect/pause", self.on_pause, 10)
        self.create_subscription(String, "/astra_connect/obstacle_cmd", self.on_obstacle_cmd, 10)
        self.create_subscription(Empty, "/astra_connect/reset_cmd", self.on_reset_cmd, 10)
        self.create_subscription(Empty, "/astra_connect/dashboard_heartbeat", self.on_dashboard_heartbeat, 1)

        self.spawn_cli = self.create_client(SpawnEntity, "/spawn_entity")
        self.delete_cli = self.create_client(DeleteEntity, "/delete_entity")

        # The watchdog must still run when Gazebo's /clock is paused or lost.
        self.watchdog_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.create_timer(0.1, self.check_dashboard_watchdog, clock=self.watchdog_clock)
        self.create_timer(0.1, self.control_loop)
        self.create_timer(0.2, self.publish_status)
        self.create_timer(1.0, self.publish_markers)
        self.get_logger().info("Astra Connect ROS 2 mission navigator ready.")

    def _dashboard_connected(self):
        if not getattr(self, "require_dashboard_heartbeat", False):
            return True
        return (self.last_dashboard_heartbeat is not None
                and time.monotonic() - self.last_dashboard_heartbeat < self.dashboard_timeout_s)

    def on_dashboard_heartbeat(self, _msg):
        # A late heartbeat must not erase a missed lease before the timer notices.
        self.check_dashboard_watchdog()
        self.last_dashboard_heartbeat = time.monotonic()

    def check_dashboard_watchdog(self):
        if self._dashboard_connected():
            return True
        self._stop_all()
        pending = any(r["goal"] is not None and r["phase"] != "done" for r in self.robots.values())
        if pending or self.status == "Running":
            self.dashboard_fault_latched = True
            self.active_robots.clear()
            for ns, r in self.robots.items():
                r["goal"] = None
                r["path"] = []
                r["phase"] = "idle"
                r["blocked_since"] = None
                r["status"] = "Dashboard connection lost"
                self._publish_path(ns, [])
            self.status = "Held"
            self._log("Dashboard heartbeat lost: robots stopped and goals cleared. Reconnect and approve a new mission or reset.")
        return False

    def _blocks(self):
        return set(WALLS) | self.dynamic_obstacles

    def _cell(self, r):
        return (clamp(int(round(r["x"])), 0, W - 1), clamp(int(round(r["y"])), 0, H - 1))

    def _stop_robot(self, ns):
        self.cmd_pubs[ns].publish(Twist())

    def _stop_all(self):
        for ns in ("r1", "r2"):
            self._stop_robot(ns)

    def _log(self, msg):
        self.last_event = msg
        self.get_logger().info(msg)

    def on_odom(self, ns, msg):
        r = self.robots[ns]
        nx = float(msg.pose.pose.position.x)
        ny = float(msg.pose.pose.position.y)
        if r["odom_received"]:
            step = math.hypot(nx - r["last_x"], ny - r["last_y"])
            if step >= 0.02 and step < 2.0:
                r["distance_m"] += step
                r["last_x"], r["last_y"] = nx, ny
            if not r["trail"] or math.hypot(nx - r["trail"][-1][0], ny - r["trail"][-1][1]) >= 0.14:
                r["trail"].append([round(nx, 3), round(ny, 3)])
                if len(r["trail"]) > MAX_TRAIL:
                    del r["trail"][:-MAX_TRAIL]
        else:
            r["odom_received"] = True
            r["last_x"], r["last_y"] = nx, ny
            r["trail"] = [[round(nx, 3), round(ny, 3)]]
            if r["status"] == "Waiting for Gazebo odom":
                r["status"] = "Standby"
        r["x"] = nx
        r["y"] = ny
        r["yaw"] = yaw_from_quat(msg.pose.pose.orientation)
        r["linear_vel"] = round(float(msg.twist.twist.linear.x), 3)
        r["angular_vel"] = round(float(msg.twist.twist.angular.z), 3)

    def on_scan(self, ns, msg):
        r = self.robots[ns]
        valid = [d for d in msg.ranges if math.isfinite(d) and msg.range_min <= d <= msg.range_max]
        r["lidar_min"] = round(min(valid), 3) if valid else None
        front = []
        angle = msg.angle_min
        for d in msg.ranges:
            if abs(angle) <= math.radians(18) and math.isfinite(d) and msg.range_min <= d <= msg.range_max:
                front.append(d)
            angle += msg.angle_increment
        r["front_min"] = round(min(front), 3) if front else None
        r["front_blocked"] = bool(front and min(front) < 0.28)

    def _choose_closest(self, goal_cell):
        blocks = self._blocks()
        best_ns = None
        best_len = 10**9
        for ns in ("r1", "r2"):
            path = astar(self._cell(self.robots[ns]), goal_cell, blocks)
            if path and len(path) < best_len:
                best_len = len(path)
                best_ns = ns
        if best_ns is not None:
            return best_ns
        return min(
            ("r1", "r2"),
            key=lambda n: abs(self.robots[n]["x"] - goal_cell[0]) + abs(self.robots[n]["y"] - goal_cell[1]),
        )

    def _plan_robot(self, ns, goal_xy, extra_blocks=None):
        r = self.robots[ns]
        start_cell = self._cell(r)
        goal_cell = (clamp(int(round(goal_xy[0])), 0, W - 1), clamp(int(round(goal_xy[1])), 0, H - 1))
        other_ns = "r2" if ns == "r1" else "r1"
        other_cell = self._cell(self.robots[other_ns])
        blocks = self._blocks() | set(extra_blocks or ())
        path = astar(start_cell, goal_cell, blocks | {other_cell})
        if not path:
            path = astar(start_cell, goal_cell, blocks)
        if path:
            # A* uses cells, but round trips must finish at the captured continuous
            # pose. A rounded endpoint can lie outside the arrival tolerance.
            path[-1] = tuple(goal_xy)
            # Never steer backward to the rounded start cell after a mid-cell replan.
            if len(path) > 1 and path[0] == start_cell:
                path = path[1:]
        r["path"] = path
        self._publish_path(ns, path)
        return path

    def _peer_detour(self, ns, goal_xy, peer_cell):
        """Replan around a peer cell without dropping the destination."""
        path = self._plan_robot(ns, goal_xy, extra_blocks={peer_cell})
        cells = {(clamp(int(round(float(px))), 0, W - 1), clamp(int(round(float(py))), 0, H - 1))
                 for px, py in path}
        return path if path and peer_cell not in cells else []

    def _yield_idle_peer(self, incoming_ns, incoming_goal, incoming_path):
        """Move an idle peer off an occupied destination so a sequential task can finish."""
        peer_ns = "r2" if incoming_ns == "r1" else "r1"
        peer = self.robots[peer_ns]
        incoming = self.robots[incoming_ns]
        # Yielding is motion too: never move a robot excluded by approval.
        if peer_ns not in self.active_robots:
            return None
        if peer["goal"] is not None or peer.get("paused") or peer["phase"] in ("failed", "done"):
            return None
        if math.hypot(peer["x"] - incoming_goal[0], peer["y"] - incoming_goal[1]) >= 0.85:
            return None
        start = self._cell(peer)
        goal_cell = self._cell({"x": incoming_goal[0], "y": incoming_goal[1]})
        incoming_cells = {(clamp(int(round(float(px))), 0, W - 1), clamp(int(round(float(py))), 0, H - 1))
                          for px, py in incoming_path}
        candidates = []
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c = (start[0] + dx, start[1] + dy)
            if not (0 <= c[0] < W and 0 <= c[1] < H):
                continue
            if c in self._blocks() or c in (start, goal_cell, self._cell(incoming)):
                continue
            candidates.append((c in incoming_cells, c))
        candidates.sort(key=lambda item: (item[0], item[1]))
        for _, cell in candidates:
            target = (float(cell[0]), float(cell[1]))
            path = self._plan_robot(peer_ns, target)
            if not path:
                continue
            peer.update(goal=target, phase="outbound", status="Yielding destination",
                        active_task_id=None, return_after=False, blocked_since=None,
                        replan_attempts=0, stalled=False)
            self.active_robots.add(peer_ns)
            self._log(f"{peer['id']} yielding occupied destination to {incoming['id']} by moving to {target}.")
            return target
        return None

    def _resolve_targets(self, kind, zone, robot_count, robot_selection, selected_robots):
        if selected_robots is not None:
            if not isinstance(selected_robots, list) or len(selected_robots) != len(set(selected_robots)) or not all(x in {"R1", "R2"} for x in selected_robots):
                raise ValueError("Invalid selected_robots list.")
            if robot_selection == "r1" and selected_robots != ["R1"]:
                raise ValueError("selected_robots must be ['R1'] for robot_selection=r1.")
            if robot_selection == "r2" and selected_robots != ["R2"]:
                raise ValueError("selected_robots must be ['R2'] for robot_selection=r2.")
            if robot_selection == "both" and set(selected_robots) != {"R1", "R2"}:
                raise ValueError("selected_robots must be ['R1', 'R2'] for robot_selection=both.")
            if robot_selection == "nearest" and len(selected_robots) != 1:
                raise ValueError("selected_robots must contain exactly 1 robot for robot_selection=nearest.")
            return [x.lower() for x in selected_robots]
        if robot_selection == "r1":
            return ["r1"]
        if robot_selection == "r2":
            return ["r2"]
        if robot_selection == "both":
            return ["r1", "r2"]
        if robot_selection == "active":
            pool = self.origin_robots if kind == "return_origin" else self.active_robots
            return sorted(pool)
        if robot_selection == "nearest":
            return [self._choose_closest(ZONES[zone])]
        raise ValueError("Unsupported robot_selection.")

    def on_mission_cmd(self, msg):
        try:
            data = json.loads(msg.data)
            kind = data.get("mission")
            zone = data.get("zone", "all")
            if kind not in KINDS or zone not in {"all", *ZONES}:
                raise ValueError("Invalid mission/zone.")
            if kind in ZONE_ALL_ONLY and zone != "all":
                raise ValueError("Mission requires zone=all.")
            if "robot_count" in data:
                robot_count = data["robot_count"]
                if isinstance(robot_count, bool) or not isinstance(robot_count, int) or robot_count not in {0, 1, 2}:
                    raise ValueError("Invalid robot_count.")
            else:
                robot_count = 0 if kind in {"pause", "resume", "replan", "return_origin"} else (2 if kind in {"return", "hold"} or zone == "all" else 1)
            if "robot_selection" in data:
                robot_selection = data["robot_selection"]
                if robot_selection not in {"nearest", "r1", "r2", "both", "active"}:
                    raise ValueError("Invalid robot_selection.")
            else:
                robot_selection = "active" if kind in {"pause", "resume", "replan", "return_origin"} else ("both" if robot_count == 2 else "nearest")
            if robot_selection in {"r1", "r2", "nearest"} and robot_count != 1:
                raise ValueError("Single-robot selection requires robot_count=1.")
            if robot_selection == "both" and robot_count != 2:
                raise ValueError("Both-robot selection requires robot_count=2.")
            if kind in {"survey", "round_trip"}:
                if robot_count == 1 and zone == "all":
                    raise ValueError("Single-robot mission requires a single destination zone (never expanded to both).")
                if robot_count == 2 and zone != "all":
                    raise ValueError("Both robots cannot share one single-cell zone.")
            selected_robots = data.get("selected_robots")
            if "return_to_origin" in data:
                rto = data["return_to_origin"]
                if not isinstance(rto, bool):
                    raise ValueError("Invalid return_to_origin flag.")
                if (kind in {"round_trip", "return_origin"}) != rto:
                    raise ValueError("return_to_origin flag contradicts mission type.")
        except Exception as exc:
            self._log(f"Rejected mission_cmd: {exc}")
            return

        if kind not in {"pause", "hold"} and not self.check_dashboard_watchdog():
            self._log("Mission rejected: dashboard heartbeat is missing or stale; nothing moved.")
            return
        if kind in {"resume", "replan"} and getattr(self, "dashboard_fault_latched", False):
            self._stop_all()
            self._log("Cannot resume after dashboard connection loss; approve a new mission or reset.")
            return
        if kind == "pause":
            pause_target = (data.get("resolved_references") or {}).get("pause_target")
            if pause_target in {"R1", "R2"}:
                ns = pause_target.lower()
                self._stop_robot(ns)
                self.robots[ns]["paused"] = True
                self.robots[ns]["status"] = "Paused"
                self._log(f"{pause_target} paused while other robot continues.")
                return
            self.on_pause(Bool(data=True))
            return
        if kind == "return_origin" and not self.has_origin:
            self._log("Cannot return: no captured mission origin; start a destination mission first.")
            return
        if kind == "hold":
            if robot_selection in {"r1", "r2"}:
                ns = robot_selection
                self._stop_robot(ns)
                r = self.robots[ns]
                r["goal"] = None
                r["path"] = []
                r["phase"] = "idle"
                r["blocked_since"] = None
                r["status"] = "Standby"
                self._publish_path(ns, [])
                self.active_robots.discard(ns)
                if not any(x["goal"] is not None and x["phase"] != "done" for x in self.robots.values()):
                    self.status = "Held"
                self._log(f"{r['id']} holding position.")
                return
            self.on_estop(Bool(data=True))
            return
        if kind == "resume":
            if self.estop_latched:
                self._log("Cannot resume after EMERGENCY STOP; approve a new mission or reset.")
                return
            if (self.status in {"Paused", "Blocked"} or any(r.get("paused") for r in self.robots.values())) and any(r["goal"] is not None and r["phase"] != "done" for r in self.robots.values()):
                for r in self.robots.values():
                    r["paused"] = False
                self.status = "Running"
                self._log("Resumed paused Gazebo mission.")
            return
        if kind == "replan":
            if self.estop_latched:
                self._log("Replan ignored: EMERGENCY STOP is active.")
                return
            self._replan_all()
            return

        try:
            targets = self._resolve_targets(kind, zone, robot_count, robot_selection, selected_robots)
        except Exception as exc:
            self._log(f"Rejected mission_cmd: {exc}")
            return
        if kind == "return_origin" and not targets:
            self._log("Cannot return: no active robot origin available; start a destination mission first.")
            return

        # Only a fresh explicit mission can clear a safety latch and create goals.
        self.estop_latched = False
        self.dashboard_fault_latched = False
        self.mission = {
            "mission": kind,
            "zone": zone,
            "robot_count": robot_count,
            "robot_selection": robot_selection,
            "selected_robots": [t.upper() for t in targets],
            "return_to_origin": kind in {"round_trip", "return_origin"},
            "summary": str(data.get("summary", ""))[:200],
        }
        for ns in ("r1", "r2"):
            r = self.robots[ns]
            if kind != "return_origin":
                r["origin"] = (r["x"], r["y"])
            r["goal"] = None
            r["path"] = []
            r["phase"] = "idle"
            r["blocked_since"] = None
            r["distance_m"] = 0.0
            r["last_x"], r["last_y"] = r["x"], r["y"]
            r["trail"] = [[round(r["x"], 3), round(r["y"], 3)]]
            r["status"] = "Standby"
            r["paused"] = False
            r["active_task_id"] = None
            r["return_after"] = False
            r["replan_attempts"] = 0
            r["stalled"] = False
            self._stop_robot(ns)

        self.has_origin = True
        self.active_robots = set(targets)
        if kind != "return_origin":
            self.origin_robots = set(targets)
        self.pending_tasks = []
        self.conditional_tasks = []
        self.completed_task_ids = set()
        self.conditional_recovery_used = False
        raw_tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
        if raw_tasks:
            for t in raw_tasks:
                if isinstance(t, dict):
                    if t.get("condition"):
                        self.conditional_tasks.append(dict(t))
                    else:
                        self.pending_tasks.append(dict(t))
            self._dispatch_ready_tasks()
            self.status = "Running"
            self._log(f"Started Gazebo agentic mission for {', '.join(t.upper() for t in targets)}.")
            return

        goals = {"r1": None, "r2": None}
        if kind == "return_origin":
            for ns in targets:
                goals[ns] = self.robots[ns]["origin"]
        elif kind == "return":
            for ns in targets:
                goals[ns] = tuple(map(float, BASES[ns]))
        elif zone == "all":
            goals = {"r1": tuple(map(float, ZONES["north"])), "r2": tuple(map(float, ZONES["south"]))}
        else:
            goals[targets[0]] = tuple(map(float, ZONES[zone]))

        for ns, g in goals.items():
            if g is not None:
                r = self.robots[ns]
                r["goal"] = g
                r["phase"] = "returning" if kind in {"return", "return_origin"} else "outbound"
                r["status"] = "Assigned"
                self._plan_robot(ns, g)
        self.status = "Running"
        self._log(f"Started Gazebo mission: {kind} ({zone}) for {', '.join(t.upper() for t in targets)}.")

    def _dispatch_ready_tasks(self):
        remaining = []
        for t in self.pending_tasks:
            deps = set(t.get("depends_on") or [])
            if not deps.issubset(self.completed_task_ids):
                remaining.append(t)
                continue
            rid = str(t.get("robot_id", "")).upper()
            ns = rid.lower()
            if t.get("action") == "hold":
                if t.get("task_id"):
                    self.completed_task_ids.add(t["task_id"])
                if ns in self.robots:
                    self._stop_robot(ns)
                    self.robots[ns]["goal"] = None
                    self.robots[ns]["path"] = []
                    self.robots[ns]["phase"] = "idle"
                    self.robots[ns]["status"] = "Standby"
                    self.active_robots.discard(ns)
                continue
            if ns in self.robots and self.robots[ns]["goal"] is None and t.get("target") is not None:
                tgt = (float(t["target"][0]), float(t["target"][1]))
                r = self.robots[ns]
                r["goal"] = tgt
                r["phase"] = "outbound"
                r["status"] = "Assigned"
                r["active_task_id"] = t.get("task_id")
                r["return_after"] = bool(t.get("return_after", False))
                r["replan_attempts"] = 0
                self.active_robots.add(ns)
                self._plan_robot(ns, tgt)
                self._log(f"{rid} assigned task {t.get('task_id')} -> {tgt}.")
            else:
                remaining.append(t)
        self.pending_tasks = remaining

    def on_estop(self, msg):
        if not msg.data:
            return
        self.estop_latched = True
        self.active_robots.clear()
        self.pending_tasks = []
        self.conditional_tasks = []
        self.completed_task_ids = set()
        self.conditional_recovery_used = False
        self._stop_all()
        for r in self.robots.values():
            r["goal"] = None
            r["path"] = []
            r["phase"] = "idle"
            r["paused"] = False
            r["active_task_id"] = None
            r["return_after"] = False
            r["replan_attempts"] = 0
            r["stalled"] = False
            r["blocked_since"] = None
            r["status"] = "Emergency stop"
            self._publish_path(r["ns"], [])
        self.status = "Held"
        self._log("EMERGENCY STOP: Gazebo robots halted and goals cleared.")

    def on_pause(self, msg):
        if msg.data and self.status == "Running":
            self._stop_all()
            self.status = "Paused"
            self._log("Gazebo mission paused.")
        elif not msg.data:
            if not self.check_dashboard_watchdog() or getattr(self, "dashboard_fault_latched", False):
                self._stop_all()
                self._log("Resume blocked: dashboard connection loss requires a fresh mission or reset.")
                return
            if self.estop_latched:
                self._stop_all()
                self._log("Resume blocked: EMERGENCY STOP is latched.")
                return
            if (self.status in {"Paused", "Blocked"} or any(r.get("paused") for r in self.robots.values())) and any(r["goal"] is not None and r["phase"] != "done" for r in self.robots.values()):
                for r in self.robots.values():
                    r["paused"] = False
                    r["blocked_since"] = None
                self.status = "Running"
                self._log("Gazebo mission resumed.")

    def on_obstacle_cmd(self, msg):
        cell = None
        if msg.data.strip():
            try:
                payload = json.loads(msg.data)
                if isinstance(payload, dict) and "cell" in payload:
                    cx, cy = int(payload["cell"][0]), int(payload["cell"][1])
                    if 0 <= cx < W and 0 <= cy < H:
                        cell = (cx, cy)
            except Exception:
                pass
        protected = set(BASES.values()) | set(ZONES.values()) | {self._cell(r) for r in self.robots.values()}
        for r in self.robots.values():
            if r["origin"]:
                protected.add((clamp(int(round(r["origin"][0])), 0, W - 1), clamp(int(round(r["origin"][1])), 0, H - 1)))
            if r["goal"]:
                protected.add((clamp(int(round(r["goal"][0])), 0, W - 1), clamp(int(round(r["goal"][1])), 0, H - 1)))
        if cell is None:
            for ns in ("r1", "r2"):
                r = self.robots[ns]
                if r["goal"] is None or r["phase"] == "done":
                    continue
                for p in r["path"][1:-1]:
                    if p not in protected and p not in self._blocks():
                        cell = p
                        break
                if cell is not None:
                    break
        if cell is None or cell in self._blocks() or cell in protected:
            self._log("Obstacle command ignored: no safe cell available.")
            return
        self.dynamic_obstacles.add(cell)
        self.replans += 1
        self._spawn_gazebo_obstacle(cell)
        self._replan_all()
        self._log(f"Dynamic obstacle spawned at {cell}; A* replanned.")

    def _spawn_gazebo_obstacle(self, cell):
        if not self.spawn_cli.service_is_ready():
            return
        name = f"dyn_obs_{cell[0]}_{cell[1]}"
        if name in self.spawned_names:
            return
        req = SpawnEntity.Request()
        req.name = name
        req.xml = obstacle_box_sdf(name)
        req.initial_pose.position.x = float(cell[0])
        req.initial_pose.position.y = float(cell[1])
        req.initial_pose.position.z = 0.36
        self.spawn_cli.call_async(req)
        self.spawned_names.append(name)

    def on_reset_cmd(self, _msg):
        self._stop_all()
        if self.delete_cli.service_is_ready():
            for name in list(self.spawned_names):
                req = DeleteEntity.Request()
                req.name = name
                self.delete_cli.call_async(req)
        self.spawned_names.clear()
        self.dynamic_obstacles.clear()
        self.replans = 0
        self.mission = None
        self.estop_latched = False
        self.dashboard_fault_latched = False
        self.has_origin = False
        self.active_robots.clear()
        self.origin_robots.clear()
        self.pending_tasks = []
        self.conditional_tasks = []
        self.completed_task_ids = set()
        self.conditional_recovery_used = False
        for ns in ("r1", "r2"):
            r = self.robots[ns]
            r["goal"] = None
            r["path"] = []
            r["phase"] = "idle"
            r["paused"] = False
            r["active_task_id"] = None
            r["return_after"] = False
            r["replan_attempts"] = 0
            r["stalled"] = False
            r["blocked_since"] = None
            r["distance_m"] = 0.0
            r["origin"] = (r["x"], r["y"])
            r["trail"] = [[round(r["x"], 3), round(r["y"], 3)]]
            r["status"] = "Standby" if r["odom_received"] else "Waiting for Gazebo odom"
            self._publish_path(ns, [])
        self.status = "Ready"
        self._log("Gazebo navigator reset; dynamic obstacles cleared.")

    def _replan_all(self):
        if not self.check_dashboard_watchdog() or getattr(self, "dashboard_fault_latched", False):
            self._stop_all()
            return
        if self.estop_latched:
            self._stop_all()
            return
        paused = self.status == "Paused"
        found = False
        for ns in ("r1", "r2"):
            r = self.robots[ns]
            if r["goal"] is None or r["phase"] == "done":
                continue
            path = self._plan_robot(ns, r["goal"])
            if path:
                found = True
                if r["status"] in {"Waiting: blocked", "Waiting: LiDAR obstacle"}:
                    r["status"] = "Moving"
            else:
                r["status"] = "Waiting: blocked"
        if any(r["goal"] is not None and r["phase"] != "done" for r in self.robots.values()):
            self.status = "Paused" if paused else ("Running" if found else "Blocked")

    def control_loop(self):
        if not self.check_dashboard_watchdog():
            return
        if self.status not in {"Running", "Blocked"} or self.estop_latched or getattr(self, "dashboard_fault_latched", False):
            self._stop_all()
            return
        any_pending = False
        any_moved = False
        r1, r2 = self.robots["r1"], self.robots["r2"]
        inter_robot_dist = math.hypot(r1["x"] - r2["x"], r1["y"] - r2["y"])
        for ns in ("r1", "r2"):
            r = self.robots[ns]
            if r.get("paused"):
                self._stop_robot(ns)
                r["status"] = "Paused"
                any_pending = True
                continue
            if r["goal"] is None or r["phase"] in ("done", "failed"):
                self._stop_robot(ns)
                continue
            any_pending = True
            if not r["odom_received"]:
                self._stop_robot(ns)
                r["status"] = "Waiting for Gazebo odom"
                continue
            gx, gy = r["goal"]
            goal_dist = math.hypot(gx - r["x"], gy - r["y"])
            if goal_dist <= ARRIVAL_TOLERANCE_M:
                self._stop_robot(ns)
                if ((self.mission and self.mission["mission"] == "round_trip") or r.get("return_after")) and r["phase"] == "outbound":
                    r["goal"] = r["origin"]
                    r["phase"] = "returning"
                    r["status"] = "Returning to origin"
                    r["blocked_since"] = None
                    self._plan_robot(ns, r["goal"])
                    self._log(f"{r['id']} reached destination ({gx:.2f}, {gy:.2f}); returning to origin ({r['origin'][0]:.2f}, {r['origin'][1]:.2f}).")
                else:
                    tid = r.get("active_task_id")
                    if tid:
                        self.completed_task_ids.add(tid)
                        r["active_task_id"] = None
                    r["phase"] = "done"
                    r["status"] = "Arrived"
                    r["return_after"] = False
                    r["path"] = []
                    r["blocked_since"] = None
                    self._publish_path(ns, [])
                    self._log(f"{r['id']} arrived at ({r['x']:.2f}, {r['y']:.2f}) (target {gx:.2f}, {gy:.2f}, err={goal_dist:.2f}m).")
                    if self.pending_tasks:
                        r["goal"] = None
                        self._dispatch_ready_tasks()
                any_moved = True
                continue

            if not r["path"]:
                self._plan_robot(ns, r["goal"])
            if not r["path"]:
                self._stop_robot(ns)
                r["status"] = "Waiting: blocked"
                now_t = time.monotonic()
                if r["blocked_since"] is None:
                    r["blocked_since"] = now_t
                elif now_t - r["blocked_since"] >= 2.0:
                    self._mark_failed(ns, "no path to assigned goal")
                continue
            # Preserve obstacle wait time until motion is actually safe. A valid
            # grid path alone does not mean the live LiDAR obstruction cleared.

            # A sequential task may target a cell currently occupied by an idle
            # peer waiting on a dependency. The idle peer moves aside first.
            if self._yield_idle_peer(ns, r["goal"], r["path"]):
                r["path"] = self._plan_robot(ns, r["goal"]) or r["path"]

            # Advance past reached intermediate cell waypoints before decisions so
            # steering targets the next actual waypoint.
            while len(r["path"]) > 1:
                wx, wy = r["path"][0]
                if math.hypot(wx - r["x"], wy - r["y"]) < 0.28:
                    r["path"].pop(0)
                else:
                    break

            other = self.robots["r2" if ns == "r1" else "r1"]
            other_cell = self._cell(other)
            r1_moving = r1["goal"] is not None and r1["phase"] not in ("done", "failed") and not r1.get("paused")
            # Lower-priority R2 yields early to an active R1; stopping before
            # close approach leaves room for braking/ODE coasting.
            if ns == "r2" and r1_moving and inter_robot_dist < 1.15 and not r1.get("stalled"):
                self._stop_robot(ns)
                r["status"] = "Yielding to R1"
                any_moved = True
                continue
            path_cells = {(clamp(int(round(float(px))), 0, W - 1), clamp(int(round(float(py))), 0, H - 1))
                          for px, py in r["path"]}
            # Proactively route around a nearby peer's cell before LiDAR contact,
            # including a paused or idle robot that blocks the current route.
            if other_cell in path_cells and inter_robot_dist < 1.35:
                detour = self._peer_detour(ns, r["goal"], other_cell)
                if detour:
                    r["path"] = detour
                    r["status"] = "Detouring around peer"
                    self._log(f"{r['id']} proactively detouring around {other['id']} at {other_cell}.")
                    path_cells = {(clamp(int(round(float(px))), 0, W - 1), clamp(int(round(float(py))), 0, H - 1))
                                  for px, py in r["path"]}
                else:
                    self._stop_robot(ns)
                    r["status"] = "Yielding to peer robot"
                    continue

            tx, ty = float(r["path"][0][0]), float(r["path"][0][1])
            err = normalize_angle(math.atan2(ty - r["y"], tx - r["x"]) - r["yaw"])
            twist = Twist()
            if r["front_blocked"]:
                d_obs = r["front_min"] or 0.35
                ox_f = r["x"] + (d_obs + 0.15) * math.cos(r["yaw"])
                oy_f = r["y"] + (d_obs + 0.15) * math.sin(r["yaw"])
                peer_ahead = math.hypot(ox_f - other["x"], oy_f - other["y"]) < 0.72
                if peer_ahead:
                    if ns == "r2" and r1_moving and not r1.get("paused"):
                        self._stop_robot(ns)
                        r["status"] = "Yielding to R1"
                        r["blocked_since"] = None
                        any_moved = True
                        continue
                    path_cells = {(clamp(int(round(float(px))), 0, W - 1), clamp(int(round(float(py))), 0, H - 1))
                                  for px, py in r["path"]}
                    if other_cell not in path_cells:
                        # The current route already goes around the peer; keep steering
                        # toward the lateral waypoint instead of freezing head-on.
                        r["blocked_since"] = None
                    else:
                        detour = self._peer_detour(ns, r["goal"], other_cell)
                        if detour:
                            r["path"] = detour
                            r["blocked_since"] = None
                            r["status"] = "Detouring around peer"
                            tx, ty = float(r["path"][0][0]), float(r["path"][0][1])
                            err = normalize_angle(math.atan2(ty - r["y"], tx - r["x"]) - r["yaw"])
                            self._log(f"{r['id']} detouring around {other['id']} at {other_cell}.")
                        else:
                            self._stop_robot(ns)
                            r["status"] = "Yielding to peer robot"
                            r["blocked_since"] = time.monotonic()
                            any_moved = True
                            continue
                else:
                    r["status"] = "Waiting: LiDAR obstacle"
                    self._stop_robot(ns)
                    now_t = time.monotonic()
                    if r["blocked_since"] is None:
                        r["blocked_since"] = now_t
                    elif now_t - r["blocked_since"] > 1.5:
                        ox = clamp(int(round(ox_f)), 0, W - 1)
                        oy = clamp(int(round(oy_f)), 0, H - 1)
                        cell = (ox, oy)
                        if r.get("replan_attempts", 0) >= 5:
                            self._mark_failed(ns, "reached max replan attempts (5)")
                            continue
                        if cell not in self._blocks() and cell != self._cell(r):
                            self.dynamic_obstacles.add(cell)
                        self.replans += 1
                        r["replan_attempts"] = r.get("replan_attempts", 0) + 1
                        self._log(f"LiDAR detected obstacle at {cell}; {r['id']} replanning (attempt {r['replan_attempts']}/5).")
                        self._replan_all()
                        r["blocked_since"] = now_t
                    continue

            r["blocked_since"] = None
            if abs(err) > 0.32:
                twist.angular.z = clamp(2.1 * err, -1.4, 1.4)
            else:
                # Slow down nicely near final goal for crisp arrival accuracy.
                spd = 0.68 if goal_dist > 0.9 else clamp(0.65 * goal_dist, 0.14, 0.45)
                twist.linear.x = clamp(spd, 0.14, 0.68)
                twist.angular.z = clamp(1.8 * err, -1.2, 1.2)
            self.cmd_pubs[ns].publish(twist)
            r["status"] = "Returning to origin" if r["phase"] == "returning" else "Moving"
            any_moved = True

        if not any_pending and not self.pending_tasks and not self.conditional_tasks:
            failed = [r for r in self.robots.values() if r["phase"] == "failed"]
            if failed and not self.conditional_recovery_used:
                self._stop_all()
                self.status = "Blocked"
                self._log(f"Gazebo mission blocked: {', '.join(r['id'] for r in failed)} failed with no recovery task.")
            else:
                self.status = "Completed"
                self._stop_all()
                if failed and self.conditional_recovery_used:
                    self._log(f"Conditional reassignment completed task after {', '.join(r['id'] for r in failed)} failed.")
                elif self.mission and self.mission["mission"] == "round_trip":
                    errs = []
                    for ns in ("r1", "r2"):
                        r = self.robots[ns]
                        if r["goal"] is not None and r["origin"] is not None:
                            errs.append(f"{r['id']} err={math.hypot(r['x']-r['origin'][0], r['y']-r['origin'][1]):.2f}m")
                    self._log("Gazebo round trip completed. " + ", ".join(errs))
                else:
                    self._log("Gazebo mission completed.")

    def _mark_failed(self, ns, reason):
        """Mark a robot as failed/stalled and activate any matching conditional recovery task."""
        r = self.robots[ns]
        if r["phase"] == "failed":
            return
        r["stalled"] = True
        r["phase"] = "failed"
        r["status"] = "Waiting: blocked"
        self._stop_robot(ns)
        self._log(f"{r['id']} failed: {reason}; holding safely.")
        self._activate_conditional_tasks(ns, "if_r1_blocked" if ns == "r1" else "on_robot_failure")

    def _activate_conditional_tasks(self, failed_ns, reason):
        if not self.conditional_tasks:
            return
        activated = []
        for ct in self.conditional_tasks:
            cond = ct.get("condition")
            if cond in (reason, "if_r1_blocked", "on_robot_failure"):
                if cond == "if_r1_blocked" and failed_ns != "r1":
                    continue
                ct_ready = dict(ct, condition=None)
                self.pending_tasks.append(ct_ready)
                activated.append(ct)
                self._log(f"Conditional recovery triggered: {ct.get('task_id')} for {ct.get('robot_id')} ({cond}).")
        for ct in activated:
            self.conditional_tasks.remove(ct)
        if activated:
            self.conditional_recovery_used = True
            self._dispatch_ready_tasks()
            if (any(r["goal"] is not None and r["phase"] not in ("done", "failed", "idle") and not r.get("paused")
                    for r in self.robots.values())
                    and not self.estop_latched and not getattr(self, "dashboard_fault_latched", False)):
                self.status = "Running"

    def _publish_path(self, ns, path):
        msg = Path()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "map"
        for gx, gy in path:
            p = PoseStamped()
            p.header = msg.header
            p.pose.position.x = float(gx)
            p.pose.position.y = float(gy)
            p.pose.position.z = 0.05
            p.pose.orientation.w = 1.0
            msg.poses.append(p)
        self.path_pubs[ns].publish(msg)

    def publish_status(self):
        payload = {
            "simulator": "gazebo_classic",
            "status": self.status,
            "mission": self.mission,
            "replans": self.replans,
            "dynamic_obstacles": sorted(self.dynamic_obstacles),
            "last_event": self.last_event,
            "estop_latched": self.estop_latched,
            "dashboard_connected": self._dashboard_connected(),
            "dashboard_fault_latched": getattr(self, "dashboard_fault_latched", False),
            "active_robots": sorted(ns.upper() for ns in self.active_robots),
            "timestamp": time.time(),
            "robots": {
                r["id"]: {
                    "ns": r["ns"],
                    "odom_received": r["odom_received"],
                    "x": round(r["x"], 3),
                    "y": round(r["y"], 3),
                    "yaw": round(r["yaw"], 3),
                    "distance_m": round(r["distance_m"], 2),
                    "goal": [round(r["goal"][0], 2), round(r["goal"][1], 2)] if r["goal"] else None,
                    "origin": [round(r["origin"][0], 2), round(r["origin"][1], 2)] if r["origin"] else None,
                    "path": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in r["path"]],
                    "trail": r["trail"][-MAX_TRAIL:],
                    "phase": r["phase"],
                    "status": r["status"],
                    "lidar_min": r["lidar_min"],
                    "front_blocked": r["front_blocked"],
                    "linear_vel": r.get("linear_vel", 0.0),
                    "angular_vel": r.get("angular_vel", 0.0),
                    "paused": r.get("paused", False),
                    "stalled": r.get("stalled", False),
                }
                for r in self.robots.values()
            },
        }
        msg = String()
        msg.data = json.dumps(payload)
        self.status_pub.publish(msg)

    def publish_markers(self):
        ma = MarkerArray()
        now = self.get_clock().now().to_msg()
        # Publish a complete scene snapshot. RViz retains ADD markers forever;
        # obstacle/trail count changes otherwise leave stale IDs and ghost labels.
        clear = Marker()
        clear.header.frame_id = "map"
        clear.header.stamp = now
        clear.action = Marker.DELETEALL
        ma.markers.append(clear)
        mid = 0

        def add_cyl(x, y, rgba, r_size=0.42, h_size=0.04, ns_name="zones"):
            nonlocal mid
            m = Marker()
            m.header.frame_id = "map"
            m.header.stamp = now
            m.ns = ns_name
            m.id = mid
            mid += 1
            m.type = Marker.CYLINDER
            m.action = Marker.ADD
            m.pose.position.x = float(x)
            m.pose.position.y = float(y)
            m.pose.position.z = h_size / 2.0
            m.pose.orientation.w = 1.0
            m.scale.x = r_size * 2.0
            m.scale.y = r_size * 2.0
            m.scale.z = h_size
            m.color.r, m.color.g, m.color.b, m.color.a = rgba
            ma.markers.append(m)

        def add_text(x, y, text, z=0.55, ns_name="labels"):
            nonlocal mid
            m = Marker()
            m.header.frame_id = "map"
            m.header.stamp = now
            m.ns = ns_name
            m.id = mid
            mid += 1
            m.type = Marker.TEXT_VIEW_FACING
            m.action = Marker.ADD
            m.pose.position.x = float(x)
            m.pose.position.y = float(y)
            m.pose.position.z = z
            m.pose.orientation.w = 1.0
            m.scale.z = 0.36
            m.color.r = m.color.g = m.color.b = 0.96
            m.color.a = 1.0
            m.text = text
            ma.markers.append(m)

        def add_box(x, y, rgba, size=0.72, h_size=0.80, ns_name="walls"):
            nonlocal mid
            m = Marker()
            m.header.frame_id = "map"
            m.header.stamp = now
            m.ns = ns_name
            m.id = mid
            mid += 1
            m.type = Marker.CUBE
            m.action = Marker.ADD
            m.pose.position.x = float(x)
            m.pose.position.y = float(y)
            m.pose.position.z = h_size / 2.0
            m.pose.orientation.w = 1.0
            m.scale.x = size
            m.scale.y = size
            m.scale.z = h_size
            m.color.r, m.color.g, m.color.b, m.color.a = rgba
            ma.markers.append(m)

        for key, rgba, label in (("r1", (0.20, 0.78, 0.70, 0.9), "BASE R1 (1,1)"), ("r2", (0.32, 0.56, 0.94, 0.9), "BASE R2 (1,6)")):
            bx, by = BASES[key]
            add_cyl(bx, by, rgba, ns_name="bases")
            add_text(bx, by, label, z=0.42)
        for name, (zx, zy) in ZONES.items():
            add_cyl(zx, zy, (0.96, 0.72, 0.24, 0.92), ns_name="zones")
            add_text(zx, zy, f"{name.upper()} ({zx},{zy})", z=0.46)
        for wx, wy in WALLS:
            add_box(wx, wy, (0.28, 0.34, 0.42, 0.90), ns_name="walls")
        for ox, oy in self.dynamic_obstacles:
            add_box(ox, oy, (1.0, 0.46, 0.14, 0.95), size=0.60, h_size=0.72, ns_name="dynamic_obstacles")
        # Floating robot ID labels following live Gazebo odometry
        for ns, rgba in (("r1", (0.36, 0.90, 0.82, 1.0)), ("r2", (0.54, 0.71, 1.0, 1.0))):
            r = self.robots[ns]
            m = Marker()
            m.header.frame_id = "map"
            m.header.stamp = now
            m.ns = "robot_labels"
            m.id = mid
            mid += 1
            m.type = Marker.TEXT_VIEW_FACING
            m.action = Marker.ADD
            m.pose.position.x = float(r["x"])
            m.pose.position.y = float(r["y"])
            m.pose.position.z = 0.62
            m.pose.orientation.w = 1.0
            m.scale.z = 0.34
            m.color.r, m.color.g, m.color.b, m.color.a = rgba
            m.text = r["id"]
            ma.markers.append(m)
        # Live recorded robot trajectories in RViz2
        for ns, rgba in (("r1", (0.36, 0.90, 0.82, 0.75)), ("r2", (0.54, 0.71, 1.0, 0.75))):
            r = self.robots[ns]
            if len(r["trail"]) >= 2:
                from geometry_msgs.msg import Point
                m = Marker()
                m.header.frame_id = "map"
                m.header.stamp = now
                m.ns = "robot_trails"
                m.id = mid
                mid += 1
                m.type = Marker.LINE_STRIP
                m.action = Marker.ADD
                m.scale.x = 0.05
                m.color.r, m.color.g, m.color.b, m.color.a = rgba
                m.points = [Point(x=float(px), y=float(py), z=0.04) for px, py in r["trail"][-MAX_TRAIL:]]
                ma.markers.append(m)
        self.marker_pub.publish(ma)


def main(args=None):
    rclpy.init(args=args)
    node = AstraMissionNavigator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node._stop_all()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
