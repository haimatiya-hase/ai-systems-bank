#!/bin/sh
set -eu
cd "$(dirname "$0")"
uv sync --locked
.venv/bin/python -m bank.common
if [ ! -f .private/pg.jar ]; then
  curl -fLsS https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.7/postgresql-42.7.7.jar -o .private/pg.tmp
  mv .private/pg.tmp .private/pg.jar
fi
.venv/bin/python -c "from bank.common import digest,PRIVATE; assert digest(PRIVATE/'pg.jar')=='157963d60ae66d607e09466e8c0cdf8087e9cb20d0159899ffca96bca2528460'"
docker compose up -d --wait pg
