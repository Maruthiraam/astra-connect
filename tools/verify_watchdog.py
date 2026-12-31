#!/usr/bin/env python3
"""Opt-in live Gazebo watchdog evidence; local offline presets only, no Sarvam.

Source ROS/workspace and set ROS_DOMAIN_ID/GAZEBO_MASTER_URI. Requires exclusive
simulator control and an explicit bridge PID. SIGSTOP/SIGCONT only that verified
bridge; never kills/restarts processes. Finally unpauses, continues and resets.
"""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time
import urllib.error

import rclpy
from geometry_msgs.msg import Twist
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from std_srvs.srv import Empty

from verify_ros import Verification


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class WatchdogVerification(Verification):
    def __init__(self, args, report):
        super().__init__(args.port)
        self.args, self.report = args, report
        self.fleet = None
        self.commands = {ns: [] for ns in ('r1', 'r2')}
        self.clock_samples = []
        self.stopped_bridge = False
        self.paused_world = False
        self.bridge_start = self.bridge_identity()
        self.create_subscription(String, '/astra_connect/fleet_status',
                                 self.fleet_callback, 10)
        self.create_subscription(Clock, '/clock', self.clock_callback, qos_profile_sensor_data)
        for ns in self.commands:
            self.create_subscription(Twist, f'/{ns}/cmd_vel',
                                     lambda m, n=ns: self.command(n, m), 10)
        self.pause_client = self.create_client(Empty, '/pause_physics')
        self.unpause_client = self.create_client(Empty, '/unpause_physics')

    def bridge_identity(self):
        proc = Path(f'/proc/{self.args.bridge_pid}')
        argv = proc.joinpath('cmdline').read_bytes().split(b'\0')
        expected = str(Path(__file__).resolve().parents[1] /
                       'ros2_ws/install/astra_connect_sim/lib/astra_connect_sim/dashboard_bridge').encode()
        assert expected in argv, 'PID is not this workspace dashboard bridge'
        index = argv.index(b'--params-file')
        params = Path(argv[index + 1].decode()).read_text()
        assert f'dashboard_port: {self.args.port}' in params, 'Bridge port mismatch'
        return proc.joinpath('stat').read_text().split(') ', 1)[1].split()[19]

    def bridge_signal(self, sig):
        assert self.bridge_identity() == self.bridge_start, 'Bridge PID reused'
        os.kill(self.args.bridge_pid, sig)
        self.stopped_bridge = sig == signal.SIGSTOP

    def fleet_callback(self, msg):
        self.fleet = json.loads(msg.data)

    def clock_callback(self, msg):
        self.clock_samples.append((time.monotonic(), msg.clock.sec + msg.clock.nanosec / 1e9))

    def command(self, ns, msg):
        values = [msg.linear.x, msg.linear.y, msg.linear.z,
                  msg.angular.x, msg.angular.y, msg.angular.z]
        self.commands[ns].append((time.monotonic(), values))

    def state(self):
        st = self.request('state')
        assert st['authoritative_source'] == 'ros2_gazebo', 'Gazebo heartbeat unavailable'
        assert all(st['ros']['robots'][rid]['odom_received'] for rid in ('R1', 'R2'))
        return st

    def pose(self, ns):
        p = self.messages[f'/{ns}/odom'].pose.pose.position
        return [p.x, p.y]

    def approve(self, text, expected='Running'):
        self.state()
        plan = self.request('plan', {'text': text, 'lang': 'en-IN', 'source': 'offline_presets'})
        assert plan['source'] == 'offline_presets'
        self.report['commands'].append({'text': text, 'source': plan['source'],
                                        'mission': plan['mission'], 'assignment': plan.get('assignment')})
        self.request('approve', {'id': plan['id']})
        self.wait_status(expected)
        return plan

    def physics(self, paused):
        client = self.pause_client if paused else self.unpause_client
        assert client.wait_for_service(timeout_sec=3), 'Gazebo physics service missing'
        future = client.call_async(Empty.Request())
        deadline = time.monotonic() + 5
        while not future.done() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
        assert future.done() and future.exception() is None, 'Gazebo physics call failed'
        self.paused_world = paused

    def stationary(self, seconds=2, cleared=False):
        self.spin_for(0.7)
        start = time.monotonic()
        poses = {ns: self.pose(ns) for ns in self.commands}
        maximum = {ns: 0.0 for ns in self.commands}
        while time.monotonic() - start < seconds:
            self.spin_for(0.1)
            for ns in poses:
                maximum[ns] = max(maximum[ns], distance(poses[ns], self.pose(ns)))
        counts = {}
        for ns, samples in self.commands.items():
            fresh = [v for t, v in samples if t >= start]
            assert len(fresh) >= 5, f'No fresh cmd_vel for {ns}'
            assert all(max(map(abs, v)) < 1e-9 for v in fresh), f'Nonzero cmd_vel for {ns}'
            assert maximum[ns] < 0.03, f'Odom drift for {ns}: {maximum[ns]}'
            counts[ns] = len(fresh)
        if cleared:
            assert all(r['goal'] is None and not r['path'] for r in self.fleet['robots'].values())
            assert all(not self.messages[f'/{ns}/planned_path'].poses for ns in poses)
        return {'seconds': seconds, 'all_six_cmd_vel_components_zero': True,
                'fresh_cmd_vel_samples': counts, 'maximum_odom_drift_m': maximum,
                'goals_and_paths_cleared': cleared}

    def consistency(self):
        self.spin_for(0.5)
        st = self.state()
        result = {}
        for ns in self.commands:
            raw = subprocess.check_output(['gz', 'model', '-m', ns, '-p'],
                                          text=True, timeout=15)
            pose = list(map(float, raw.strip().split()))
            assert len(pose) == 6
            dash = st['ros']['robots'][ns.upper()]
            odom = self.pose(ns)
            errors = [distance(pose, odom), distance(pose, [dash['x'], dash['y']])]
            result[ns] = {'gazebo_world_pose': pose, 'odom_pose': odom,
                          'dashboard_pose': [dash['x'], dash['y']],
                          'world_odom_error_m': errors[0], 'world_dashboard_error_m': errors[1]}
            assert max(errors) < 0.03, result[ns]
        return result

    def round_trip(self):
        self.request('reset', {})
        self.wait_status('Ready')
        self.spin_for(0.5)
        origins = {ns: self.pose(ns) for ns in self.commands}
        self.approve('Send one robot to the north zone and return.')
        self.spin_for(0.3)
        active = self.fleet['active_robots']
        assert len(active) == 1, active
        selected = active[0].lower()
        idle = 'r2' if selected == 'r1' else 'r1'
        row = {'selected_robot': selected, 'origin_odom': origins[selected],
               'inactive_robot': idle, 'maximum_inactive_drift_m': 0.0}
        self.report['round_trip'] = row
        start = time.monotonic()
        traveled = 0.0
        last = self.pose(selected)
        target_seen = False
        while time.monotonic() - start < 240:
            self.spin_for(0.1)
            st = self.state()
            pose = self.pose(selected)
            traveled += distance(pose, last)
            last = pose
            row['maximum_inactive_drift_m'] = max(row['maximum_inactive_drift_m'],
                                                  distance(origins[idle], self.pose(idle)))
            robot = self.fleet['robots'][selected.upper()]
            if robot['phase'] == 'returning' and not target_seen:
                error = distance(pose, [10, 1])
                row['destination_odom'] = pose
                row['destination_error_m'] = error
                assert error <= 0.35, row
                target_seen = True
            if st['status'] == 'Completed':
                break
            assert st['status'] == 'Running', st['status']
        assert st['status'] == 'Completed' and target_seen, 'Round trip incomplete'
        row.update(elapsed_s=time.monotonic() - start, measured_odom_distance_m=traveled,
                   final_odom=self.pose(selected), return_error_m=distance(self.pose(selected), origins[selected]))
        assert row['return_error_m'] <= 0.30 and traveled > 10
        assert row['maximum_inactive_drift_m'] < 0.03
        row['stationary_after_completion'] = self.stationary()
        row['world_dashboard_agreement'] = self.consistency()

    def pause_estop(self):
        self.approve('Survey the northern and southern zones.')
        self.spin_for(2)
        self.approve('Pause the mission.', 'Paused')
        self.report['pause'] = self.stationary()
        self.approve('Resume the paused mission.')
        self.spin_for(1)
        assert any(max(map(abs, rows[-1][1])) > 0.01 for rows in self.commands.values())
        self.request('estop', {})
        self.wait_status('Held')
        self.request('resume', {})
        self.request('replan', {})
        self.report['estop'] = self.stationary(cleared=True)
        assert self.state()['status'] == 'Held'
        assert all(r['status'] == 'Emergency stop' for r in self.fleet['robots'].values())
        self.request('reset', {})
        self.wait_status('Ready')

    def watchdog(self, paused_clock=False):
        key = 'paused_clock_watchdog' if paused_clock else 'watchdog'
        row = {'paused_clock': paused_clock, 'bridge_pid': self.args.bridge_pid}
        self.report[key] = row
        self.approve('Survey the northern and southern zones.')
        self.spin_for(1.5)
        assert any(max(map(abs, rows[-1][1])) > 0.01 for rows in self.commands.values())
        if paused_clock:
            self.physics(True)
            self.spin_for(0.3)
        stop_time = time.monotonic()
        assert self.clock_samples, 'No /clock samples; cannot verify watchdog clock behavior'
        clock_before = self.clock_samples[-1][1]
        self.bridge_signal(signal.SIGSTOP)
        self.spin_for(4.5)
        # Read the server while disconnected: this must latch dashboard safety.
        disconnected = self.request('state')
        row['disconnected_dashboard'] = {
            'status': disconnected['status'], 'source': disconnected['authoritative_source'],
            'connected': disconnected['ros']['connected'],
            'safety_latched': disconnected['ros']['safety_latched']}
        assert not disconnected['ros']['connected'] and disconnected['ros']['safety_latched']
        zero_times = {}
        for ns, samples in self.commands.items():
            fresh = [(t, v) for t, v in samples if t >= stop_time + 3.3]
            assert len(fresh) >= 5 and all(max(map(abs, v)) < 1e-9 for _, v in fresh)
            zeros = [t for t, v in samples if t >= stop_time + 0.1 and max(map(abs, v)) < 1e-9]
            zero_times[ns] = min(zeros) - stop_time
        row['fresh_zero_cmd_vel_after_deadline'] = True
        row['first_zero_after_stop_s'] = zero_times
        row['clock_before_stop_s'] = clock_before
        row['clock_after_deadline_s'] = self.clock_samples[-1][1]
        if paused_clock:
            assert abs(self.clock_samples[-1][1] - clock_before) < 0.001
            self.physics(False)
            self.spin_for(0.5)
        assert self.fleet['status'] == 'Held', self.fleet['status']
        assert all(r['status'] == 'Dashboard connection lost' for r in self.fleet['robots'].values())
        row['raw_ros_fault_status'] = self.fleet['status']
        row['raw_ros_robot_statuses'] = {rid: r['status'] for rid, r in self.fleet['robots'].items()}
        row['disconnected_stop'] = self.stationary(cleared=True)
        self.bridge_signal(signal.SIGCONT)
        self.spin_for(1.5)
        st = self.state()
        assert st['ros']['connected'] and st['ros']['safety_latched'] and st['status'] == 'Blocked'
        row['reconnected_dashboard_status'] = st['status']
        row['reconnect_rejections'] = {}
        for route, data in [('resume', {}), ('replan', {}),
                            ('plan', {'text': 'Survey the northern and southern zones.',
                                      'lang': 'en-IN', 'source': 'offline_presets'})]:
            try:
                self.request(route, data)
            except urllib.error.HTTPError as exc:
                row['reconnect_rejections'][route] = exc.code
                assert exc.code == 400
                exc.close()
            else:
                raise AssertionError(f'{route} accepted before Reset')
        row['late_reconnect_stop'] = self.stationary(cleared=True)
        self.request('reset', {})
        self.wait_status('Ready')
        assert not self.state()['ros']['safety_latched']
        row['reset_cleared_latch'] = True

    def restore(self):
        if self.stopped_bridge:
            self.bridge_signal(signal.SIGCONT)
        if self.paused_world:
            self.physics(False)
        self.spin_for(1.5)
        self.request('reset', {})
        self.wait_status('Ready')
        result = self.stationary(cleared=True)
        state = self.state()
        assert not state['ros']['safety_latched']
        result['dashboard_status'] = state['status']
        result['bridge_resumed'] = not self.stopped_bridge
        result['world_unpaused'] = not self.paused_world
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--bridge-pid', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-simulated-motion', action='store_true', required=True)
    parser.add_argument('--paused-clock', action='store_true')
    parser.add_argument('--retry-watchdog', action='store_true',
                        help='Retain complete previous evidence and retry only watchdog stages')
    args = parser.parse_args()
    previous = None
    if args.retry_watchdog:
        previous = json.loads(args.output.read_text())
    else:
        assert not args.output.exists(), 'Refusing to overwrite previous evidence'
    assert os.environ.get('ROS_DOMAIN_ID') == '66', 'Expected explicitly owned ROS domain66'
    assert os.environ.get('GAZEBO_MASTER_URI') == 'http://127.0.0.1:11366'
    report = {'passed': False, 'planning_source': 'offline_presets',
              'sarvam_paid_calls': 0, 'ros_domain_id': 66, 'dashboard_port': args.port,
              'gazebo_master_uri': os.environ['GAZEBO_MASTER_URI'],
              'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'commands': [], 'failures': [],
              'assumptions': ['Exclusive simulated-robot control was granted by parent.',
                              'Local dashboard HTTP is allowed; no external APIs are called.',
                              'Ready means stopped at current measured pose, not teleported to base.']}
    if previous is not None:
        report['prior_attempt'] = previous
        report['retry_reason'] = 'Harness /clock subscriber QoS corrected to best-effort; prior failures retained.'
        report['checks_retained_from_prior_attempt'] = ['round_trip', 'pause', 'estop']
        for key in report['checks_retained_from_prior_attempt']:
            report[key] = previous[key]
    node = None
    rclpy.init(args=['--ros-args', '--disable-external-lib-logs'])
    try:
        node = WatchdogVerification(args, report)
        node.spin_for(3)
        initial = node.state()
        report['initial_status'] = initial['status']
        report['dashboard_demo_mode'] = initial['demo']
        report['initial_world_dashboard_agreement'] = node.consistency()
        stages = [('selected_robot_round_trip', node.round_trip),
                  ('pause_and_estop', node.pause_estop),
                  ('watchdog', node.watchdog)]
        if args.retry_watchdog:
            stages = [('watchdog', node.watchdog)]
        if args.paused_clock:
            stages.append(('paused_clock_watchdog', lambda: node.watchdog(True)))
        for name, operation in stages:
            print(f'START {name}', flush=True)
            try:
                operation()
                print(f'PASS {name}', flush=True)
            except Exception as exc:
                report['failures'].append({'stage': name, 'error': f'{type(exc).__name__}: {exc}'})
                print(f'FAIL {name}: {type(exc).__name__}: {exc}', flush=True)
                report.setdefault('recovery_after_failures', []).append(node.restore())
        report['passed'] = not report['failures']
    except BaseException as exc:
        report['failures'].append({'stage': 'setup_or_run', 'error': f'{type(exc).__name__}: {exc}'})
    finally:
        if node is not None:
            try:
                report['final_restoration'] = node.restore()
                report['final_world_dashboard_agreement'] = node.consistency()
            except Exception as exc:
                report['failures'].append({'stage': 'final_restoration', 'error': f'{type(exc).__name__}: {exc}'})
            node.destroy_node()
        rclpy.shutdown()
        report['passed'] = report['passed'] and not report['failures']
        report['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        with args.output.open('w' if args.retry_watchdog else 'x') as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write('\n')
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
