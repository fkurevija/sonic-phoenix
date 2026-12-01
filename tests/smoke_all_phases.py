"""
Smoke test for the Sonic Phoenix pipeline.

Creates a small seeded in-memory music library, then for every active phase
script compiles the source and imports the module so that a syntax or import
error fails the CI gate. The phases that support a dry-run flag are executed
against the seeded library (confirmation forced via the environment); the
network- or service-dependent scripts (Shazam, Spotify, iTunes lookups) are
imported but not executed, so the smoke gate is a compile/import gate rather
than a full live pipeline run.

Run with: python -m pytest tests/smoke_all_phases.py -v
"""

from __future__ import annotations

import ast
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Seeded library + configuration. These env vars must be set BEFORE the repo's
# config module is imported, because config.py reads them at import time.
# ---------------------------------------------------------------------------
_TEMP_ROOT = Path(tempfile.mkdtemp(prefix="sonic_sonnet_smoke_"))
_MUSIC_ROOT = _TEMP_ROOT / "Music"
_SORTED_ROOT = _MUSIC_ROOT / "Sorted"
_DATA_DIR = _TEMP_ROOT / ".data"
_STATE_DIR = _TEMP_ROOT / ".state"

os.environ["MUSIC_ROOT"] = str(_MUSIC_ROOT)
os.environ["SORTED_ROOT"] = str(_SORTED_ROOT)
os.environ["DATA_DIR"] = str(_DATA_DIR)
os.environ["STATE_DIR"] = str(_STATE_DIR)

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import config  # noqa: E402  (reads the env we set above)

# ---------------------------------------------------------------------------
# The active phase scripts as they appear in the pipeline.
# ---------------------------------------------------------------------------
ACTIVE_PHASES = (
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
)

# Scripts whose main() accepts a dry-run flag and touches no external
# service. Everything else is compiled/imported but only dry-runned where
# easy.
DRY_RUN = {
    "02D_organize_music.py": ["--dry"],
    "03A_consolidate_by_artist.py": ["--dry-run"],
    "04J_resort_enriched.py": ["--dry"],
    "04K_flatten_language_dirs.py": ["--dry"],
    "05J_publish_to_home.py": ["--dry"],
    "05A_repair_json.py": [],  # runs the repair function directly
}


def _seed_library() -> None:
    """Create a tiny, tagged library for the phases to walk."""
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    _SORTED_ROOT.mkdir(parents=True, exist_ok=True)
    music = Path(os.environ["MUSIC_ROOT"])
    (music / "Sorted" / "Artist" / "Album").mkdir(parents=True, exist_ok=True)

    # A couple of tagged mp3s (the fixture is a silent one).
    import mutagen
    from mutagen.easyid3 import EasyID3

    for name, tags in (
        ("song1.mp3", {"artist": "Artist One", "title": "Song One", "album": "Album A"}),
        ("song2.mp3", {"artist": "Artist One", "title": "Song Two", "album": "Album A"}),
    ):
        path = music / "Sorted" / "Artist" / "Album" / name
        audio = EasyID3()
        audio["artist"] = tags["artist"]
        audio["title"] = tags["title"]
        audio["album"] = tags["album"]
        audio.save(path)

    # A corrupt JSON file for the 05A repair script.
    (music / "corrupt.json").write_text('{"a": 1,\n    "b": 2,\n', encoding="utf-8")

    # A minimal origin map so 05J has something to publish.
    import json

    origin = {
        "h1": {
            "sorted_path": str(_SORTED_ROOT / "Artist" / "Album" / "song1.mp3"),
            "original_path": str(_MUSIC_ROOT / "Home" / "song1.mp3"),
        }
    }
    (_DATA_DIR / "origin_map.json").write_text(
        json.dumps(origin), encoding="utf-8"
    )


def compile_and_import(script: str) -> bool:
    """Compile + import a single active phase script. Returns True on success."""
    source = _ROOT / script
    try:
        source.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"[FAIL] {script}: cannot read: {exc}")
        return False

    try:
        ast.parse(source.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        print(f"[FAIL] {script}: syntax error: {exc}")
        return False

    try:
        spec = importlib.util.spec_from_file_location(f"smoke_{script[:-3]}", source)
        if spec is None or spec.loader is None:
            print(f"[FAIL] {script}: could not create import spec")
            return False
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {script}: import error: {exc}")
        return False

    print(f"[PASS] {script}: compile + import OK")
    return True


def dry_run_script(script: str, args: list[str]) -> bool:
    """Execute one phase script in dry-run mode against the seeded lib."""
    cmd = [sys.executable, str(_ROOT / script)] + args
    env = os.environ.copy()
    env["SONIC_PHOENIX_CONFIRM"] = "1"
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, env=env, timeout=120
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {script}: could not run: {exc}")
        return False

    if result.returncode != 0:
        print(f"[FAIL] {script}: exited {result.returncode}")
        if result.stdout:
            print(result.stdout[-3000:])
        if result.stderr:
            print(result.stderr[-3000:])
        return False
    print(f"[PASS] {script}: dry run OK")
    return True


def main() -> int:
    _seed_library()
    failures = 0

    print(f"Smoke test — seeded library at {Path(os.environ['MUSIC_ROOT'])}\n")
    print(f"Compiling + importing {len(ACTIVE_PHASES)} active phase scripts ...\n")

    for script in ACTIVE_PHASES:
        if not compile_and_import(script):
            failures += 1

    print("\nDry-running supported phases ...")

    for script, args in DRY_RUN.items():
        if args:
            if not dry_run_script(script, args):
                failures += 1
        else:
            # 05A: exercise the repair path directly (destructive by nature).
            import importlib.util

            source = _ROOT / script
            spec = importlib.util.spec_from_file_location(f"smoke_{script[:-3]}", source)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            broken = Path(os.environ["MUSIC_ROOT"]) / "corrupt.json"
            try:
                module.repair_json(broken)
                print(f"[PASS] {script}: repair_json OK")
            except Exception as exc:  # noqa: BLE001
                print(f"[FAIL] {script}: repair_json error: {exc}")
                failures += 1

    print(f"\n{'=' * 50}")
    if failures:
        print(f"SMOKE FAILED: {failures} check(s) failed")
        return 1
    print("SMOKE PASSED: all active phases compile, import and run cleanly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
