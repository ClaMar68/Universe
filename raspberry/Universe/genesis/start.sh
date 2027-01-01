#!/bin/bash
set -eu
project="$(cd -- "$(dirname -- "$0")" && pwd)"
cd "$project"
if [ ! -x "$project/.venv/bin/python" ]; then
    printf '%s\n' 'Genesis: Python environment missing; run bash install.sh first.' >&2
    exit 1
fi
if [ "$#" -eq 0 ]; then
    set -- --population --days 730
fi
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-1}"
exec "$project/.venv/bin/python" -m genesis "$@"
