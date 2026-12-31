#!/usr/bin/env python3
"""Offline live-Gazebo backend interruption + bounded hold evidence.

Temporarily SIGSTOP only the explicitly identified dashboard (not the bridge).
Restores it in finally, checks no auto-resume, then resets. No Sarvam calls.
Run exclusively on the owned domain 66 / Gazebo master 11366 stack.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import time

import rclpy

from verify_watchdog import WatchdogVerification


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--bridge-pid', type=int, required=True)
    parser.add_argument('--backend-pid', type=int, required=True)
    parser.add_argument('--hold-seconds', type=float, default=120)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-simulated-motion', action='store_true', required=True)
    args = parser.parse_args()
    assert 2 <= args.hold_seconds <= 300
    assert not args.output.exists(), 'Existing evidence must not be overwritten'
    assert os.environ.get('ROS_DOMAIN_ID') == '66'
    assert os.environ.get('GAZEBO_MASTER_URI') == 'http://127.0.0.1:11366'
    proc = Path(f'/proc/{args.backend_pid}')
    expected = str(Path(__file__).resolve().parents[1] / 'connect.py').encode()

    def identity():
        argv = proc.joinpath('cmdline').read_bytes().split(b'\0')
        assert expected in argv and b'--demo' in argv, 'Expected this workspace offline backend'
        assert argv[argv.index(b'--port') + 1] == str(args.port).encode()
        return proc.joinpath('stat').read_text().split(') ', 1)[1].split()[19]

    started = identity()
    report = {'passed': False, 'planning_source': 'offline_presets', 'sarvam_paid_calls': 0,
              'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'commands': [], 'failures': [], 'backend_pid': args.backend_pid,
              'bridge_pid': args.bridge_pid, 'interruption': 'SIGSTOP/SIGCONT, not process restart'}
    stopped = False
    node = None
    rclpy.init(args=['--ros-args', '--disable-external-lib-logs'])
    try:
        node = WatchdogVerification(args, report)
        node.spin_for(3)
        assert node.state()['demo'], 'No live provider mode permitted'
        node.request('reset', {})
        node.wait_status('Ready')
        node.approve('Survey the northern and southern zones.')
        node.spin_for(2)
        assert any(max(map(abs, rows[-1][1])) > 0.01 for rows in node.commands.values())
        assert identity() == started
        os.kill(args.backend_pid, signal.SIGSTOP)
        stopped = True
        node.spin_for(5)
        assert node.fleet['status'] == 'Held'
        assert node.fleet['dashboard_fault_latched']
        assert all(r['status'] == 'Dashboard connection lost' for r in node.fleet['robots'].values())
        assert node.bridge_identity() == node.bridge_start
        bridge_state = Path(f'/proc/{args.bridge_pid}/stat').read_text().split(') ', 1)[1].split()[0]
        assert bridge_state not in ('T', 't', 'Z'), 'Bridge must remain running during backend loss'
        report['disconnected_stop'] = node.stationary(cleared=True)
        assert identity() == started
        os.kill(args.backend_pid, signal.SIGCONT)
        stopped = False
        node.spin_for(3)
        state = node.state()
        assert state['status'] == 'Blocked' and state['ros']['safety_latched']
        report['reconnected_status'] = state['status']
        report['no_automatic_resume'] = node.stationary(cleared=True)
        node.request('reset', {})
        node.wait_status('Ready')
        node.approve('Survey the northern and southern zones.')
        node.spin_for(1)
        assert any(max(map(abs, rows[-1][1])) > 0.01 for rows in node.commands.values())
        report['fresh_approved_mission_after_reset'] = True
        node.approve('Hold both robots at their current positions.', 'Held')
        report['explicit_hold'] = node.stationary(cleared=True)
        node.request('reset', {})
        node.wait_status('Ready')
        report['ready_hold'] = node.stationary(seconds=args.hold_seconds, cleared=True)
        report['world_dashboard_agreement'] = node.consistency()
        report['passed'] = True
    except Exception as exc:
        report['failures'].append(f'{type(exc).__name__}: {exc}')
    finally:
        if stopped:
            assert identity() == started
            os.kill(args.backend_pid, signal.SIGCONT)
        if node is not None:
            try:
                report['restoration'] = node.restore()
            except Exception as exc:
                report['failures'].append(f'Restoration: {type(exc).__name__}: {exc}')
            node.destroy_node()
        rclpy.shutdown()
        report['passed'] = report['passed'] and not report['failures']
        report['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write('\n')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
