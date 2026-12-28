#!/usr/bin/env python3
"""Export existing Python curated commands into the dependency-free browser engine.

Run from any directory: python3 tools/export_web_presets.py
Use --check in CI to detect fixture drift without writing files.
Only web/presets.json and the marked block in web/simulation.mjs are generated.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from commands import (  # noqa: E402
    CLARIFICATION_RESPONSES, CURATED_PHRASES, EXAMPLES, demo_plan_auto, lang_label,
)

BEGIN = "// BEGIN GENERATED PRESETS"
END = "// END GENERATED PRESETS"


def records():
    result = []

    def add(text, label, example=False):
        plan, language = demo_plan_auto(text)
        result.append({"text": text, "label": label, "language": language,
                       "example": example, "plan": dict(plan, detected_language=language)})

    for language, examples in EXAMPLES.items():
        for kind, text in examples.items():
            add(text, f"{lang_label(language)} · {kind.replace('_', ' ')}", True)
    for phrase, kind, zone, language in CURATED_PHRASES:
        add(phrase, f"{lang_label(language)} · {kind.replace('_', ' ')} · {zone}", True)
    for kind in EXAMPLES['en-IN']:
        add(f"demo {kind}", f"Demo {kind}")
    for kind in ('survey', 'round_trip'):
        for zone in ('all', 'north', 'south', 'center'):
            add(f"demo {kind} {zone}", f"Demo {kind} {zone}")
    for phrase in CLARIFICATION_RESPONSES:
        add(phrase, 'Clarification needed')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = records()
    engine_path = ROOT / 'web/simulation.mjs'
    engine = engine_path.read_text(encoding='utf-8')
    before, tail = engine.split(BEGIN, 1)
    _, after = tail.split(END, 1)
    # One record per line makes the generated exact phrases easy to review.
    inline = '[\n' + ',\n'.join('  ' + json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in data) + '\n]'
    outputs = {
        ROOT / 'web/presets.json': json.dumps(data, ensure_ascii=False, indent=2) + '\n',
        engine_path: before + BEGIN + '\nconst PRESET_DATA = ' + inline + ';\n' + END + after,
    }
    stale = []
    for path, content in outputs.items():
        if not path.exists() or path.read_text(encoding='utf-8') != content:
            if args.check:
                stale.append(str(path.relative_to(ROOT)))
            else:
                path.write_text(content, encoding='utf-8')
    if stale:
        parser.exit(1, 'Generated presets are stale: ' + ', '.join(stale) + '\n')
    print(f'{"Checked" if args.check else "Exported"} {len(data)} exact presets ({sum(row["example"] for row in data)} examples).')


if __name__ == '__main__':
    main()
