#!/usr/bin/env python3
"""Smoke test: import/compile every active phase script against a seeded temp library.

Run from the repo root:
    python tests/smoke_all_phases.py
"""
from __future__ import annotations

import compileall
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE = ROOT / "tests" / "fixtures" / "silence.mp3"

ACTIVE_PHASES = [
    "01A_extract_metadata.py",
    "01C_shazam_by_hash.py",
    "01D_shazam_all_files.py",
    "02A_catalog_music.py",
    "02D_organize_music.py",
    "03A_consolidate_by_artist.py",
    "04I_polish_and_enrich_v6.py",
    "04J_resort_enriched.py",
    "04K_flatten_language_dirs.py",
    "05A_repair_json.py",
    "05I_finalize_catalog.py",
    "05J_publish_to_home.py",
    "06B_spotify_setup.py",
    "06C_spotify_backup.py",
    "06D_spotify_sync_engine.py",
    "06E_spotify_discovery_sync.py",
    "enrich_in_place.py",
    "config.py",
    "pipeline_utils.py",
    "pipeline_state.py",
    "spotify_auth.py",
    "metrics.py",
]


def seed_library() -> Path:
    base = Path(tempfile.mkdtemp(prefix="sonic-phoenix-smoke-"))
    music = base / "Music"
    seed = music / "Sorted" / "English" / "Artist" / "Album" / "song.mp3"
    seed.parent.mkdir(parents=True)
    shutil.copy2(FIXTURE, seed)
    env = {
        "MUSIC_ROOT": str(music),
        "DATA_DIR": str(base / ".data"),
        "STATE_DIR": str(base / ".state"),
        "SONIC_PHOENIX_CONFIRM": "1",  # destructive stages are only imported here
    }
    for key, value in env.items():
        os.environ[key] = value
    return base


def import_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem.replace(".", "_"), path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    base = seed_library()
    failures: list[tuple[str, str]] = []
    skipped: list[str] = []
    for name in ACTIVE_PHASES:
        path = ROOT / name
        if not path.exists():
            failures.append((name, "missing on disk"))
            continue
        try:
            import_module(path)
            print(f"[smoke] import OK: {name}")
        except ImportError as exc:
            skipped.append(f"{name}: {exc}")
            print(f"[smoke] skipped (missing dep): {name}  ({exc})")
        except Exception as exc:  # noqa: BLE001 — report everything else
            failures.append((name, repr(exc)))
            print(f"[smoke] import FAILED: {name}  ({exc})")

    ok = compileall.compile_file(ROOT / "config.py", quiet=1)
    for name in ACTIVE_PHASES:
        ok &= compileall.compile_file(ROOT / name, quiet=1)
    print(f"[smoke] compileall: {'OK' if ok else 'FAILED'}")

    print(f"\n{len(ACTIVE_PHASES) - len(failures) - len(skipped)} imported, "
          f"{len(skipped)} skipped, {len(failures)} failed.")
    if skipped:
        print("Skipped:", "; ".join(skipped))
    if failures:
        print("Failures:")
        for name, err in failures:
            print(f"  {name}: {err}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
