"""
=============================================================================
Sonic Phoenix — Phase 6D: Resumable local-to-Spotify playlist sync
=============================================================================
Status : CANONICAL — pushes the contents of ``SORTED_ROOT`` into Spotify
         a single "Local Library" playlist mirroring the sorted library.
Run if : You have a sorted local library and want a "Local Library —
         <Language>" playlist on Spotify mirroring it.

What it does
------------
1. Loads (or initialises) ``config.SPOTIFY_SYNC_STATE``, a per-file
   record of which tracks have already been matched / synced. The
   script is fully resumable — re-running picks up exactly where the
   last run left off.
2. Walks every audio file under ``SORTED_ROOT``. Skips files that are
   already in state with ``status == "synced"``.
3. For each unprocessed file:
     a. Reads ``(artist, title)`` from tags via mutagen, falling back
        to the parent folder name (which is the artist for the
        ``Lang/Artist/...`` layout this project produces).
     b. Determines the target playlist name: ``"Local Library — <Lang>"``
        where ``<Lang>`` is the first path segment under ``SORTED_ROOT``.
     c. Looks up the playlist ID (cached in-memory after first hit) or
        creates it if it doesn't exist.
     d. Searches Spotify with ``track:<title> artist:<artist>``, falling
        back to a broad ``<artist> <title>`` search if the strict one
        misses.
     e. Records the result in state and queues the matched URI for
        batch insertion.
4. Every 10 files: persists state, flushes the queued tracks to
   Spotify in batches of 100 (Spotify's max per call), and sleeps
   half a second to avoid rate limits.

Logging
-------
All progress goes to both stdout AND ``DATA_DIR/spotify_sync.log`` so
long-running syncs can be inspected after the fact.

Failure handling
----------------
- ``Spotify.user_playlist_create`` 403 → app is in Development Mode and
  needs the user's email added under "Users and Access". The error
  message includes step-by-step instructions and aborts the sync (no
  point continuing if we cannot create playlists).
- Network/transient errors are caught and logged but do not abort the
  whole run; the affected file is left as ``failed`` in state and will
  be retried on the next run.
=============================================================================
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import config
import pipeline_utils
from spotify_auth import get_current_user_id, get_spotify_client

try:
    from mutagen.easyid3 import EasyID3
    from mutagen.flac import FLAC
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False

LOG_FILE = config.DATA_DIR / "spotify_sync.log"


def _setup_logger() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def get_track_metadata(file_path: Path) -> dict:
    """Return ``{title, artist}`` from tags or filesystem fallback."""
    meta = {"title": file_path.stem, "artist": "Unknown"}

    if HAS_MUTAGEN:
        try:
            if file_path.suffix.lower() == ".mp3":
                audio = EasyID3(file_path)
                meta["title"] = (audio.get("title") or [file_path.stem])[0]
                meta["artist"] = (audio.get("artist") or ["Unknown"])[0]
            elif file_path.suffix.lower() == ".flac":
                audio = FLAC(file_path)
                meta["title"] = (audio.get("title") or [file_path.stem])[0]
                meta["artist"] = (audio.get("artist") or ["Unknown"])[0]
        except Exception:  # noqa: BLE001
            pass

    if meta["artist"] == "Unknown":
        try:
            parts = file_path.relative_to(config.SORTED_ROOT).parts
            if len(parts) >= 2:
                meta["artist"] = parts[1]
        except ValueError as exc:
            logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
    return meta


def track_identity(track: dict) -> str:
    """Stable identity for a track: normalised, case/whitespace-insensitive.

    Used to key resumable state by the track itself (artist + title) rather
    than by a filesystem path, so files moved between runs still reconcile.
    """
    return "|".join(
        str(track.get(k) or "").strip().lower() for k in ("artist", "title")
    )


class SyncEngine:
    def __init__(self) -> None:
        self.sp = get_spotify_client()
        self.state = self._load_state()
        self.playlist_cache: dict[str, str] = {}

    # ---- state ----
    def _load_state(self) -> dict:
        if config.SPOTIFY_SYNC_STATE.exists():
            try:
                return json.loads(
                    config.SPOTIFY_SYNC_STATE.read_text(encoding="utf-8")
                )
            except json.JSONDecodeError:
                return {"processed_files": {}, "playlists": {}}
        return {"processed_files": {}, "playlists": {}}

    def _save_state(self) -> None:
        # Atomic + locked: the state file is shared across resumable runs.
        with pipeline_utils.file_lock("spotify_sync_state"):
            pipeline_utils.atomic_write_json(config.SPOTIFY_SYNC_STATE, self.state)

    # ---- playlist ----
    def get_or_create_playlist(self, name: str) -> str:
        if name in self.playlist_cache:
            return self.playlist_cache[name]

        logging.info(f"Looking for playlist: {name}")
        try:
            results = self.sp.current_user_playlists()
            while results:
                for item in results["items"]:
                    if item["name"].strip().lower() == name.strip().lower():
                        logging.info(f"  [found] {name} → {item['id']}")
                        self.playlist_cache[name] = item["id"]
                        return item["id"]
                if results["next"]:
                    results = self.sp.next(results)
                else:
                    break
        except Exception as exc:  # noqa: BLE001
            logging.error(f"  [error] listing playlists failed: {exc}")

        try:
            logging.info(f"  [create] {name}")
            user_id = get_current_user_id(self.sp)
            pl = self.sp.user_playlist_create(
                user_id, name,
                public=False,
                description="Sonic Phoenix local library sync",
            )
            self.playlist_cache[name] = pl["id"]
            return pl["id"]
        except Exception as exc:  # noqa: BLE001
            logging.error(
                f"  [CRITICAL] Spotify blocked playlist creation: {exc}\n"
                "  Add your email under your Spotify Dashboard app's\n"
                "  'Users and Access' tab, then re-run this script.\n"
                f"  Or manually create a playlist named exactly: '{name}'."
            )
            raise SystemExit("Sync halted: cannot create playlist.")

    # ---- search ----
    def search_spotify(self, title: str, artist: str) -> dict | None:
        for query in (
            f"track:{title} artist:{artist}",
            f"{artist} {title}",
        ):
            results = self.sp.search(q=query, type="track", limit=1)
            items = results["tracks"]["items"]
            if items:
                return items[0]
        return None

    # ---- main ----
    def run_sync(self) -> None:
        logging.info("--- Phase 6D: Spotify sync engine ---")
        config.require_music_root()
        if not config.SORTED_ROOT.exists():
            logging.error(f"{config.SORTED_ROOT} does not exist.")
            return

        local_files: list[Path] = []
        for root, dirs, files in os.walk(config.SORTED_ROOT):
            dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
            for f in files:
                if f.lower().endswith((".mp3", ".flac", ".m4a")):
                    local_files.append(Path(root) / f)

        logging.info(f"Found {len(local_files)} local files to evaluate.")

        pending_by_playlist: dict[str, list[str]] = {}
        count = 0

        for file_path in local_files:
            try:
                rel_path = str(file_path.relative_to(config.SORTED_ROOT))
            except ValueError:
                continue

            meta = get_track_metadata(file_path)
            ident = track_identity(meta)
            existing = self.state["processed_files"].get(ident)
            if existing and existing.get("status") == "synced":
                continue

            playlist_name = "Local Library"
            playlist_id = self.get_or_create_playlist(playlist_name)

            track_data = self.search_spotify(meta["title"], meta["artist"])
            if track_data:
                uri = track_data["uri"]
                pending_by_playlist.setdefault(playlist_id, []).append(uri)
                self.state["processed_files"][ident] = {
                    "status": "matched",
                    "uri": uri,
                    "matched_as": (
                        f"{track_data['name']} / "
                        f"{track_data['artists'][0]['name']}"
                    ),
                }
                logging.info(
                    f"  [match] {track_data['name']} / "
                    f"{track_data['artists'][0]['name']}"
                )
            else:
                self.state["processed_files"][rel_path] = {
                    "status": "failed",
                    "reason": "No search results",
                }
                logging.warning(
                    f"  [miss] {meta['artist']} - {meta['title']}"
                )

            count += 1
            if count % 10 == 0:
                self._save_state()
                self._execute_pending(pending_by_playlist)
                pending_by_playlist = {}
                time.sleep(0.5)

        self._execute_pending(pending_by_playlist)
        self._save_state()
        logging.info("--- Sync complete ---")

    def _execute_pending(self, pending: dict[str, list[str]]) -> None:
        for pl_id, uris in pending.items():
            if not uris:
                continue
            try:
                for i in range(0, len(uris), 100):
                    self.sp.playlist_add_items(pl_id, uris[i:i + 100])
                for uri in uris:
                    for _rel, info in self.state["processed_files"].items():
                        if info.get("uri") == uri:
                            info["status"] = "synced"
                logging.info(f"  [sync] +{len(uris)} → {pl_id}")
            except Exception as exc:  # noqa: BLE001
                logging.error(f"  [sync failed] {exc}")


def main() -> None:
    _setup_logger()
    if not HAS_MUTAGEN:
        print("[warn] mutagen not installed — falling back to filename metadata")
        print("       pip install mutagen for better matches")
    SyncEngine().run_sync()


if __name__ == "__main__":
    main()
