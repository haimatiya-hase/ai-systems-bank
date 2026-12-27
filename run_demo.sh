#!/bin/sh
set -eu
. .venv/bin/activate
if [ -f proof/round1.json ]; then mkdir -p .private; mv proof ".private/reference-$(date +%s)"; mkdir proof; fi
python single.py
python live.py first
python live.py second
python challenge.py
python central.py 78df5590eac770e90b8b421b0b2239ee34283e34
docker compose restart cube
sleep 12
python verify_live.py
python security.py
