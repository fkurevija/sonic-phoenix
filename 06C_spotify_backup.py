"""
=============================================================================
Sonic Phoenix — Phase 6C: Snapshot every Spotify playlist to JSON
=============================================================================
Status : CANONICAL — run this BEFORE 06D / 06E. Both of those scripts
         create or modify playlists, and a JSON snapshot is your only
         rollback path if something goes wrong.
Run if : You're about to do anything that mutates Spotify state.

What it does
------------
1. Lists every playlist visible to the authenticated user (paginates
   through ``current_user_playlists`` until ``next == None``).
2. For each playlist, paginates through every track and writes a
   compact JSON file with one record per track::

       {
         "id": "<playlist id>",
         "name": "...",
         "description": "...",
         "owner": "<owner id>",
         "track_count": N,
         "tracks": [
           {"name": ..., "artist": ..., "album": ..., "uri": ..., "id": ...},
           ...
         ]
       }

3. Saves a top-level ``manifest.json`` listing every backup file with
   its name, ID, and track count for quick reference.

Output goes to ``config.SPOTIFY_BACKUP_DIR`` (defaults to
``DATA_DIR/spotify_backups``). Re-running overwrites the previous
snapshot — back up the folder yourself if you want history.

Playlists you don't own may return 403; the script logs and skips
them rather than aborting the whole backup.
=============================================================================
"""

from __future__ import annotations

import json

import config
from spotify_auth import get_spotify_client


def _safe_filename(name: str) -> str:
    """Reduce a playlist name to a Windows-safe filename stem."""
    return "".join(c if c.isalnum() or c in " _-" else "_" for c in name).strip()


def backup_playlists() -> None:
    print("--- Phase 6C: Spotify playlist backup ---")
    config.require_music_root()
    config.ensure_dirs()
    config.SPOTIFY_BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    sp = get_spotify_client()
    me = sp.current_user()
    print(f"Backing up playlists for {me['display_name']}\n")

    # ---- Paginate over all playlists ----
    playlists: list[dict] = []
    results = sp.current_user_playlists()
    playlists.extend(results["items"])
    while results["next"]:
        results = sp.next(results)
        playlists.extend(results["items"])

    manifest: list[dict] = []

    for pl in playlists:
        name = pl["name"]
        pl_id = pl["id"]
        safe_name = _safe_filename(name)
        out_file = config.SPOTIFY_BACKUP_DIR / f"{safe_name}_{pl_id}.json"

        print(f"  [BACKUP] {name}")

        tracks: list[dict] = []
        try:
            track_results = sp.playlist_items(pl_id)
            tracks.extend(track_results["items"])
            while track_results["next"]:
                track_results = sp.next(track_results)
                tracks.extend(track_results["items"])
        except Exception as exc:  # noqa: BLE001
            if "403" in str(exc):
                print(f"  [skip] 403 (probably not your playlist)")
                continue
            print(f"  [error] {exc}")
            continue

        clean_tracks = []
        for item in tracks:
            track = item.get("track")
            if not track:
                continue
            clean_tracks.append({
                "name": track.get("name"),
                "artist": ", ".join(a["name"] for a in track.get("artists", [])),
                "album": (track.get("album") or {}).get("name"),
                "uri": track.get("uri"),
                "id": track.get("id"),
            })

        out_file.write_text(
            json.dumps({
                "id": pl_id,
                "name": name,
                "description": pl.get("description"),
                "owner": (pl.get("owner") or {}).get("id"),
                "track_count": len(clean_tracks),
                "tracks": clean_tracks,
            }, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )

        manifest.append({
            "name": name,
            "id": pl_id,
            "file": out_file.name,
            "count": len(clean_tracks),
        })

    (config.SPOTIFY_BACKUP_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\n[ok] backed up {len(manifest)} playlists to {config.SPOTIFY_BACKUP_DIR}")


if __name__ == "__main__":
    backup_playlists()
