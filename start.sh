#!/bin/sh
# Fresh project setup only. Resume an existing worker with docker compose start.
set -eu
cd "$(dirname "$0")"
uv sync --locked
. .venv/bin/activate
python setup_local.py
mkdir -p proof
python model.py
test ! -f .private/job.log || { echo 'Existing job log. Inspect state instead of replaying the bootstrap.'; exit 1; }
docker compose build minio jobmanager superset
docker compose up -d --wait --wait-timeout 300 postgres minio kafka
docker compose up -d polaris
until curl -sf http://127.0.0.1:18182/q/health >/dev/null; do sleep 3; done
python bootstrap.py
docker compose up -d --no-deps --wait jobmanager taskmanager doris
sh compile.sh
umask 077
docker compose exec -T jobmanager flink run -c League /tmp/league.jar seed >.private/seed.log 2>&1
docker compose exec -T jobmanager flink run -d -c League /tmp/league.jar >.private/job.log 2>&1
python bootstrap.py doris
docker compose up -d --wait --no-deps cube
docker compose run --rm --no-deps superset-init
docker compose up -d --wait --no-deps superset
python charts.py
python -m pytest -q
