#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pytest tests fe/test --cov=be --cov-branch --cov-report=term-missing --cov-report=json:reports/coverage.json --cov-report=html:reports/htmlcov --junitxml=reports/junit.xml "$@"
