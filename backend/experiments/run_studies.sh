#!/usr/bin/env bash
# Runs the remaining assignment studies: parameter sweep + scalability.
# Usage: bash backend/experiments/run_studies.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=.venv/bin/python

echo "== SA cooling-rate sweep =="
$PY -m backend.experiments.runner --solvers sa --seeds 3 --sa-iterations 20000 \
    --sweep cooling_rate=0.99,0.995,0.999 --time-limit 90

echo "== Scalability 50% =="
$PY -m backend.experiments.runner --solvers ga,sa --seeds 3 --sa-iterations 20000 \
    --ga-generations 60 --scale 0.5 --time-limit 90

echo "== Scalability 150% =="
$PY -m backend.experiments.runner --solvers ga,sa --seeds 3 --sa-iterations 20000 \
    --ga-generations 60 --scale 1.5 --time-limit 90
