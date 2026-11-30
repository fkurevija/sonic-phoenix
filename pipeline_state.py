"""Saved stage ledger for the Sonic Phoenix pipeline."""
from __future__ import annotations

import datetime
import sys

import config
import pipeline_utils

def _state_path() -> Path:
    """Durable stage ledger: STATE_DIR, not the disposable DATA_DIR cache."""
    return config.STATE_DIR / "pipeline_state.json"


def load() -> dict:
    with pipeline_utils.file_lock("pipeline_state"):
        return pipeline_utils.read_json(_state_path(), {"version": 1, "steps": {}})


def save(state: dict) -> None:
    with pipeline_utils.file_lock("pipeline_state"):
        pipeline_utils.atomic_write_json(_state_path(), state)


def mark_stage(script: str, status: str) -> None:
    """Record one stage status (callers own the exit-code semantics)."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    state = load()
    entry = state.setdefault("steps", {}).setdefault(script, {})
    entry["status"] = status
    entry["updated_at"] = now
    if status == "running":
        entry["started_at"] = now
    if status in ("completed", "completed_with_failures", "failed"):
        entry["finished_at"] = now
    save(state)


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    state = load()
    steps = state.setdefault("steps", {})
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

    if cmd == "reset":
        save({"version": 1, "steps": {}})
        print("Stage ledger cleared:", STATE)
    elif cmd == "get":
        key = sys.argv[2]
        print(steps.get(key, {}).get("status", "pending"))
    elif cmd == "mark":
        key, status = sys.argv[2], sys.argv[3]
        entry = steps.setdefault(key, {})
        entry["status"] = status
        entry["updated_at"] = now
        if status == "running":
            entry["started_at"] = now
        if status in ("completed", "completed_with_failures", "failed"):
            entry["finished_at"] = now
        save(state)
    elif cmd == "show":
        print("Saved pipeline stages:", STATE)
        if not steps:
            print("  (no stages recorded)")
        for key, entry in steps.items():
            print(f"  {entry.get('status','?'):<10} {key:<35} {entry.get('updated_at','')}")
    else:
        raise SystemExit(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
