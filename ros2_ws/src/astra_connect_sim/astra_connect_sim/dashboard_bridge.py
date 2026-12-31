"""Authoritative bridge between Astra Connect dashboard and ROS 2/Gazebo topics.

Forwards REAL /astra_connect/fleet_status telemetry to the dashboard and drains
the dashboard's explicit command queue (/api/ros/commands) into ROS 2 topics.
Never fabricates poses, LiDAR readings, or mission completions.
"""
import json
import re
import urllib.request

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Empty, String


class DashboardBridge(Node):
    def __init__(self):
        super().__init__("astra_dashboard_bridge")
        self.declare_parameter("dashboard_port", 8770)
        port = int(self.get_parameter("dashboard_port").value)
        self.base = f"http://127.0.0.1:{port}"
        self.token = None

        self.mission_pub = self.create_publisher(String, "/astra_connect/mission_cmd", 10)
        self.estop_pub = self.create_publisher(Bool, "/astra_connect/estop", 10)
        self.pause_pub = self.create_publisher(Bool, "/astra_connect/pause", 10)
        self.obs_pub = self.create_publisher(String, "/astra_connect/obstacle_cmd", 10)
        self.reset_pub = self.create_publisher(Empty, "/astra_connect/reset_cmd", 10)
        self.heartbeat_pub = self.create_publisher(Empty, "/astra_connect/dashboard_heartbeat", 1)

        self.create_subscription(String, "/astra_connect/fleet_status", self.on_ros_status, 10)
        self.create_timer(0.2, self.poll_commands)
        self.get_logger().info(f"Dashboard bridge targeting {self.base}")

    def _ensure_token(self):
        if self.token:
            return True
        try:
            with urllib.request.urlopen(self.base + "/", timeout=0.6) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            m = re.search(r'token="([^"]+)"', html)
            if m:
                self.token = m.group(1)
                return True
        except Exception:
            pass
        return False

    def _post(self, path, payload):
        if not self._ensure_token():
            return
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Connect-Token": self.token},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            resp.read()

    def _get(self, path):
        if not self._ensure_token():
            return None
        req = urllib.request.Request(
            self.base + path,
            headers={"X-Connect-Token": self.token},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            return json.load(resp)

    def on_ros_status(self, msg):
        try:
            st = json.loads(msg.data)
            self._post(
                "/api/ros/heartbeat",
                {
                    "simulator": st.get("simulator", "gazebo_classic"),
                    "status": st.get("status", "Ready"),
                    "replans": int(st.get("replans", 0)),
                    "last_event": st.get("last_event", ""),
                    "robots": st.get("robots", {}),
                    "active_robots": st.get("active_robots", []),
                    "obstacles": st.get("dynamic_obstacles", []),
                },
            )
        except Exception as exc:
            self.token = None
            self.get_logger().debug(f"Heartbeat skipped: {exc}")

    def poll_commands(self):
        try:
            data = self._get("/api/ros/commands")
        except Exception:
            self.token = None
            return
        if not isinstance(data, dict) or not isinstance(data.get("commands"), list):
            return
        # Only successful authenticated dashboard contact renews the navigator's
        # lease. A running bridge with an unreachable dashboard is not healthy.
        self.heartbeat_pub.publish(Empty())
        for cmd in data["commands"]:
            ctype = cmd.get("type")
            if ctype == "mission":
                out = String()
                out.data = json.dumps(cmd.get("mission", {}))
                self.mission_pub.publish(out)
                self.get_logger().info(f"Forwarded mission_cmd: {cmd.get('mission', {}).get('mission')}")
            elif ctype == "estop":
                self.estop_pub.publish(Bool(data=True))
                self.get_logger().info("Forwarded E-STOP to Gazebo.")
            elif ctype == "pause":
                self.pause_pub.publish(Bool(data=bool(cmd.get("value"))))
                self.get_logger().info(f"Forwarded pause={bool(cmd.get('value'))}.")
            elif ctype == "obstacle":
                payload = {"cell": cmd["cell"]} if "cell" in cmd else None
                self.obs_pub.publish(String(data=json.dumps(payload) if payload else ""))
                self.get_logger().info("Forwarded dynamic obstacle request.")
            elif ctype == "reset":
                self.reset_pub.publish(Empty())
                self.get_logger().info("Forwarded reset command.")


def main(args=None):
    rclpy.init(args=args)
    node = DashboardBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
