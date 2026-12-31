#!/usr/bin/env python3
"""Collect a Sarvam key on the local terminal; never send it to agent output."""
import getpass
import os
from pathlib import Path
import shlex
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent.parent
    target = root / '.env'
    if subprocess.run(['git', 'check-ignore', '-q', '.env'], cwd=root).returncode:
        raise SystemExit('Refusing to store credentials: .env is not Git-ignored.')
    if target.exists() or target.is_symlink():
        raise SystemExit('Existing .env preserved. Update it locally instead of overwriting it.')
    if not sys.stdin.isatty():
        raise SystemExit('Run this helper in your local interactive terminal.')
    key = getpass.getpass('Sarvam API key (hidden; saved locally with mode 0600): ')
    if not key or not key.isascii() or any(ord(c) < 33 or ord(c) == 127 for c in key):
        raise SystemExit('Invalid key format; no file written.')
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write('SARVAM_API_KEY=' + shlex.quote(key) + '\n')
    key = None
    print('Saved ignored .env with owner-only permissions. No API call made.')
    input('Press Enter to close this terminal. ')


if __name__ == '__main__':
    main()
