#!/usr/bin/env bash
# Scalability study: 50% and 150% of the base dataset.
# Usage: bash backend/experiments/run_scalability.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=.venv/bin/python

echo "== Scalability 50% =="
$PY -m backend.experiments.runner --solvers ga,sa --seeds 3 --sa-iterations 20000 \
    --ga-generations 60 --scale 0.5 --time-limit 90

echo "== Scalability 150% =="
$PY -m backend.experiments.runner --solvers ga,sa --seeds 3 --sa-iterations 20000 \
    --ga-generations 60 --scale 1.5 --time-limit 90
