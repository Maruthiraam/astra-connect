#!/usr/bin/env python3
"""Additional live-only checks; first mission is approved in the browser.

Run after verify_ros.py, with the same ROS_DOMAIN_ID and GAZEBO_MASTER_URI.
No Sarvam calls: requires dashboard demo mode. Outputs exclusive-create evidence.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import time

import rclpy
from geometry_msgs.msg import Twist
from visualization_msgs.msg import Marker

from verify_ros import Verification


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Checklist(Verification):
    def __init__(self, port, output):
        super().__init__(port)
        self.trace = (output / 'telemetry.jsonl').open('x')
        self.path_endpoints = {}
        self.command_counts = {ns: 0 for ns in ('r1', 'r2')}
        for ns in self.command_counts:
            self.create_subscription(Twist, f'/{ns}/cmd_vel',
                                     lambda m, n=ns: self.command(n, m), 10)

    def command(self, ns, msg):
        self.messages[f'/{ns}/cmd_vel'] = msg
        self.command_counts[ns] += 1

    def receive(self, topic, msg):
        super().receive(topic, msg)
        if topic.endswith('/planned_path') and msg.poses:
            p = msg.poses[-1].pose.position
            self.path_endpoints[topic.split('/')[1]] = [p.x, p.y]

    def sample(self):
        self.spin_for(0.2)
        st = self.state()
        self.trace.write(json.dumps({'wall_time': time.time(), 'status': st['status'],
                                    'ros': st['ros']}) + '\n')
        self.trace.flush()
        return st

    def stopped(self, expected, seconds=5):
        self.spin_for(0.6)
        first = self.state()['ros']['robots']
        maxima = {rid: {'drift_m': 0.0, 'yaw_change_rad': 0.0} for rid in first}
        counts = dict(self.command_counts)
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            st = self.sample()
            assert st['status'] == expected, st['status']
            for rid, robot in st['ros']['robots'].items():
                base = first[rid]
                delta = robot['yaw'] - base['yaw']
                row = maxima[rid]
                row['drift_m'] = max(row['drift_m'], distance(
                    (robot['x'], robot['y']), (base['x'], base['y'])))
                row['yaw_change_rad'] = max(row['yaw_change_rad'],
                                           abs(math.atan2(math.sin(delta), math.cos(delta))))
                cmd = self.messages[f'/{rid.lower()}/cmd_vel']
                assert abs(cmd.linear.x) < 1e-9 and abs(cmd.angular.z) < 1e-9
        for rid, row in maxima.items():
            assert row['drift_m'] < 0.03 and row['yaw_change_rad'] < 0.03, row
            assert self.command_counts[rid.lower()] > counts[rid.lower()] + 5
        return {'seconds': seconds, 'zero_cmd_vel': True, 'robots': maxima}

    def consistency(self):
        self.spin_for(1.2)
        st = self.state()
        markers = self.messages['/astra_connect/zones'].markers
        assert markers[0].action == Marker.DELETEALL
        active = [m for m in markers if m.action == Marker.ADD]
        keys = [(m.ns, m.id) for m in active]
        assert len(set(keys)) == len(keys)
        namespaces = sorted({m.ns for m in active})
        assert {'bases', 'zones', 'walls', 'labels', 'robot_labels'} <= set(namespaces)
        result = {'marker_namespaces': namespaces, 'marker_keys_unique': True, 'robots': {}}
        for ns in ('r1', 'r2'):
            rr = st['ros']['robots'][ns.upper()]
            raw = subprocess.check_output(['gz', 'model', '-m', ns, '-p'],
                                          text=True, timeout=15)
            pose = list(map(float, raw.strip().split()))
            assert len(pose) == 6
            odom = self.messages[f'/{ns}/odom'].pose.pose.position
            world_error = distance(pose, (odom.x, odom.y))
            dash_error = distance(pose, (rr['x'], rr['y']))
            labels = [m for m in active if m.ns == 'robot_labels' and m.text == ns.upper()]
            assert len(labels) == 1
            marker_error = distance(pose, (labels[0].pose.position.x, labels[0].pose.position.y))
            assert max(world_error, dash_error, marker_error) < 0.03
            result['robots'][ns] = {'gazebo_world_pose': pose, 'dashboard_pose': [rr['x'], rr['y']],
                                    'world_odom_error_m': world_error,
                                    'world_dashboard_error_m': dash_error,
                                    'world_marker_error_m': marker_error}
        return result

    def round_trip(self, browser=False):
        self.path_endpoints.clear()
        if browser:
            print('WAITING_FOR_BROWSER_APPROVAL', flush=True)
            self.wait_status('Running', seconds=180)
        else:
            self.approve('Send both robots to their assigned destinations and return.')
        start = time.monotonic()
        destinations, origins, simultaneous = {}, {}, 0
        min_separation = float('inf')
        while time.monotonic() - start < 240:
            st = self.sample()
            robots = st['ros']['robots']
            min_separation = min(min_separation, distance(
                (robots['R1']['x'], robots['R1']['y']), (robots['R2']['x'], robots['R2']['y'])))
            if all(abs(self.messages.get(f'/{ns}/cmd_vel', Twist()).linear.x) > 0.01
                   for ns in ('r1', 'r2')):
                simultaneous += 1
            for rid, robot in robots.items():
                if robot['phase'] == 'returning' and rid not in destinations:
                    target = (10, 1 if rid == 'R1' else 6)
                    error = distance((robot['x'], robot['y']), target)
                    assert error < 0.35, (rid, error)
                    destinations[rid] = {'pose': [robot['x'], robot['y']], 'error_m': error}
                    origins[rid] = list(self.path_endpoints[rid.lower()])
                    assert distance(origins[rid], robot['origin']) < 0.008
            if st['status'] == 'Completed':
                break
            assert st['status'] == 'Running', st['status']
        assert st['status'] == 'Completed' and len(destinations) == 2
        assert simultaneous > 5 and min_separation > 0.40
        returns = {}
        for rid, robot in st['ros']['robots'].items():
            error = distance((robot['x'], robot['y']), origins[rid])
            assert robot['phase'] == 'done' and error <= 0.30
            assert any(abs(v - round(v)) > 0.05 for v in origins[rid])
            returns[rid] = {'exact_origin_from_return_path': origins[rid],
                            'final': [robot['x'], robot['y']], 'error_m': error}
        return {'elapsed_s': time.monotonic() - start, 'destinations': destinations,
                'returns': returns, 'simultaneous_motion_samples': simultaneous,
                'min_robot_separation_m': min_separation,
                'stationary_after_completion': self.stopped('Completed'),
                'consistency': self.consistency()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8786)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rclpy.init()
    node = Checklist(args.port, args.output)
    report = {'passed': False, 'acceptance_tolerance_m': 0.30,
              'controller_tolerance_m': 0.22, 'missions': []}
    try:
        node.state()
        node.request('reset', {})
        node.wait_status('Ready')
        report['graph'] = node.graph()
        for browser in (True, False):
            report['missions'].append(node.round_trip(browser))
        node.request('reset', {})
        node.wait_status('Ready')
        report['reset_stop'] = node.stopped('Ready')
        report['reset_consistency'] = node.consistency()
        assert not node.state()['dynamic_obstacles']
        assert 'dynamic_obstacles' not in report['reset_consistency']['marker_namespaces']
        assert 'robot_trails' not in report['reset_consistency']['marker_namespaces']
        assert all(not node.messages[f'/{ns}/planned_path'].poses for ns in ('r1', 'r2'))
        report['passed'] = True
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        try:
            node.request('estop', {})
        except Exception:
            pass
    finally:
        node.trace.close()
        node.destroy_node()
        rclpy.shutdown()
        with (args.output / 'report.json').open('x') as stream:
            json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
