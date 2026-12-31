"""Offline launch/URDF/RViz contracts; optional real ROS substitution evaluation.

Run: python3 -B -m unittest -v test_ros_config
No nodes, Gazebo, network, or ROS imports are needed by the structural tests.
"""
import ast
import logging
import os
from pathlib import Path
import re
import shutil
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "ros2_ws/src/astra_connect_sim"
LAUNCH = PACKAGE / "launch/astra_gazebo.launch.py"


class Record:
    """Capture launch constructor arguments, without emulating ROS evaluation."""

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


def launch_actions(**overrides):
    # Execute only the real factory, not imports or any launch actions. This
    # exercises both loop iterations and preserves actual parameter expressions.
    tree = ast.parse(LAUNCH.read_text())
    factory = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                   and n.name == "generate_launch_description")
    names = ("DeclareLaunchArgument", "IncludeLaunchDescription", "IfCondition",
             "PythonLaunchDescriptionSource", "LaunchConfiguration", "Node",
             "Command", "ParameterValue")
    env = dict.fromkeys(names, Record)
    env.update(os=os, LaunchDescription=lambda actions: actions,
               get_package_share_directory=lambda name: str(PACKAGE))
    env.update(overrides)
    exec(compile(ast.Module(body=[factory], type_ignores=[]), str(LAUNCH), "exec"), env)
    return env["generate_launch_description"]()


def nodes(actions, executable):
    return [a.kwargs for a in actions if a.kwargs.get("executable") == executable]


def constants(path):
    # Read only module-level assignments, avoiding imports of ROS or services.
    statements = [n for n in ast.parse(path.read_text()).body
                  if isinstance(n, ast.Assign)]
    env = {}
    exec(compile(ast.Module(body=statements, type_ignores=[]), str(path), "exec"), env)
    return env


def rviz_displays():
    # Deliberately scoped to the checked-in block-style RViz display list; no
    # PyYAML dependency. Indentation prevents confusing a nested Topic.Value
    # with a display property or with another display's QoS.
    text = (PACKAGE / "rviz/astra_connect.rviz").read_text()
    displays = text.split("  Displays:\n", 1)[1].split("\n  Enabled:", 1)[0]
    return ["    - Class:" + block for block in displays.split("    - Class:")[1:]]


def field(block, key, indent=6):
    match = re.search(r"^" + " " * indent + re.escape(key) + r": (.+)$", block, re.M)
    if not match:
        raise AssertionError(f"Missing {key!r} at indentation {indent}:\n{block}")
    return match.group(1)


class TestLaunchContracts(unittest.TestCase):
    def test_both_descriptions_are_explicit_strings_and_namespaced(self):
        actions = launch_actions()
        publishers = nodes(actions, "robot_state_publisher")
        self.assertEqual([n["namespace"] for n in publishers], ["r1", "r2"])
        descriptions = []
        for node in publishers:
            ns = node["namespace"]
            with self.subTest(robot=ns):
                params, = node["parameters"]
                value = params["robot_description"]
                self.assertIsInstance(value, Record)
                self.assertIs(value.kwargs["value_type"], str)
                command, = value.args
                self.assertIsInstance(command, Record)
                text = "".join(command.args[0])
                self.assertIn("xacro ", text)
                self.assertIn(str(PACKAGE / "urdf/astra_bot.urdf.xacro"), text)
                self.assertIn(f" robot_name:={ns}", text)
                self.assertEqual(params["frame_prefix"], ns + "/")
                self.assertIs(params["use_sim_time"], True)
                descriptions.append(value)
        self.assertIsNot(descriptions[0], descriptions[1])
        spawns = nodes(actions, "spawn_entity.py")
        self.assertEqual(len(spawns), 2)
        for ns, spawn in zip(("r1", "r2"), spawns):
            args = spawn["arguments"]
            for flag, expected in (("-entity", ns), ("-robot_namespace", ns),
                                   ("-topic", f"/{ns}/robot_description")):
                self.assertEqual(args[args.index(flag) + 1], expected)
        transforms = nodes(actions, "static_transform_publisher")
        self.assertEqual(len(transforms), 2)
        for ns, transform in zip(("r1", "r2"), transforms):
            args = transform["arguments"]
            self.assertEqual(args[args.index("--frame-id") + 1], "map")
            self.assertEqual(args[args.index("--child-frame-id") + 1], ns + "/odom")

    def test_dashboard_watchdog_follows_explicit_launch_mode(self):
        navigator, = nodes(launch_actions(), "mission_navigator")
        params, = navigator["parameters"]
        self.assertIs(params["use_sim_time"], True)
        value = params["require_dashboard_heartbeat"]
        self.assertIs(value.kwargs["value_type"], bool)
        launch_choice, = value.args
        self.assertEqual(launch_choice.args, ("with_dashboard",))

    def test_rviz_launch_and_installed_assets(self):
        rviz, = nodes(launch_actions(), "rviz2")
        self.assertEqual(rviz["arguments"], ["-d", str(PACKAGE / "rviz/astra_connect.rviz")])
        # Capture setup() without importing setuptools or building a package.
        tree = ast.parse((PACKAGE / "setup.py").read_text())
        tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
        calls = []
        env = dict(os=os, glob=lambda pattern: [str(p.relative_to(PACKAGE))
                                              for p in PACKAGE.glob(pattern)],
                   setup=lambda **kwargs: calls.append(kwargs))
        exec(compile(tree, "setup.py", "exec"), env)
        assets = dict(calls[0]["data_files"])
        for folder, filename in (("launch", "astra_gazebo.launch.py"),
                                 ("urdf", "astra_bot.urdf.xacro"),
                                 ("rviz", "astra_connect.rviz"),
                                 ("worlds", "astra_arena.world")):
            self.assertIn(f"{folder}/{filename}", assets[f"share/astra_connect_sim/{folder}"])


class TestURDFAndRViz(unittest.TestCase):
    def test_joint_states_and_lidar_tf_chain(self):
        robot = ET.parse(PACKAGE / "urdf/astra_bot.urdf.xacro").getroot()
        plugins = {p.get("name"): p for p in robot.iter("plugin")}
        drive = plugins["diff_drive"]
        joints = plugins["joint_state_publisher"]
        lidar = plugins["gazebo_ros_ray_sensor"]
        self.assertEqual(joints.get("filename"), "libgazebo_ros_joint_state_publisher.so")
        wheel_names = [n.text for n in joints.findall("joint_name")]
        self.assertEqual(wheel_names, ["left_wheel_joint", "right_wheel_joint"])
        self.assertEqual(wheel_names, [drive.findtext("left_joint"), drive.findtext("right_joint")])
        for name in wheel_names:
            self.assertEqual(robot.find(f"joint[@name='{name}']").get("type"), "continuous")
        for plugin in (drive, joints, lidar):
            self.assertEqual(plugin.findtext("ros/namespace"), "${ns}")
        self.assertEqual(joints.findtext("ros/remapping"), "~/out:=joint_states")
        self.assertEqual(drive.findtext("odometry_frame"), "${ns}/odom")
        self.assertEqual(drive.findtext("robot_base_frame"), "${ns}/base_footprint")
        self.assertEqual(drive.findtext("publish_odom_tf"), "true")
        self.assertEqual(drive.findtext("publish_wheel_tf"), "false")
        self.assertEqual(lidar.findtext("frame_name"), "${ns}/lidar_link")
        self.assertEqual(lidar.findtext("ros/remapping"), "~/out:=scan")
        self.assertEqual(lidar.findtext("output_type"), "sensor_msgs/LaserScan")
        for name, parent, child in (("base_joint", "base_footprint", "base_link"),
                                    ("lidar_joint", "base_link", "lidar_link")):
            joint = robot.find(f"joint[@name='{name}']")
            self.assertEqual(joint.find("parent").get("link"), parent)
            self.assertEqual(joint.find("child").get("link"), child)
            self.assertIsNotNone(robot.find(f"link[@name='{child}']"))

    def test_zero_velocity_uses_direct_wheel_setpoints(self):
        robot = ET.parse(PACKAGE / "urdf/astra_bot.urdf.xacro").getroot()
        drive = robot.find(".//plugin[@name='diff_drive']")
        self.assertEqual(float(drive.findtext("max_wheel_acceleration")), 0.0)
        self.assertGreater(float(drive.findtext("max_wheel_torque")), 0.0)

    def test_rviz_description_and_scan_qos(self):
        displays = rviz_displays()
        for kind, topic, reliability, durability in (
                ("RobotModel", "robot_description", "Reliable", "Transient Local"),
                ("LaserScan", "scan", "Best Effort", "Volatile"),
                ("Path", "planned_path", "Reliable", "Volatile")):
            selected = [b for b in displays if b.startswith(f"    - Class: rviz_default_plugins/{kind}\n")]
            self.assertEqual(len(selected), 2)
            for ns, block in zip(("r1", "r2"), selected):
                with self.subTest(robot=ns, display=kind):
                    self.assertEqual(field(block, "Enabled"), "true")
                    self.assertEqual(field(block, "Value", 8), f"/{ns}/{topic}")
                    self.assertEqual(field(block, "Reliability Policy", 8), reliability)
                    self.assertEqual(field(block, "Durability Policy", 8), durability)
                    self.assertEqual(field(block, "History Policy", 8), "Keep Last")
                    if kind == "RobotModel":
                        self.assertEqual(field(block, "Description Source"), "Topic")
                        self.assertEqual(field(block, "TF Prefix"), ns)
                        self.assertEqual(field(block, "Depth", 8), "1")
        text = (PACKAGE / "rviz/astra_connect.rviz").read_text()
        self.assertEqual(field(text, "Fixed Frame", 4), "map")


class TestCoordinates(unittest.TestCase):
    def test_physics_resolves_stationary_wheel_contacts(self):
        world = ET.parse(PACKAGE / 'worlds/astra_arena.world').getroot()
        physics = world.find('world/physics')
        self.assertEqual(float(physics.findtext('max_step_size')), 0.001)
        self.assertEqual(float(physics.findtext('real_time_update_rate')), 1000)
        self.assertEqual(physics.findtext('ode/solver/type'), 'world')
        self.assertEqual(int(physics.findtext('ode/solver/iters')), 100)
        self.assertEqual(float(physics.findtext('ode/constraints/cfm')), 0.00001)

    def test_mission_navigator_spawn_and_world_agree(self):
        mission = constants(ROOT / "mission.py")
        navigator = constants(PACKAGE / "astra_connect_sim/mission_navigator.py")
        for key in ("W", "H", "WALLS", "ZONES"):
            self.assertEqual(mission[key], navigator[key], key)
        bases = dict(zip(("r1", "r2"), mission["BASES"]))
        self.assertEqual(bases, navigator["BASES"])
        for spawn in nodes(launch_actions(), "spawn_entity.py"):
            args = spawn["arguments"]
            ns = args[args.index("-entity") + 1]
            self.assertEqual(tuple(float(args[args.index(flag) + 1]) for flag in ("-x", "-y")), bases[ns])
        world = ET.parse(PACKAGE / "worlds/astra_arena.world").getroot()

        def positions(model):
            return {link.get("name"): tuple(map(float, link.findtext("pose").split()[:2]))
                    for link in world.findall(f"world/model[@name='{model}']/link")}

        obstacles = positions("static_obstacles")
        self.assertEqual(set(obstacles.values()), mission["WALLS"])
        self.assertEqual(len(obstacles), len(mission["WALLS"]))
        markers = positions("zone_markers")
        for ns, xy in bases.items():
            self.assertEqual(markers["base_" + ns], xy)
        for zone, xy in mission["ZONES"].items():
            self.assertEqual(markers["zone_" + zone], xy)
        borders = positions("arena_walls")
        w, h = mission["W"], mission["H"]
        self.assertEqual(borders, {"south_border": ((w - 1) / 2, -0.55),
                                   "north_border": ((w - 1) / 2, h - 0.45),
                                   "west_border": (-0.55, (h - 1) / 2),
                                   "east_border": (w - 0.45, (h - 1) / 2)})


class TestROSSubstitution(unittest.TestCase):
    def test_actual_command_and_parameter_value_preserve_colon_xml(self):
        try:
            from launch import LaunchContext
            from launch.substitutions import Command, LaunchConfiguration
            from launch_ros.parameter_descriptions import ParameterValue
            import xacro  # noqa: F401 -- verify the executable's dependency too
        except ImportError as error:
            self.skipTest(f"ROS launch/launch_ros/xacro unavailable: {error}")
        if shutil.which("xacro") is None:
            self.skipTest("ROS xacro executable unavailable on PATH")
        # Actual production Command and ParameterValue, with inert Node captures:
        # no ROS graph, launch service, installed package share, or Gazebo needed.
        # Launch normally creates ~/.ros/log even for substitution evaluation.
        # Replace only its logger, keeping this test free of filesystem writes.
        logger = patch("launch.logging.get_logger", side_effect=logging.getLogger)
        logger.start()
        self.addCleanup(logger.stop)
        actions = launch_actions(Command=Command, ParameterValue=ParameterValue,
                                 LaunchConfiguration=LaunchConfiguration)
        for enabled in ("true", "false"):
            # ParameterValue caches evaluation within one launch instance.
            independent = launch_actions(Command=Command, ParameterValue=ParameterValue,
                                         LaunchConfiguration=LaunchConfiguration)
            navigator, = nodes(independent, "mission_navigator")
            context = LaunchContext()
            context.launch_configurations["with_dashboard"] = enabled
            self.assertEqual(navigator["parameters"][0]["require_dashboard_heartbeat"].evaluate(context),
                             enabled == "true")
        publishers = nodes(actions, "robot_state_publisher")
        self.assertEqual(len(publishers), 2)
        for node in publishers:
            ns = node["namespace"]
            with self.subTest(robot=ns):
                description = node["parameters"][0]["robot_description"]
                xml = description.evaluate(LaunchContext())
                self.assertIsInstance(xml, str)
                # The checked-in xacro comments contain ': ', the YAML parsing
                # regression trigger; ensure this test really exercises it.
                self.assertIn(": ", xml)
                robot = ET.fromstring(xml)
                self.assertEqual(robot.tag, "robot")
                self.assertNotIn("${", xml)
                self.assertEqual(robot.find(".//plugin[@name='diff_drive']/ros/namespace").text, ns)
                self.assertEqual(robot.find(".//plugin[@name='gazebo_ros_ray_sensor']/frame_name").text,
                                 ns + "/lidar_link")


if __name__ == "__main__":
    unittest.main()
