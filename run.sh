#!/bin/sh
set -e
.venv/bin/python src/fetch.py
.venv/bin/python src/analyze.py
.venv/bin/python -m pytest -q tests
