#!/bin/sh
set -eu
cd "$(dirname "$0")"
here=$(pwd)
export BANK3_DIR=${BANK3_DIR:-"$(cd .. && pwd)"}
test -f "$BANK3_DIR/snapshot.py" || { echo 'Set BANK3_DIR to the Bank3 checkout'; exit 1; }
mkdir -p output/operational
.venv/bin/python -m bank.export
.venv/bin/python -m bank.lake
table=$(.venv/bin/python -c "import json; print(json.load(open('output/operational/lake.json'))['table'])")
(cd "$BANK3_DIR" && .venv/bin/python lake_access.py "$table" "$here/.env")
docker compose -f compose.yaml -f lake.yaml up -d --force-recreate analytics
sleep 8
TRAY_PORT=54005 .venv/bin/python -m bank.trays
(cd "$BANK3_DIR" && .venv/bin/python "$here/lake_dashboard.py")
