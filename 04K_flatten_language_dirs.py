"""One-time migration: flatten legacy Sorted/<Language>/<Artist>/... trees."""
from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

import config
import pipeline_utils


def looks_like_language_dir(path: Path) -> bool:
    try:
        children = [p for p in path.iterdir() if p.is_dir()]
    except OSError:
        return False
    if not children:
        return False
    for child in children[:10]:
        if not any(x.is_dir() for x in child.iterdir()):
            return False
    return True


def move_item(src: Path, dest_root: Path) -> str:
    dest = dest_root / src.name
    if not dest.exists():
        shutil.move(str(src), str(dest))
        return str(dest)
    # Merge artist directory that already exists at the destination.
    for item in src.iterdir():
        target = dest / item.name
        counter = 1
        while target.exists():
            target = dest / f"{item.stem} ({counter}){item.suffix}"
            counter += 1
        shutil.move(str(item), str(target))
    src.rmdir()
    return str(dest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    if not config.SORTED_ROOT.exists():
        print(f"[error] {config.SORTED_ROOT} does not exist.")
        return

    moved: list[dict] = []
    for top in sorted(config.SORTED_ROOT.iterdir()):
        if not top.is_dir() or top.name in config.SKIP_DIRNAMES:
            continue
        if not looks_like_language_dir(top):
            continue
        print(f"Language folder: {top.name}")
        for artist in sorted(top.iterdir()):
            if not artist.is_dir():
                continue
            dest = config.SORTED_ROOT / artist.name
            if args.dry:
                print(f"  [DRY] {artist} -> {dest}")
            else:
                final = move_item(artist, config.SORTED_ROOT)
                moved.append({"from": str(artist), "to": final})
                print(f"  [OK] {artist.name} -> {final}")
        if not args.dry and not any(top.iterdir()):
            top.rmdir()

    pipeline_utils.atomic_write_json(
        config.DATA_DIR / "language_flatten_log.json",
        {"timestamp": time.time(), "dry": args.dry, "moved": moved},
    )
    print(f"--- Flatten complete: {len(moved)} artist folders moved ---")


if __name__ == "__main__":
    main()
