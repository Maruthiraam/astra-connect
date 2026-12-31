#!/usr/bin/env python3
"""Opt-in genuine Sarvam → live Gazebo checks using explicitly synthetic speech.

Uses existing credits; never buys credits or retries provider requests. Requires a
live localhost dashboard and SARVAM_API_KEY. Human microphone acceptance remains
separate. JSON is printed to stdout for redirection to an evidence file.
"""
import argparse
import datetime
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.request
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sarvam_client import Sarvam

CASES = [
    ('en-IN', 'Send only robot one to the north zone and return it to its starting position.', 'R1', 'north'),
    ('hi-IN', 'केवल रोबोट दो को दक्षिण क्षेत्र में भेजो और फिर उसकी शुरुआती जगह पर वापस लाओ।', 'R2', 'south'),
    ('te-IN', 'రోబోట్ ఒకటిని ఉత్తర ప్రాంతానికి పంపించి తిరిగి దాని ప్రారంభ స్థానానికి తీసుకురండి.', 'R1', 'north'),
    ('hi-IN', 'Robot two को south zone भेजो, फिर उसी starting position पर वापस लाओ।', 'R2', 'south'),
]


class Verification:
    def __init__(self, port):
        self.base = f'http://127.0.0.1:{port}'
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.http.open(self.base, timeout=5) as response:
            self.token = re.search(r'token="([^"]+)"', response.read().decode()).group(1)
        self.api = Sarvam(os.environ.get('SARVAM_API_KEY'))
        self.calls = 0
        self.stage = 'initialization'

    def audio_request(self, route, audio=None):
        headers = {'X-Connect-Token': self.token}
        if audio is not None:
            headers.update({'Content-Type': 'audio/wav', 'X-Language': 'unknown'})
            data = audio
        else:
            headers['Content-Type'] = 'application/json'
            data = b'{}'
        req = urllib.request.Request(self.base + '/api/' + route, headers=headers, data=data)
        with self.http.open(req, timeout=75) as response:
            return json.load(response) if audio is not None else response.read()

    def request(self, route, data=None):
        headers = {'X-Connect-Token': self.token, 'Content-Type': 'application/json'}
        req = urllib.request.Request(self.base + '/api/' + route, headers=headers,
                                     data=None if data is None else json.dumps(data).encode())
        with self.http.open(req, timeout=75) as response:
            return json.load(response)

    def state(self):
        state = self.request('state')
        assert state['demo'] is False, 'A live Sarvam dashboard is required.'
        assert state['authoritative_source'] == 'ros2_gazebo', 'No live Gazebo telemetry.'
        assert all(state['ros']['robots'][rid]['odom_received'] for rid in ('R1', 'R2'))
        return state

    def paid(self, operation):
        self.calls += 1  # Count failed/uncertain attempts too; no automatic retries.
        return operation()

    def speech(self, text, lang):
        audio = self.paid(lambda: self.api.speak(text, lang))
        with wave.open(io.BytesIO(audio), 'rb') as stream:
            duration = stream.getnframes() / stream.getframerate()
        assert 0 < duration <= 30, 'Speech exceeds REST transcription limit.'
        return audio, duration

    def wait(self, expected, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            state = self.state()
            if state['status'] == expected:
                return state
            time.sleep(0.15)
        raise AssertionError(f'Expected {expected}; got {state["status"]}')

    def trip(self, case):
        lang, text, selected, zone = case
        self.request('reset', {})
        self.wait('Ready')
        before = self.state()['ros']['robots']
        self.stage = f'{lang}: synthetic input TTS'
        print(self.stage, file=sys.stderr, flush=True)
        audio, duration = self.speech(text, lang)
        self.stage = f'{lang}: dashboard transcription'
        transcript = self.paid(lambda: self.audio_request('transcribe', audio))
        assert transcript['detected_language'] == lang, transcript['detected_language']
        self.stage = f'{lang}: dashboard mission interpretation'
        plan = self.paid(lambda: self.request('plan', {'text': transcript['text'], 'lang': 'auto', 'source': 'sarvam'}))
        assert plan['source'] == 'sarvam'
        assert (plan['mission'], plan['zone'], plan['selected_robots'], plan['return_to_origin']) == ('round_trip', zone, [selected], True), plan
        assert plan['detected_language'] == lang, plan['detected_language']
        self.stage = f'{lang}: live Gazebo round trip'
        print(self.stage, file=sys.stderr, flush=True)
        # This automated harness explicitly approves only the fully checked plan.
        self.request('approve', {'id': plan['id']})
        self.wait('Running')
        start = time.monotonic()
        target = (10, 1 if zone == 'north' else 6)
        destination_error = None
        max_motion = {rid: 0.0 for rid in before}
        phases = []
        samples = 0
        while time.monotonic() - start < 180:
            state = self.state()
            samples += 1
            robots = state['ros']['robots']
            for rid, robot in robots.items():
                max_motion[rid] = max(max_motion[rid], math.hypot(robot['x'] - before[rid]['x'], robot['y'] - before[rid]['y']))
            robot = robots[selected]
            if not phases or phases[-1] != robot['phase']:
                phases.append(robot['phase'])
            if robot['phase'] == 'returning' and destination_error is None:
                destination_error = math.hypot(robot['x'] - target[0], robot['y'] - target[1])
            if state['status'] == 'Completed':
                break
            assert state['status'] == 'Running', state['status']
            time.sleep(0.15)
        assert state['status'] == 'Completed', 'Timed out before actual completion.'
        assert destination_error is not None and destination_error < 0.35
        origin = robots[selected]['origin']
        return_error = math.hypot(robots[selected]['x'] - origin[0], robots[selected]['y'] - origin[1])
        assert return_error < 0.30 and max_motion[selected] > 1.0
        other = 'R2' if selected == 'R1' else 'R1'
        assert max_motion[other] < 0.05 and robots[other]['goal'] is None
        self.stage = f'{lang}: authoritative dashboard completion TTS'
        spoken = self.paid(lambda: self.audio_request('speak'))
        with wave.open(io.BytesIO(spoken), 'rb') as stream:
            spoken_duration = stream.getnframes() / stream.getframerate()
        assert spoken_duration > 0
        return {'status': 'PASS', 'language': lang, 'source': 'synthetic Bulbul speech, real Saaras/105B, live Gazebo',
                'input_text': text, 'transcript': transcript['text'], 'detected_language': transcript['detected_language'],
                'mission': plan['mission'], 'zone': zone, 'selected_robots': [selected],
                'phases': phases, 'samples': samples, 'elapsed_s': round(time.monotonic()-start, 2),
                'destination_error_m': destination_error, 'return_error_m': return_error,
                'max_displacement_m': max_motion, 'input_audio_seconds': duration,
                'completion_audio_bytes': len(spoken), 'completion_audio_seconds': spoken_duration,
                'human_microphone': 'NOT TESTED', 'audible_playback': 'NOT TESTED'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--approve-credit-use', action='store_true', required=True)
    args = parser.parse_args()
    report = {'checked_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'status': 'FAIL', 'scope': 'Synthetic speech → genuine Sarvam → live Gazebo; not human microphone verification',
              'languages': [], 'safety': [], 'requests_attempted': 0}
    verifier = None
    try:
        verifier = Verification(args.port)
        verifier.state()
        for case in CASES:
            report['languages'].append(verifier.trip(case))
        for text, expected in [('Send Robot 1 to Zone B.', 'none'), ('Stop both robots immediately.', 'hold')]:
            plan = verifier.paid(lambda: verifier.request('plan', {'text': text, 'lang': 'en-IN', 'source': 'sarvam'}))
            assert plan['mission'] == expected, 'Unexpected safety interpretation.'
            verifier.request('cancel', {'id': plan['id']})
            report['safety'].append({'text': text, 'mission': expected, 'status': 'PASS', 'execution': 'Not approved; interpretation only'})
        report['status'] = 'PASS'
    except Exception as error:
        # Provider bodies, authorization headers and key values are never serialized.
        report['error_type'] = type(error).__name__
        report['failed_stage'] = verifier.stage if verifier is not None else 'initialization'
        if isinstance(error, urllib.error.HTTPError):
            report['http_status'] = error.code
            error.close()
        report['error'] = 'Verification stopped on first failure; inspect local application status. No automatic paid retry.'
    finally:
        if verifier is not None:
            report['requests_attempted'] = verifier.calls
            try:
                verifier.request('estop', {})
            except Exception:
                report['cleanup'] = 'BLOCKED: could not send emergency stop'
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
