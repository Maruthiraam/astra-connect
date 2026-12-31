"""ROS-enabled visualization regressions; skipped on standalone CI hosts."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / 'ros2_ws/src/astra_connect_sim'))
try:
    from astra_connect_sim.mission_navigator import AstraMissionNavigator
    from astra_connect_sim.dashboard_bridge import DashboardBridge
    from visualization_msgs.msg import Marker
except ImportError:
    ROS_AVAILABLE = False
else:
    ROS_AVAILABLE = True


@unittest.skipUnless(ROS_AVAILABLE, 'ROS 2 libraries are optional; source Humble to run')
class TestDashboardBridge(unittest.TestCase):
    def test_heartbeat_preserves_selected_robots_after_completion(self):
        import json
        from std_msgs.msg import String
        node = DashboardBridge.__new__(DashboardBridge)
        node._post = Mock()
        node.get_logger = Mock()
        for status, active in (('Running', ['R1']), ('Completed', ['R1']),
                               ('Completed', ['R2']), ('Paused', ['R1', 'R2']),
                               ('Ready', []), ('Held', [])):
            with self.subTest(status=status, active=active):
                node.on_ros_status(String(data=json.dumps({
                    'status': status, 'active_robots': active,
                    'robots': {}, 'dynamic_obstacles': [],
                })))
                route, payload = node._post.call_args.args
                self.assertEqual(route, '/api/ros/heartbeat')
                self.assertEqual(payload['active_robots'], active)
                self.assertEqual(payload['status'], status)
        node.on_ros_status(String(data='{}'))
        self.assertEqual(node._post.call_args.args[1]['active_robots'], [])

    def test_watchdog_heartbeat_requires_successful_dashboard_poll(self):
        node = DashboardBridge.__new__(DashboardBridge)
        node.heartbeat_pub = Mock()
        node._get = Mock()
        for response in (None, {}, [], {'commands': None}, {'commands': 'invalid'}):
            node._get.return_value = response
            node.poll_commands()
        node.heartbeat_pub.publish.assert_not_called()
        node._get.side_effect = OSError('dashboard offline')
        node.poll_commands()
        node.heartbeat_pub.publish.assert_not_called()
        node._get.side_effect = None
        node._get.return_value = {'commands': []}
        node.poll_commands()
        node.heartbeat_pub.publish.assert_called_once()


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

    def test_peer_detour_avoids_peer_cell_and_skips_start_cell(self):
        self.node.robots['r1'].update(x=10.0, y=3.42)
        self.node.robots['r2'].update(x=10.0, y=3.76)
        path = self.node._peer_detour('r1', (10.0, 6.0), (10, 4))
        self.assertTrue(path)
        self.assertEqual(path[-1], (10.0, 6.0))
        cells = {(round(float(x)), round(float(y))) for x, y in path}
        self.assertNotIn((10, 4), cells)
        self.assertNotEqual(cells, set())
        for x, y in path:
            self.assertNotEqual((round(float(x)), round(float(y))), (10, 3))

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
    def test_idle_peer_yields_destination_occupied_by_sequential_task(self):
        self.node._blocks = lambda: set()
        self.node._plan_robot = Mock(return_value=[(10.0, 5.0), (11.0, 6.0)])
        self.node.robots['r1'].update(x=10.0, y=2.0, goal=(10.0, 6.0), phase='outbound')
        self.node.robots['r2'].update(x=10.0, y=6.0, goal=None, phase='idle', paused=False)
        target = self.node._yield_idle_peer('r1', (10.0, 6.0), [(10, 5), (10, 6)])
        self.assertIsNotNone(target)
        self.assertIn(target, ((9.0, 6.0), (11.0, 6.0), (10.0, 5.0), (10.0, 7.0)))
        self.assertEqual(self.node.robots['r2']['goal'], target)
        self.assertEqual(self.node.robots['r2']['status'], 'Yielding destination')
        self.assertIn('r2', self.node.active_robots)

    def test_explicit_hold_task_excludes_robot_from_yield_motion(self):
        self.node.pending_tasks = [{'task_id': 'hold-r2', 'robot_id': 'R2', 'action': 'hold'}]
        self.node.completed_task_ids = set()
        self.node._dispatch_ready_tasks()
        self.assertNotIn('r2', self.node.active_robots)
        self.assertIsNone(self.node.robots['r2']['goal'])
        self.assertIn('hold-r2', self.node.completed_task_ids)
        self.assertIsNone(self.node._yield_idle_peer('r1', (2.4, 6.0), [(2, 6)]))

    def test_unselected_idle_peer_never_yields(self):
        self.node.active_robots = {'r1'}
        self.node._plan_robot = Mock()
        self.node.robots['r1'].update(x=10.0, y=4.0, goal=(10.0, 6.0))
        self.node.robots['r2'].update(x=10.0, y=6.0, goal=None, phase='idle')
        self.assertIsNone(self.node._yield_idle_peer('r1', (10.0, 6.0), [(10, 5), (10, 6)]))
        self.node._plan_robot.assert_not_called()
        self.assertIsNone(self.node.robots['r2']['goal'])
        self.assertEqual(self.node.active_robots, {'r1'})

    def test_lidar_wait_replans_after_deadline_and_clear_scan_releases_timer(self):
        self.node.cmd_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node.replans = 0
        self.node._replan_all = Mock()
        self.node.robots['r2'].update(goal=None, phase='idle')
        robot = self.node.robots['r1']
        robot.update(yaw=0.0, front_blocked=True, front_min=0.2, replan_attempts=0)
        with patch('astra_connect_sim.mission_navigator.time.monotonic', return_value=100.5):
            self.node.control_loop()
        self.assertEqual(robot['blocked_since'], 100.5)
        with patch('astra_connect_sim.mission_navigator.time.monotonic', return_value=102.2):
            self.node.control_loop()
        self.assertIn((3, 1), self.node.dynamic_obstacles)
        self.assertEqual(robot['replan_attempts'], 1)
        self.node._replan_all.assert_called_once()
        self.node.cmd_pubs['r1'].publish.assert_not_called()
        robot['front_blocked'] = False
        self.node.control_loop()
        self.assertIsNone(robot['blocked_since'])
        self.node.cmd_pubs['r1'].publish.assert_called_once()

    def test_persistent_known_lidar_obstacle_has_bounded_retries(self):
        self.node.require_dashboard_heartbeat = False
        self.node.cmd_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node.replans = 0
        self.node._replan_all = Mock()
        self.node._mark_failed = Mock()
        self.node.robots['r2'].update(goal=None, phase='idle')
        robot = self.node.robots['r1']
        robot.update(yaw=0.0, front_blocked=True, front_min=0.2, replan_attempts=0)
        self.node.dynamic_obstacles.add((3, 1))
        for now in range(100, 113, 2):
            with patch('astra_connect_sim.mission_navigator.time.monotonic', return_value=float(now)):
                self.node.control_loop()
        self.assertEqual(robot['replan_attempts'], 5)
        self.assertEqual(self.node._replan_all.call_count, 5)
        self.node._mark_failed.assert_called_once_with('r1', 'reached max replan attempts (5)')
        self.node.cmd_pubs['r1'].publish.assert_not_called()

    def test_failed_proactive_peer_detour_stops_without_indexing_empty_path(self):
        self.node.cmd_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node.robots['r1'].update(x=10.0, y=3.0, goal=(10.0, 6.0),
                                    path=[(10, 4), (10, 6)], yaw=1.57, front_blocked=False)
        self.node.robots['r2'].update(x=10.0, y=4.0, goal=None, phase='idle')
        self.node.active_robots = {'r1'}
        def no_detour(ns, goal, peer_cell):
            self.node.robots[ns]['path'] = []
            return []
        self.node._peer_detour = Mock(side_effect=no_detour)
        self.node.control_loop()
        self.node._stop_robot.assert_any_call('r1')
        self.node.cmd_pubs['r1'].publish.assert_not_called()
        self.assertEqual(self.node.robots['r1']['status'], 'Yielding to peer robot')
        self.assertIsNone(self.node.robots['r2']['goal'])

    def test_destination_swap_cooperative_yield_preserves_paths_and_avoids_collision(self):
        """Two robots swapping destinations yield safely; no empty path is indexed and neither collides."""
        self.node.cmd_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node._replan_all = Mock()
        self.node._blocks = lambda: set()
        # Neither robot has a clear detour around the other during a head-on swap.
        self.node._peer_detour = Mock(return_value=[])
        self.node.active_robots = {'r1', 'r2'}
        self.node.status = 'Running'
        self.node.estop_latched = False
        self.node.dashboard_fault_latched = False
        self.node.require_dashboard_heartbeat = False
        self.node.robots['r1'].update(x=3.0, y=3.0, goal=(6.0, 3.0),
                                      path=[(4, 3), (5, 3), (6, 3)],
                                      yaw=0.0, front_blocked=False, phase='outbound',
                                      odom_received=True, stalled=False)
        self.node.robots['r2'].update(x=4.0, y=3.0, goal=(2.0, 3.0),
                                      path=[(3, 3), (2, 3)],
                                      yaw=3.14, front_blocked=False, phase='outbound',
                                      odom_received=True, stalled=False)
        r1_path_before = list(self.node.robots['r1']['path'])
        r2_path_before = list(self.node.robots['r2']['path'])
        with patch('astra_connect_sim.mission_navigator.time.monotonic', return_value=50.0):
            self.node.control_loop()
        # Head-on swap: both yield instead of driving into each other; no motion published.
        self.node.cmd_pubs['r1'].publish.assert_not_called()
        self.node.cmd_pubs['r2'].publish.assert_not_called()
        # No empty path is ever indexed as an active path during the failed detour.
        self.assertEqual(self.node.robots['r1']['path'], r1_path_before)
        self.assertEqual(self.node.robots['r2']['path'], r2_path_before)
        self.assertTrue(all(self.node.robots[ns]['path'] for ns in ('r1', 'r2')))
        self.assertIn(self.node.robots['r1']['status'], ('Yielding to peer robot', 'Yielding to R1'))
        self.assertIn(self.node.robots['r2']['status'], ('Yielding to peer robot', 'Yielding to R1'))
        # Robots never occupy the same cell: neither advanced into the other's cell.
        self.assertNotEqual((self.node.robots['r1']['x'], self.node.robots['r1']['y']),
                            (self.node.robots['r2']['x'], self.node.robots['r2']['y']))

    def test_finished_yield_peer_does_not_yield_repeatedly(self):
        self.node._blocks = lambda: set()
        self.node._plan_robot = Mock(return_value=[(9.0, 5.0), (9.0, 6.0)])
        self.node.robots['r1'].update(x=10.0, y=4.0, goal=(10.0, 6.0), phase='outbound')
        self.node.robots['r2'].update(x=9.2, y=6.0, goal=None, phase='done', paused=False)
        self.assertIsNone(self.node._yield_idle_peer('r1', (10.0, 6.0), [(10, 5), (10, 6)]))

    def test_scan_callback_does_not_clear_no_path_blocked_since(self):
        from sensor_msgs.msg import LaserScan
        msg = LaserScan()
        msg.angle_min = -3.14159
        msg.angle_max = 3.14159
        msg.angle_increment = 0.1
        msg.range_min = 0.1
        msg.range_max = 10.0
        msg.ranges = [5.0] * 63
        self.node.robots['r1']['blocked_since'] = 123.45
        self.node.on_scan('r1', msg)
        self.assertEqual(self.node.robots['r1']['blocked_since'], 123.45)
        self.assertFalse(self.node.robots['r1']['front_blocked'])

    def test_conditional_recovery_runs_from_blocked_and_completes(self):
        import json, time
        from std_msgs.msg import String
        self.node.require_dashboard_heartbeat = False
        self.node.conditional_tasks = []
        self.node.pending_tasks = []
        self.node.completed_task_ids = set()
        self.node.conditional_recovery_used = False
        self.node.estop_latched = False
        self.node.dashboard_fault_latched = False
        self.node.cmd_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node.path_pubs = {ns: Mock() for ns in ('r1', 'r2')}
        self.node._blocks = lambda: set()
        self.node._plan_robot = Mock(return_value=[])
        self.node.robots['r1'].update(goal=(10.0, 1.0), phase='outbound', stalled=False, paused=False,
                                      active_task_id='primary', front_blocked=False, path=[])
        self.node.robots['r2'].update(goal=None, phase='idle', stalled=False, paused=False,
                                      active_task_id=None, front_blocked=False, path=[])
        self.node.conditional_tasks = [{
            'task_id': 'failover', 'robot_id': 'R2', 'action': 'navigate',
            'target': [10.0, 1.0], 'condition': 'if_r1_blocked', 'depends_on': [],
        }]
        self.node.status = 'Running'
        self.node.robots['r1']['blocked_since'] = time.monotonic() - 3.0
        self.node.control_loop()
        self.assertTrue(self.node.robots['r1']['stalled'])
        self.assertEqual(self.node.robots['r1']['phase'], 'failed')
        self.assertEqual(self.node.robots['r2']['goal'], (10.0, 1.0))
        self.assertEqual(self.node.status, 'Running')
        self.assertTrue(self.node.conditional_recovery_used)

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


@unittest.skipUnless(ROS_AVAILABLE, 'ROS 2 libraries are optional; source Humble to run')
class TestDashboardWatchdog(TestSafetyControls):
    def setUp(self):
        super().setUp()
        self.node.require_dashboard_heartbeat = True
        self.node.dashboard_timeout_s = 3.0
        self.node.last_dashboard_heartbeat = 100.0
        self.node.dashboard_fault_latched = False
        self.clock = patch('astra_connect_sim.mission_navigator.time.monotonic', return_value=100.5)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_stale_dashboard_clears_goals_and_holds_without_auto_resume(self):
        from std_msgs.msg import Bool, Empty
        self.now.return_value = 103.0
        self.assertFalse(self.node.check_dashboard_watchdog())
        self.assertTrue(self.node.dashboard_fault_latched)
        self.assertEqual(self.node.status, 'Held')
        self.assertFalse(self.node.active_robots)
        self.assertTrue(all(r['goal'] is None and r['path'] == [] for r in self.node.robots.values()))
        self.node._stop_all.assert_called()
        self.node.on_dashboard_heartbeat(Empty())
        self.assertTrue(self.node._dashboard_connected())
        self.assertEqual(self.node.status, 'Held')
        for kind in ('resume', 'replan'):
            self.command(kind)
            self.assertEqual(self.node.status, 'Held')
        self.node.on_pause(Bool(data=False))
        self.assertEqual(self.node.status, 'Held')
        self.command('round_trip')
        self.assertEqual(self.node.status, 'Running')
        self.assertFalse(self.node.dashboard_fault_latched)
        self.assertTrue(all(r['goal'] is not None for r in self.node.robots.values()))

    def test_late_heartbeat_cannot_hide_expired_lease(self):
        from std_msgs.msg import Empty
        self.now.return_value = 104.0
        self.node.on_dashboard_heartbeat(Empty())
        self.assertTrue(self.node._dashboard_connected())
        self.assertTrue(self.node.dashboard_fault_latched)
        self.assertEqual(self.node.status, 'Held')

    def test_new_mission_and_resume_require_current_dashboard_contact(self):
        from std_msgs.msg import Bool
        self.node.last_dashboard_heartbeat = None
        self.command('round_trip')
        self.assertEqual(self.node.status, 'Held')
        self.node.on_reset_cmd(None)
        self.command('round_trip')
        self.assertEqual(self.node.status, 'Ready')
        self.node.on_pause(Bool(data=False))
        self.assertEqual(self.node.status, 'Ready')
        self.assertTrue(all(r['goal'] is None for r in self.node.robots.values()))

    def test_intentional_direct_ros_mode_does_not_require_dashboard(self):
        self.node.require_dashboard_heartbeat = False
        self.node.last_dashboard_heartbeat = None
        self.assertTrue(self.node.check_dashboard_watchdog())
        self.command('round_trip')
        self.assertEqual(self.node.status, 'Running')

    def test_paused_mission_is_invalidated_on_disconnect(self):
        self.command('pause')
        self.now.return_value = 104.0
        self.node.check_dashboard_watchdog()
        self.assertEqual(self.node.status, 'Held')
        self.assertTrue(self.node.dashboard_fault_latched)
        self.assertTrue(all(r['goal'] is None for r in self.node.robots.values()))

    def test_watchdog_timer_uses_steady_clock_not_simulation_clock(self):
        import inspect
        from rclpy.clock import Clock, ClockType
        clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.assertEqual(clock.clock_type, ClockType.STEADY_TIME)
        source = inspect.getsource(AstraMissionNavigator.__init__)
        self.assertIn('Clock(clock_type=ClockType.STEADY_TIME)', source)
        self.assertIn('self.check_dashboard_watchdog, clock=self.watchdog_clock', source)


if __name__ == '__main__':
    unittest.main()
