#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/private/tmp/shopil2-tools/bin:$PATH"
if curl -fsS http://127.0.0.1:7865/ >/dev/null 2>&1; then
    open http://127.0.0.1:7865/
    exit 0
fi
docker info >/dev/null || { echo 'Open Docker Desktop first.'; exit 1; }
if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    open -a Ollama
fi
sh prepare.sh
.venv/bin/python -m bank.initialise
.venv/bin/python -m bank.ontology
.venv/bin/python -m bank.trays build
docker compose up -d --wait cube kafka ontop
.venv/bin/python -m bank.model
for attempt in {1..12}; do
    if .venv/bin/python -m bank.trays; then break; fi
    if [[ "$attempt" == 12 ]]; then exit 1; fi
    sleep 3
done
.venv/bin/python -m bank.stream
(sleep 5; open http://127.0.0.1:7865/) &
exec .venv/bin/python -m bank.ui_en
