#!/bin/bash
# Run the add-on locally against fake lights, on http://localhost:${PORT:-8097}.
# Nothing is sent to Home Assistant. Stop with Ctrl-C (or: docker rm -f light-fx-dry-run).
set -e
cd "$(dirname "$0")/../light_fx"
DOCKER=docker
docker version >/dev/null 2>&1 || DOCKER=docker.exe
"$DOCKER" rm -f light-fx-dry-run >/dev/null 2>&1 || true
tar c --exclude=__pycache__ --exclude=data . | "$DOCKER" run --rm -i --name light-fx-dry-run -p "${PORT:-8097}:8742" python:3.12-slim sh -c \
  "mkdir /addon && cd /addon && tar x && pip install -q --root-user-action=ignore aiohttp && python -m app.main --dry-run --data /tmp/data"
