"""Publish enriched files from Sorted back to their original library homes.

Media servers (Plex/Navidrome/Lidarr) scan the original music tree, not the
pipeline's Sorted workspace. This stage copies the finished, tagged files
back to the exact paths recorded in origin_map.json, leaving the sorted
copies in place as the pipeline's working set.
"""
from __future__ import annotations

import argparse
import datetime
import shutil
import time
from pathlib import Path

import config
import pipeline_utils


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--overwrite", action="store_true",
                        help="Replace an existing home file (backed up first).")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm this destructive run.",
    )
    args = parser.parse_args()
    pipeline_utils.require_confirm(__file__)

    origin_map = pipeline_utils.read_json(config.ORIGIN_MAP, {})
    if not origin_map:
        print(f"[error] {config.ORIGIN_MAP} is empty. Run 02D first.")
        return

    backup_dir = config.STATE_DIR / "publish_backups"
    report: dict = {"timestamp": time.time(), "dry": args.dry,
                    "copied": [], "skipped": [], "failed": [], "missing": []}

    for hash_key, entry in origin_map.items():
        src = Path(entry.get("sorted_path", ""))
        home = Path(entry.get("original_path", ""))
        if not src.exists():
            report["missing"].append({"hash": hash_key, "path": str(src)})
            print(f"[missing] {src}")
            continue
        if not home.parent.exists():
            home.parent.mkdir(parents=True, exist_ok=True)

        if args.dry:
            print(f"[DRY] {src.name} -> {home}")
            report["copied"].append({"from": str(src), "to": str(home), "dry": True})
            continue

        if home.exists():
            if not args.overwrite:
                # Skip unless --overwrite, regardless of file size.
                report["skipped"].append(str(home))
                continue
            # Versioned timestamped backup of the existing home file.
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
            backup = backup_dir / f"{home.stem} ({hash_key[:8]}) ({stamp}){home.suffix}"
            pipeline_utils.atomic_write_bytes(backup, home.read_bytes())

        try:
            shutil.copy2(src, home)
            for extra in src.parent.glob(f"{src.stem}.*"):
                if extra.suffix.lower() not in config.AUDIO_EXTENSIONS:
                    shutil.copy2(extra, home.with_suffix(extra.suffix))
            report["copied"].append({"from": str(src), "to": str(home)})
            print(f"[OK] {home}")
        except Exception as exc:  # noqa: BLE001
            report["failed"].append({"path": str(home), "error": str(exc)})
            print(f"[FAIL] {home}: {exc}")

    pipeline_utils.atomic_write_json(config.PUBLISH_REPORT, report)
    print(
        f"--- Publish complete: copied={len(report['copied'])} "
        f"skipped={len(report['skipped'])} failed={len(report['failed'])} "
        f"missing={len(report['missing'])} ---"
    )
    print(f"report: {config.PUBLISH_REPORT}")


if __name__ == "__main__":
    main()
