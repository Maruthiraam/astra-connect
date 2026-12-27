"""Optional ROS 2 Humble telemetry-only bridge. No actuation."""
import json, urllib.request, sys
try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String
    from geometry_msgs.msg import PoseStamped
except ImportError as exc:
    raise SystemExit(
        "ROS 2 Python libraries (rclpy) not found. Source /opt/ros/humble/setup.bash first "
        f"or use standalone mode (`python3 connect.py --demo`). Details: {exc}"
    )
class Bridge(Node):
    def __init__(self,port):
        super().__init__("astra_connect_telemetry")
        self.port=port;self.state_pub=self.create_publisher(String,"/astra_connect/state",10)
        self.poses={k:self.create_publisher(PoseStamped,f"/astra_connect/{k.lower()}/pose",10) for k in ("R1","R2")}
        self.create_timer(.5,self.poll)
    def poll(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/state",timeout=.4) as r:state=json.load(r)
            msg=String();msg.data=json.dumps(state,ensure_ascii=False);self.state_pub.publish(msg)
            for robot in state["robots"]:
                pose=PoseStamped();pose.header.stamp=self.get_clock().now().to_msg();pose.header.frame_id="map";pose.pose.position.x=float(robot["pos"][0]);pose.pose.position.y=float(robot["pos"][1]);pose.pose.orientation.w=1.0
                self.poses[robot["id"]].publish(pose)
        except Exception as e:self.get_logger().warning("Simulation telemetry unavailable: "+str(e))
def main():
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8770;rclpy.init(args=[]);node=Bridge(port)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:node.destroy_node();rclpy.try_shutdown()
if __name__=="__main__":main()
