#!/usr/bin/env python3
"""Opt-in offline live-Gazebo control regression; leaves the fleet Ready at base.

Source Humble/workspace and use the running stack's ROS_DOMAIN_ID and
GAZEBO_MASTER_URI. All planning uses existing curated natural-language phrases.
"""
import argparse
import json
import time
import urllib.error
from pathlib import Path

import rclpy

from verify_checklist import Checklist, distance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8786)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rclpy.init()
    node = Checklist(args.port, args.output)
    report = {'passed': False, 'planning': 'offline_presets', 'commands': []}

    def approve(text, expected):
        node.state()  # Refuses a live Sarvam server before planning.
        plan = node.request('plan', {'text': text, 'lang': 'en-IN',
                                     'source': 'offline_presets'})
        assert plan['source'] == 'offline_presets'
        node.request('approve', {'id': plan['id']})
        node.wait_status(expected)
        report['commands'].append({'text': text, 'mission': plan['mission']})

    def completion(seconds=150):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            state = node.sample()
            if state['status'] == 'Completed':
                return state
            assert state['status'] == 'Running', state['status']
        raise AssertionError('Mission timed out')

    try:
        node.state()
        node.request('reset', {})
        node.wait_status('Ready')
        approve('Survey the northern and southern zones.', 'Running')
        node.spin_for(2)
        before = node.state()['ros']['robots']
        approve('Pause the mission.', 'Paused')
        report['natural_language_pause'] = node.stopped('Paused', seconds=3)
        approve('Replan the route around the obstacle.', 'Paused')
        report['paused_replan'] = node.stopped('Paused', seconds=3)
        after = node.state()['ros']['robots']
        for rid in before:
            assert after[rid]['goal'] == before[rid]['goal']
            assert after[rid]['origin'] == before[rid]['origin']
        approve('Resume the paused mission.', 'Running')
        node.spin_for(2)
        resumed = node.state()['ros']['robots']
        assert any(distance((r['x'], r['y']), (after[rid]['x'], after[rid]['y'])) > 0.1
                   for rid, r in resumed.items())
        origins = {rid: r['origin'] for rid, r in resumed.items()}
        approve('Return to your starting positions.', 'Running')
        returned = completion()
        report['return_origin_errors_m'] = {}
        for rid, robot in returned['ros']['robots'].items():
            error = distance((robot['x'], robot['y']), origins[rid])
            assert error <= 0.30 and robot['phase'] == 'done'
            report['return_origin_errors_m'][rid] = error
        report['return_origin_stop'] = node.stopped('Completed', seconds=3)
        approve('Survey the northern and southern zones.', 'Running')
        node.spin_for(2)
        pending = node.request('plan', {'text': 'demo round_trip', 'lang': 'en-IN',
                                        'source': 'offline_presets'})
        node.request('estop', {})
        node.wait_status('Held')
        try:
            node.request('approve', {'id': pending['id']})
        except urllib.error.HTTPError as error:
            assert error.code == 400
            error.close()
        else:
            raise AssertionError('E-STOP failed to invalidate pending approval')
        node.request('resume', {})
        node.request('replan', {})
        report['estop_after_resume_replan'] = node.stopped('Held', seconds=5)
        assert all(r['goal'] is None and r['status'] == 'Emergency stop'
                   for r in node.state()['ros']['robots'].values())
        # Explicit new approved mission is the existing latch-release contract.
        approve('Return both robots to base.', 'Running')
        at_base = completion()
        report['base_errors_m'] = {}
        for rid, target in (('R1', (1, 1)), ('R2', (1, 6))):
            robot = at_base['ros']['robots'][rid]
            error = distance((robot['x'], robot['y']), target)
            assert error <= 0.30
            report['base_errors_m'][rid] = error
        node.request('reset', {})
        node.wait_status('Ready')
        report['recording_ready_stop'] = node.stopped('Ready', seconds=3)
        report['final_consistency'] = node.consistency()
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
