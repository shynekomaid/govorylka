#!/bin/bash
# Start the page: ./govorylka.sh (PORT=8000 before it changes the port, --no-browser does not open it)
cd "$(dirname "$(readlink -f "$0")")"
[ -x beeper ] || { echo "Спершу: ./setup.sh"; exit 1; }
PY=piper/venv/bin/python; [ -x $PY ] || PY=python3
exec $PY server.py "$@"
