#!/bin/bash
# Run the add-on's tests in a python:3.12 container (the add-on's Python version).
# The code is streamed into the container, so this works with or without
# Docker Desktop's WSL integration for this distro.
set -e
cd "$(dirname "$0")/../light_fx"
DOCKER=docker
docker version >/dev/null 2>&1 || DOCKER=docker.exe
tar c --exclude=__pycache__ --exclude=data . | "$DOCKER" run --rm -i python:3.12-slim sh -c \
  "mkdir /addon && cd /addon && tar x && pip install -q --root-user-action=ignore aiohttp pytest && python -m pytest -q -p no:cacheprovider tests"
