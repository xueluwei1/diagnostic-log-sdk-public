#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
if [ ! -f "$HOME/.diagnostic-log/diagnostic_receiver/identity.json" ]; then .venv/bin/python setup_https.py; fi
exec .venv/bin/python server.py
