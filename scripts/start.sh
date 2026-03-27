#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-bg}"

case "$MODE" in
  status)
    python "$(dirname "$0")/manage.py" status
    ;;
  stop)
    python "$(dirname "$0")/manage.py" stop
    ;;
  help)
    python "$(dirname "$0")/manage.py" start --help
    ;;
  *)
    python "$(dirname "$0")/manage.py" start "$MODE"
    ;;
esac
