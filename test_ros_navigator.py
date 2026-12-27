"""ROS-enabled visualization regressions; skipped on standalone CI hosts."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).parent / 'ros2_ws/src/astra_connect_sim'))
try:
    from astra_connect_sim.mission_navigator import AstraMissionNavigator
    from visualization_msgs.msg import Marker
except ImportError:
    ROS_AVAILABLE = False
else:
    ROS_AVAILABLE = True


@unittest.skipUnless(ROS_AVAILABLE, 'ROS 2 libraries are optional; source Humble to run')
class TestArenaMarkers(unittest.TestCase):
    def setUp(self):
        self.node = AstraMissionNavigator.__new__(AstraMissionNavigator)
        self.node.get_clock = Mock()
        from builtin_interfaces.msg import Time
        self.node.get_clock.return_value.now.return_value.to_msg.return_value = Time()
        self.node.marker_pub = Mock()
        self.node.dynamic_obstacles = {(3, 3), (8, 1)}
        self.node.robots = {
            'r1': {'id': 'R1', 'x': 1.0, 'y': 1.0, 'trail': [[1, 1], [2, 1]]},
            'r2': {'id': 'R2', 'x': 1.0, 'y': 6.0, 'trail': [[1, 6], [2, 6]]},
        }

    def snapshot(self, visible):
        self.node.publish_markers()
        for marker in self.node.marker_pub.publish.call_args.args[0].markers:
            if marker.action == Marker.DELETEALL:
                visible.clear()
            elif marker.action == Marker.DELETE:
                visible.pop((marker.ns, marker.id), None)
            else:
                visible[marker.ns, marker.id] = marker
        return visible

    def test_reset_removes_old_obstacles_trails_and_duplicate_labels(self):
        visible = self.snapshot({})
        self.assertEqual(sum(m.ns == 'dynamic_obstacles' for m in visible.values()), 2)
        self.node.dynamic_obstacles.clear()
        for robot in self.node.robots.values():
            robot['trail'] = [[robot['x'], robot['y']]]
        self.snapshot(visible)
        self.assertFalse(any(m.ns in {'dynamic_obstacles', 'robot_trails'} for m in visible.values()))
        self.assertEqual(sorted(m.text for m in visible.values() if m.ns == 'robot_labels'), ['R1', 'R2'])

    def test_obstacle_change_does_not_leave_labels_at_old_poses(self):
        visible = self.snapshot({})
        self.node.dynamic_obstacles.add((2, 2))
        self.node.robots['r1']['x'] = 3.0
        self.snapshot(visible)
        labels = [m for m in visible.values() if m.ns == 'robot_labels']
        self.assertEqual(len(labels), 2)
        self.assertEqual(next(m for m in labels if m.text == 'R1').pose.position.x, 3.0)


@unittest.skipUnless(ROS_AVAILABLE, 'ROS 2 libraries are optional; source Humble to run')
class TestPreciseReturn(unittest.TestCase):
    def setUp(self):
        self.node = AstraMissionNavigator.__new__(AstraMissionNavigator)
        self.node.dynamic_obstacles = set()
        self.node._publish_path = Mock()
        self.node.robots = {
            'r1': {'x': 3.0, 'y': 1.0, 'path': []},
            'r2': {'x': 1.0, 'y': 6.0, 'path': []},
        }

    def test_fractional_origin_is_exact_final_waypoint(self):
        for goal in ((1.50, 1.02), (1.51, 1.02), (1.0, 1.0), (3.1, 1.1)):
            with self.subTest(goal=goal):
                path = self.node._plan_robot('r1', goal)
                self.assertTrue(path)
                self.assertEqual(path[-1], goal)
                self.assertEqual(self.node._publish_path.call_args.args[1][-1], goal)

    def test_blocked_goal_remains_blocked(self):
        self.assertEqual(self.node._plan_robot('r1', (4.1, 1.0)), [])

    def test_status_preserves_fractional_path_endpoint(self):
        import json
        self.node.status_pub = Mock()
        self.node.status = 'Running'
        self.node.mission = {'mission': 'round_trip', 'zone': 'all'}
        self.node.replans = 0
        self.node.last_event = ''
        self.node.estop_latched = False
        self.node.active_robots = {'r1', 'r2'}
        for ns, robot in self.node.robots.items():
            robot.update(id=ns.upper(), ns=ns, odom_received=True, yaw=0.0,
                         distance_m=0.0, goal=(1.51, 1.02), origin=(1.51, 1.02),
                         path=[(2, 1), (1.51, 1.02)], trail=[], phase='returning',
                         status='Returning to origin', lidar_min=1.0, front_blocked=False)
        self.node.publish_status()
        payload = json.loads(self.node.status_pub.publish.call_args.args[0].data)
        self.assertEqual(payload['robots']['R1']['path'][-1], [1.51, 1.02])


@unittest.skipUnless(ROS_AVAILABLE, 'ROS 2 libraries are optional; source Humble to run')
class TestSafetyControls(unittest.TestCase):
    def setUp(self):
        self.node = AstraMissionNavigator.__new__(AstraMissionNavigator)
        self.node._stop_all = Mock()
        self.node._stop_robot = Mock()
        self.node._publish_path = Mock()
        self.node._log = Mock()
        self.node.estop_latched = False
        self.node.has_origin = True
        self.node.active_robots = {'r1', 'r2'}
        self.node.origin_robots = {'r1', 'r2'}
        self.node.status = 'Running'
        self.node.mission = {'mission': 'round_trip', 'zone': 'all'}
        self.node.dynamic_obstacles = set()
        self.node.spawned_names = []
        self.node.delete_cli = Mock()
        self.node.delete_cli.service_is_ready.return_value = False
        self.node.robots = {
            ns: dict(id=ns.upper(), ns=ns, x=2.4, y=y, origin=(1.4, y),
                     goal=(10.0, y), path=[(2, y), (3, y)], phase='outbound',
                     status='Moving', odom_received=True, blocked_since=None)
            for ns, y in (('r1', 1.0), ('r2', 6.0))
        }
    def command(self, kind, zone='all'):
        import json
        from std_msgs.msg import String
        self.node.on_mission_cmd(String(data=json.dumps({'mission': kind, 'zone': zone, 'summary': 'Test'})))
    def test_pause_replan_resume_retains_round_trip(self):
        goals = [r['goal'] for r in self.node.robots.values()]
        origins = [r['origin'] for r in self.node.robots.values()]
        self.command('pause')
        self.assertEqual(self.node.status, 'Paused')
        self.node._stop_all.assert_called()
        self.command('replan')
        self.assertEqual(self.node.status, 'Paused')
        self.command('resume')
        self.assertEqual(self.node.status, 'Running')
        self.assertEqual(self.node.mission['mission'], 'round_trip')
        self.assertEqual([r['goal'] for r in self.node.robots.values()], goals)
        self.assertEqual([r['origin'] for r in self.node.robots.values()], origins)
    def test_estop_stays_latched_until_explicit_new_mission(self):
        from std_msgs.msg import Bool
        self.node.on_estop(Bool(data=True))
        for kind in ('pause', 'resume', 'replan'):
            self.command(kind)
            self.assertEqual(self.node.status, 'Held')
            self.assertTrue(self.node.estop_latched)
        self.node.on_pause(Bool(data=False))
        self.node.control_loop()
        self.assertTrue(all(r['goal'] is None and not r['path'] for r in self.node.robots.values()))
        self.command('round_trip')
        self.assertFalse(self.node.estop_latched)
        self.assertEqual(self.node.status, 'Running')
    def test_return_origin_keeps_fractional_targets_and_reset_invalidates(self):
        origins = [r['origin'] for r in self.node.robots.values()]
        self.command('return_origin')
        self.assertEqual([r['goal'] for r in self.node.robots.values()], origins)
        self.assertEqual([r['origin'] for r in self.node.robots.values()], origins)
        self.assertTrue(all(r['phase'] == 'returning' and r['path'][-1] == r['origin'] for r in self.node.robots.values()))
        self.node.on_reset_cmd(None)
        self.command('return_origin')
        self.assertEqual(self.node.status, 'Ready')
        self.assertFalse(self.node.has_origin)
    def test_invalid_control_zone_leaves_running_mission_unchanged(self):
        for kind in ('pause', 'return_origin', 'resume', 'replan'):
            self.command(kind, 'north')
            self.assertEqual(self.node.status, 'Running')
            self.assertEqual(self.node.mission['mission'], 'round_trip')
    def test_single_robot_selection_and_reject_ambiguous_expansion(self):
        import json
        from std_msgs.msg import String
        for sel, active_ns, idle_ns in (('r1', 'r1', 'r2'), ('r2', 'r2', 'r1')):
            with self.subTest(sel=sel):
                payload = {
                    'mission': 'round_trip', 'zone': 'north',
                    'robot_count': 1, 'robot_selection': sel,
                    'selected_robots': [active_ns.upper()],
                    'return_to_origin': True, 'summary': 'Single robot test',
                }
                self.node.on_mission_cmd(String(data=json.dumps(payload)))
                self.assertEqual(self.node.status, 'Running')
                self.assertEqual(self.node.active_robots, {active_ns})
                self.assertIsNotNone(self.node.robots[active_ns]['goal'])
                self.assertIsNone(self.node.robots[idle_ns]['goal'])
                # Pause -> replan -> resume preserves single-robot selection.
                self.command('pause'); self.command('replan'); self.command('resume')
                self.assertIsNotNone(self.node.robots[active_ns]['goal'])
                self.assertIsNone(self.node.robots[idle_ns]['goal'])
                # Active return_origin returns ONLY the previously selected robot.
                self.node.on_mission_cmd(String(data=json.dumps({
                    'mission': 'return_origin', 'zone': 'all',
                    'robot_count': 0, 'robot_selection': 'active',
                    'return_to_origin': True, 'summary': 'Return active',
                })))
                self.assertIsNotNone(self.node.robots[active_ns]['goal'])
                self.assertIsNone(self.node.robots[idle_ns]['goal'])
        # Single-robot with zone='all' must be REJECTED, never expanded to both.
        before_active = set(self.node.active_robots)
        before_goals = {ns: r['goal'] for ns, r in self.node.robots.items()}
        bad = {
            'mission': 'round_trip', 'zone': 'all',
            'robot_count': 1, 'robot_selection': 'nearest',
            'return_to_origin': True, 'summary': 'Ambiguous',
        }
        self.node.on_mission_cmd(String(data=json.dumps(bad)))
        self.assertEqual(self.node.active_robots, before_active)
        self.assertEqual({ns: r['goal'] for ns, r in self.node.robots.items()}, before_goals)


if __name__ == '__main__':
    unittest.main()
