#!/usr/bin/env bash
# Secure local key entry for a live dashboard beside an existing Gazebo stack.
# Does not save credentials or call Sarvam until an operator compiles a command.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ -z "${SARVAM_API_KEY:-}" && -f .env ]]; then
  set -a
  source .env
  set +a
fi
if [[ -z "${SARVAM_API_KEY:-}" ]]; then
  read -rsp "Sarvam API key (hidden; not saved): " SARVAM_API_KEY
  printf '\n'
fi
if [[ -z "$SARVAM_API_KEY" ]]; then
  printf 'No key entered; live dashboard was not started.\n'
  read -rp "Press Enter to close. "
  exit 2
fi
export SARVAM_API_KEY
status=0
python3 -B connect.py --port "${1:-8787}" || status=$?
unset SARVAM_API_KEY
if [[ "$status" -ne 0 ]]; then
  read -rp "Live dashboard exited with code $status. Press Enter to close. "
fi
exit "$status"
