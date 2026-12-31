#!/bin/sh
set -eu
p="${PYTHON:-$HOME/AutoCore/.venv/bin/python}"
if [ ! -x "$p" ] && [ -z "${PYTHON:-}" ]; then p=python3; fi
exec "$p" -B tools/env.py "$@"
