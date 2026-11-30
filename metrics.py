"""Print a compact summary of structured pipeline events."""
from __future__ import annotations

import json

import pipeline_utils

if __name__ == "__main__":
    print(json.dumps(pipeline_utils.metrics_summary(), indent=2))
