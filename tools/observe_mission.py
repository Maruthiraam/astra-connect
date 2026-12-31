#!/usr/bin/env python3
"""Read-only local telemetry evidence for an operator-approved round trip.

Makes only GET /api/state requests: no paid API, approval, reset or motion calls.
Microphone provenance and audible output must be confirmed separately by a human.
"""
import argparse
import json
import math
from pathlib import Path
import time
import urllib.request


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--seconds', type=float, default=600)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists(), 'Refusing to overwrite evidence'
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    report = {'passed': False, 'scope': 'Read-only observed ROS round trip, not speech acceptance',
              'observer_paid_calls': 0, 'human_microphone': 'Awaiting operator confirmation',
              'audible_playback': 'Awaiting operator confirmation', 'transitions': [], 'robots': {},
              'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    deadline = time.monotonic() + args.seconds
    baseline = None
    active = set()
    last = None
    started = False
    try:
        while time.monotonic() < deadline:
            with http.open(f'http://127.0.0.1:{args.port}/api/state', timeout=3) as response:
                state = json.load(response)
            assert state['authoritative_source'] == 'ros2_gazebo', 'Live telemetry unavailable'
            robots = state['ros']['robots']
            assert all(robots.get(rid, {}).get('odom_received') for rid in ('R1', 'R2'))
            if baseline is None:
                baseline = {rid: [r['x'], r['y']] for rid, r in robots.items()}
                report['initial_status'] = state['status']
                report['live_provider_mode'] = not state['demo']
            signature = (state['status'], tuple((rid, r['phase']) for rid, r in robots.items()))
            if signature != last:
                report['transitions'].append({'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                              'status': state['status'], 'phases': dict(signature[1]),
                                              'detected_language': state['detected_language']})
                print('Observed:', signature, flush=True)
                last = signature
            if state['status'] == 'Running':
                started = True
                active.update(state['ros']['active_robots'])
            for rid, robot in robots.items():
                row = report['robots'].setdefault(rid, {'maximum_displacement_m': 0, 'phases': []})
                pose = [robot['x'], robot['y']]
                row['maximum_displacement_m'] = max(row['maximum_displacement_m'], distance(pose, baseline[rid]))
                if not row['phases'] or row['phases'][-1] != robot['phase']:
                    row['phases'].append(robot['phase'])
                if robot['phase'] == 'returning' and 'destination_pose' not in row:
                    row['destination_pose'] = pose
                row.update(final_pose=pose, origin=robot.get('origin'))
            if started and state['status'] == 'Completed':
                assert active, 'No observed robot selection'
                for rid in active:
                    row = report['robots'][rid]
                    assert {'outbound', 'returning', 'done'} <= set(row['phases']), 'Not a complete observed round trip'
                    row['return_error_m'] = distance(row['final_pose'], row['origin'])
                    assert row['return_error_m'] <= 0.30
                for rid in set(robots) - active:
                    assert report['robots'][rid]['maximum_displacement_m'] < 0.03
                report['active_robots'] = sorted(active)
                report['passed'] = True
                break
            if started:
                assert state['status'] in ('Running', 'Paused'), 'Mission stopped before completion'
            time.sleep(0.15)
        if not report['passed']:
            report['error'] = 'No complete round trip observed within the observation window'
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        report['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write('\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
