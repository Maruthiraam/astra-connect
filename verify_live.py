"""Explicit, billable Sarvam smoke test; never runs during unittest discovery.

Reads SARVAM_API_KEY only from the environment. Prints sanitized JSON evidence;
no keys, provider response bodies, transcripts, or generated audio are saved.
Speech checks use synthetic Bulbul speech, not a human microphone recording.
"""
import argparse
import datetime
import json
import os
from commands import EXAMPLES
from mission import BASES, Fleet
from sarvam_client import Sarvam


def verify(all_languages=False):
    report={
        'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'scope':'Live API smoke tests; synthetic speech; simulation only; not a language accuracy benchmark.',
        'models':['saaras:v4','sarvam-105b','bulbul:v3'],
        'results':[],
    }
    key=os.environ.get('SARVAM_API_KEY')
    if not key:
        report['results'].append({'check':'credentials','passed':False,'error':'SARVAM_API_KEY is not set.'})
        return report
    api=Sarvam(key)
    def check(name,operation):
        try:
            details=operation()
            report['results'].append({'check':name,'passed':True,**(details or {})})
        except Exception as error:
            # Exception strings and provider bodies are intentionally never logged.
            report['results'].append({'check':name,'passed':False,'error_type':type(error).__name__})
    def interpret(text,lang,mission,zone='all'):
        result=api.plan(text,lang)
        if (result['mission'],result['zone'])!=(mission,zone):
            raise AssertionError('Unexpected mission interpretation.')
        return {'mission':result['mission'],'zone':result['zone']}
    languages=list(EXAMPLES) if all_languages else ['en-IN','ta-IN']
    for lang in languages:
        check('105b_round_trip_'+lang,lambda lang=lang:interpret(EXAMPLES[lang]['round_trip'],lang,'round_trip'))
    for kind in ('survey','return','hold'):
        check('105b_'+kind,lambda kind=kind:interpret(EXAMPLES['en-IN'][kind],'en-IN',kind))
    check('105b_unknown_destination',lambda:interpret('Go to the airport.','en-IN','none'))
    check('105b_tamil_single_zone',lambda:interpret('வடக்கு பகுதிக்குச் சென்று திரும்பி வா.','ta-IN','round_trip','north'))
    check('105b_code_mixed',lambda:interpret('North zone ku poi thirumbi va.','ta-IN','round_trip','north'))
    audio=None
    def speech():
        nonlocal audio
        audio=api.speak(EXAMPLES['ta-IN']['round_trip'],'ta-IN')
        return {'audio_bytes':len(audio),'language':'ta-IN'}
    check('bulbul_tamil_wav',speech)
    if audio is not None:
        transcript=None
        def transcribe():
            nonlocal transcript
            transcript=api.transcribe(audio,'audio/wav','ta-IN')
            return {'transcript_characters':len(transcript),'source':'synthetic Bulbul speech'}
        check('saaras_tamil_transcription',transcribe)
        if transcript is not None:
            def pipeline():
                result=api.plan(transcript,'ta-IN')
                if (result['mission'],result['zone'])!=('round_trip','all'):
                    raise AssertionError('Synthetic speech interpretation mismatch.')
                fleet=Fleet();fleet.start(result);fleet.tick();fleet.block_ahead()
                for _ in range(200):
                    fleet.tick()
                    if fleet.status!='Running':break
                if fleet.status!='Completed' or [r['pos'] for r in fleet.robots]!=list(BASES):
                    raise AssertionError('Simulation did not return to both origins.')
                return {'fleet_status':fleet.status,'robot_steps':[r['steps'] for r in fleet.robots],'injected_obstacles':fleet.replans}
            check('speech_to_plan_to_simulated_round_trip',pipeline)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-languages',action='store_true',help='Test round-trip interpretation in all six UI languages.')
    args=parser.parse_args()
    report=verify(args.all_languages)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['results'] and all(item['passed'] for item in report['results']) else 1


if __name__=='__main__':raise SystemExit(main())
