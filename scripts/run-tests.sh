#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ "${1:-}" == "--syntax-only" ]]; then
    python -m compileall -q config.py pipeline_utils.py pipeline_state.py enrich_in_place.py metrics.py
    for f in ultimate-music-manager/scripts/*.sh scripts/*.sh; do
        bash -n "$f"
    done
    echo "syntax OK"
    exit 0
fi

python -m unittest discover -s tests -v
