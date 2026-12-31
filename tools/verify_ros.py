#!/usr/bin/env python3
"""Opt-in checks against a running offline Astra Gazebo stack; never calls Sarvam.

Source ROS/workspace, set ROS_DOMAIN_ID, then run with --port and optionally
--mission (moves simulated robots via dashboard approval, obstacles and E-STOP).
Prints sanitized JSON evidence; failure exits nonzero. No credentials are saved.
"""
import argparse
import json
import math
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from nav_msgs.msg import Odometry, Path
from sensor_msgs.msg import JointState, LaserScan
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener
from visualization_msgs.msg import MarkerArray


class Verification(Node):
    def __init__(self, port):
        super().__init__('astra_verification')
        self.base = f'http://127.0.0.1:{port}'
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.token = None
        self.messages = {}
        self.counts = {}
        self.nonempty_paths = set()
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        for ns in ('r1', 'r2'):
            for suffix, cls, qos in (
                ('robot_description', String, latched),
                ('joint_states', JointState, qos_profile_sensor_data),
                ('scan', LaserScan, qos_profile_sensor_data),
                ('odom', Odometry, 10), ('planned_path', Path, 10),
            ):
                topic = f'/{ns}/{suffix}'
                self.create_subscription(cls, topic, lambda m, t=topic: self.receive(t, m), qos)
        self.create_subscription(MarkerArray, '/astra_connect/zones',
                                 lambda m: self.receive('/astra_connect/zones', m), 10)

    def receive(self, topic, msg):
        self.messages[topic] = msg
        self.counts[topic] = self.counts.get(topic, 0) + 1
        if topic.endswith('/planned_path') and msg.poses:
            assert msg.header.frame_id == 'map'
            self.nonempty_paths.add(topic)

    def request(self, route, data=None):
        headers = {}
        if data is not None:
            if self.token is None:
                with self.http.open(self.base + '/', timeout=3) as response:
                    self.token = re.search(r'token="([^"]+)"', response.read().decode()).group(1)
            headers = {'Content-Type': 'application/json', 'X-Connect-Token': self.token}
        req = urllib.request.Request(self.base + '/api/' + route, headers=headers,
                                     data=None if data is None else json.dumps(data).encode())
        with self.http.open(req, timeout=3) as response:
            return json.load(response)

    def spin_for(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(self, timeout_sec=0.05)

    def state(self):
        st = self.request('state')
        assert st['demo'], 'Verifier refuses live Sarvam mode; restart with --demo.'
        assert st['authoritative_source'] == 'ros2_gazebo', 'Gazebo heartbeat unavailable'
        assert all(st['ros']['robots'][rid]['odom_received'] for rid in ('R1', 'R2'))
        return st

    def wait_status(self, expected, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.spin_for(0.2)
            st = self.state()
            if st['status'] == expected:
                return st
        raise AssertionError(f'Expected {expected}, got {st["status"]}')

    def approve(self, text):
        self.state()  # Offline-only guard before a potentially billable endpoint.
        plan = self.request('plan', {'text': text, 'lang': 'en-IN'})
        self.request('approve', {'id': plan['id']})
        return self.wait_status('Running')

    def graph(self):
        self.spin_for(8)
        st = self.state()
        result = {'robots': {}, 'topic_samples': dict(self.counts)}
        for ns in ('r1', 'r2'):
            xml = self.messages[f'/{ns}/robot_description'].data
            root = ET.fromstring(xml)
            links = sorted(link.attrib['name'] for link in root.findall('link'))
            assert links == ['base_footprint', 'base_link', 'caster_wheel',
                             'left_wheel', 'lidar_link', 'right_wheel']
            transforms = {}
            for link in ['odom', *links]:
                transform = self.buffer.lookup_transform('map', f'{ns}/{link}', Time())
                p = transform.transform.translation
                transforms[f'{ns}/{link}'] = [round(p.x, 4), round(p.y, 4), round(p.z, 4)]
            joints = self.messages[f'/{ns}/joint_states']
            assert set(joints.name) == {'left_wheel_joint', 'right_wheel_joint'}
            assert len(joints.position) == 2 and all(map(math.isfinite, joints.position))
            scan = self.messages[f'/{ns}/scan']
            assert scan.header.frame_id == f'{ns}/lidar_link' and len(scan.ranges) == 90
            finite = [v for v in scan.ranges if math.isfinite(v)]
            assert finite and all(scan.range_min <= v <= scan.range_max for v in finite)
            odom = self.messages[f'/{ns}/odom']
            assert odom.header.frame_id == f'{ns}/odom'
            assert odom.child_frame_id == f'{ns}/base_footprint'
            rr = st['ros']['robots'][ns.upper()]
            pose = odom.pose.pose.position
            assert math.hypot(pose.x - rr['x'], pose.y - rr['y']) < 0.3
            result['robots'][ns] = {'description_bytes': len(xml), 'links': links,
                                    'map_transforms': transforms, 'joints': list(joints.name),
                                    'scan_samples': len(scan.ranges), 'scan_min': round(min(finite), 3),
                                    'dashboard_pose': [rr['x'], rr['y']]}
        markers = self.messages['/astra_connect/zones'].markers
        assert all(m.header.frame_id == 'map' for m in markers)
        labels = {m.text for m in markers if m.text}
        assert {'R1', 'R2', 'NORTH (10,1)', 'SOUTH (10,6)', 'CENTER (6,4)'} <= labels
        result['marker_count'] = len(markers)
        result['labels'] = sorted(labels)
        return result

    def mission(self):
        self.request('reset', {})
        self.wait_status('Ready')
        # Exercise the regression that integer-grid origins conceal: pause both
        # robots between cells, then capture those continuous poses as origins.
        self.approve('demo survey')
        end = time.monotonic() + 30
        while time.monotonic() < end:
            self.spin_for(0.05)
            robots = self.state()['ros']['robots']
            if all(max(abs(r[axis] - round(r[axis])) for axis in ('x', 'y')) > 0.32
                   for r in robots.values()):
                break
        else:
            raise AssertionError('Could not prepare fractional mission origins')
        self.request('pause', {})
        self.wait_status('Paused')
        self.spin_for(0.5)
        self.request('reset', {})
        self.wait_status('Ready')
        initial = self.state()['ros']['robots']
        assert all(max(abs(r[axis] - round(r[axis])) for axis in ('x', 'y')) > 0.25
                   for r in initial.values())
        start = time.monotonic()
        self.approve('demo round_trip')
        self.spin_for(2)
        self.request('obstacle', {})
        destinations = {}
        return_obstacle = False
        while time.monotonic() - start < 240:
            self.spin_for(0.2)
            st = self.state()
            for rid, robot in st['ros']['robots'].items():
                if robot['phase'] in ('returning', 'done') and rid not in destinations:
                    target = (10, 1 if rid == 'R1' else 6)
                    error = math.hypot(robot['x'] - target[0], robot['y'] - target[1])
                    assert error < 0.35, f'{rid} did not reach destination: {error}'
                    destinations[rid] = {'pose': [robot['x'], robot['y']],
                                         'error_m': round(error, 3),
                                         'elapsed_s': round(time.monotonic() - start, 1)}
            if destinations and not return_obstacle:
                self.request('obstacle', {})
                return_obstacle = True
            if st['status'] == 'Completed':
                break
            assert st['status'] == 'Running', f'Mission stopped: {st["status"]}'
        assert st['status'] == 'Completed', 'Round trip timed out'
        assert set(destinations) == {'R1', 'R2'}
        assert st['replans'] >= 2
        assert self.nonempty_paths == {'/r1/planned_path', '/r2/planned_path'}
        result = {'elapsed_s': round(time.monotonic() - start, 1), 'status': st['status'],
                  'destinations': destinations, 'returns': {}, 'replans': st['replans'],
                  'obstacles': st['dynamic_obstacles'], 'nonempty_paths': sorted(self.nonempty_paths)}
        for rid, robot in st['ros']['robots'].items():
            origin = initial[rid]
            error = math.hypot(robot['x'] - origin['x'], robot['y'] - origin['y'])
            assert robot['phase'] == 'done' and error <= 0.30
            result['returns'][rid] = {'origin': [origin['x'], origin['y']],
                                      'final': [robot['x'], robot['y']],
                                      'error_m': round(error, 3), 'distance_m': robot['distance_m']}
        self.request('reset', {})
        self.wait_status('Ready')
        self.approve('demo survey north')
        self.spin_for(2)
        self.request('pause', {})
        self.wait_status('Paused')
        self.spin_for(0.5)
        paused = self.state()['ros']['robots']
        self.spin_for(2)
        after = self.state()['ros']['robots']
        drift = max(math.hypot(after[r]['x'] - paused[r]['x'],
                               after[r]['y'] - paused[r]['y']) for r in paused)
        assert drift < 0.03
        self.request('resume', {})
        self.wait_status('Running')
        self.spin_for(1)
        self.request('estop', {})
        self.wait_status('Held')
        self.spin_for(0.5)
        stopped = self.state()['ros']['robots']
        self.request('resume', {})
        self.spin_for(2)
        held = self.state()
        assert held['status'] == 'Held'
        estop_drift = max(math.hypot(r['x'] - stopped[rid]['x'], r['y'] - stopped[rid]['y'])
                          for rid, r in held['ros']['robots'].items())
        assert estop_drift < 0.03
        assert all(r['status'] == 'Emergency stop' for r in held['ros']['robots'].values())
        result['pause_drift_m'] = round(drift, 4)
        result['estop_after_resume'] = held['status']
        result['estop_drift_m'] = round(estop_drift, 4)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--mission', action='store_true', help='Move simulated robots via offline dashboard')
    args = parser.parse_args()
    rclpy.init()
    node = Verification(args.port)
    report = {'passed': False}
    try:
        report['graph'] = node.graph()
        if args.mission:
            report['mission'] = node.mission()
        report['passed'] = True
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        if args.mission:
            try:
                node.request('estop', {})
            except Exception:
                pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
