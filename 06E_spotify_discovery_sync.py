"""
=============================================================================
Sonic Phoenix — Phase 6E: Discovery sync (CANONICAL / CROWN JEWEL)
=============================================================================
Status : CANONICAL — the most interesting Phase 6 script. Cross-references
         your local artist catalog with the artists you actually listen
         to on Spotify, then auto-generates per-genre "Essentials"
         playlists for the intersection.
Run if : You have a sorted local library and an active Spotify
         listening history, and you want a small set of curated
         playlists ("Essentials — English — Hip Hop", "Essentials —
         Hindi — Bollywood") rather than one big mirror playlist.

Pipeline
--------
1. **Build the local artist set.** Walk every immediate
   ``<Lang>/<Artist>/`` folder under ``SORTED_ROOT`` and remember
   ``{artist_lower: language}``.
2. **Build the Spotify "listen list".** Pull the user's top artists
   across short / medium / long term, plus the artist names from the
   first ~500 Liked Songs. This gives a deduped lower-cased set of
   "what you actually listen to".
3. **Intersect.** Anything in BOTH sets is a "high interest" artist
   the user owns locally and listens to on Spotify.
4. **For each intersection artist:**
     a. Resolve the Spotify artist object via ``search``.
     b. Map the raw Spotify ``genres`` list to a coarse master genre
        using ``GENRE_MAP``. Multiple raw genres vote — the master
        with the highest vote count wins.
     c. The target playlist name is::

           Essentials — <Language> — <Master Genre>

        e.g. "Essentials — English — Hip Hop". Created on demand.
     d. Use ``search(q="artist:\\"<name>\\"", type="track", limit=10)``
        to fetch ten representative tracks. We use the search endpoint
        instead of the official ``artist_top_tracks`` endpoint because
        the latter returns 403 for accounts whose Spotify app is in
        Development Mode without an explicit market parameter — search
        is reliably accessible.
     e. Bulk-add the URIs to the playlist.
5. State is persisted to ``config.SPOTIFY_DISCOVERY_STATE`` after every
   artist so the script is fully resumable.

Genre map
---------
``GENRE_MAP`` is intentionally short and editable — each substring on
the left maps to a master bucket on the right. To add a new master
genre, just append entries (e.g. ``"jazz": "Jazz"``). The map is
language-agnostic; it uses Spotify's English genre tags as input.

Logging
-------
All output is duplicated to ``DATA_DIR/discovery_sync.log`` for later
inspection.

Failure handling
----------------
- Playlist-create 403 → app is in Development Mode. The script prints
  the exact "Add User in Spotify Dashboard" remediation steps and
  aborts; everything done so far is preserved in state.
- Per-artist errors are logged and the artist is marked
  ``error: <message>`` in state. The next run will retry.
=============================================================================
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import config
from spotify_auth import get_current_user_id, get_spotify_client

LOG_FILE = config.DATA_DIR / "discovery_sync.log"

# Editable: substring on the left → master genre on the right.
# Add or remove freely. Substrings are matched against the lower-cased
# raw Spotify genre tags returned for an artist.
GENRE_MAP: dict[str, str] = {
    "hip hop": "Hip Hop",
    "rap": "Hip Hop",
    "trap": "Hip Hop",
    "pop": "Pop",
    "r&b": "R&B / Soul",
    "soul": "R&B / Soul",
    "rock": "Rock",
    "metal": "Rock",
    "bollywood": "Bollywood",
    "desi": "Bollywood",
    "filmi": "Bollywood",
    "edm": "Electronic",
    "house": "Electronic",
    "techno": "Electronic",
    "dance": "Electronic",
    "punjabi": "Punjabi",
    "indie": "Indie",
    "jazz": "Jazz",
    "classical": "Classical",
    "country": "Country",
    "latin": "Latin",
    "reggae": "Reggae",
    "k-pop": "K-Pop",
    "j-pop": "J-Pop",
}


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


def map_genres(spotify_genres: list[str]) -> str:
    """Reduce a list of raw Spotify genres to one master bucket name."""
    if not spotify_genres:
        return "General"
    counts: dict[str, int] = {}
    for sg in spotify_genres:
        lower = sg.lower()
        for substring, master in GENRE_MAP.items():
            if substring in lower:
                counts[master] = counts.get(master, 0) + 1
    if not counts:
        return "General"
    return max(counts, key=lambda k: counts[k])


class DiscoveryEngine:
    def __init__(self) -> None:
        self.sp = get_spotify_client()
        self.state = self._load_state()
        self.playlist_cache: dict[str, str] = {}

    # ---- state ----
    def _load_state(self) -> dict:
        if config.SPOTIFY_DISCOVERY_STATE.exists():
            try:
                return json.loads(
                    config.SPOTIFY_DISCOVERY_STATE.read_text(encoding="utf-8")
                )
            except json.JSONDecodeError as exc:
                logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)
        return {"processed_artists": {}, "playlists": {}}

    def _save_state(self) -> None:
        config.SPOTIFY_DISCOVERY_STATE.write_text(
            json.dumps(self.state, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )

    # ---- inputs ----
    def get_local_artists(self) -> dict[str, str]:
        """Return ``{artist_lower: language}`` from every on-disk layout.

        The project has moved through several folder layouts, so artists are
        read from (1) a flat layout (immediate children of SORTED_ROOT),
        (2) the two-level ``<Language>/<Artist>`` layout, and (3) the tags of
        files that did not fit either folder layout.
        """
        artists: dict[str, str] = {}
        if not config.SORTED_ROOT.exists():
            return artists

        # Flat layout: immediate children of SORTED_ROOT are artists.
        for child in sorted(config.SORTED_ROOT.iterdir()):
            if child.is_dir() and child.name not in config.SKIP_DIRNAMES:
                artists[child.name.lower()] = "flat"

        # Two-level layout: SORTED_ROOT/<Language>/<Artist>/... .
        for lang_dir in sorted(config.SORTED_ROOT.iterdir()):
            if lang_dir.is_dir() and lang_dir.name not in config.SKIP_DIRNAMES:
                for artist_dir in sorted(lang_dir.iterdir()):
                    if artist_dir.is_dir():
                        artists[artist_dir.name.lower()] = lang_dir.name

        # Tag-based layout: files that do not fit a folder layout carry their
        # own artist from the tags.
        try:
            from mutagen.easyid3 import EasyID3
            from mutagen.flac import FLAC
        except ImportError:
            return artists

        for root, dirs, files in os.walk(config.SORTED_ROOT):
            dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
            for f in files:
                if not f.lower().endswith((".mp3", ".flac", ".m4a")):
                    continue
                path = Path(root) / f
                try:
                    if path.suffix.lower() == ".mp3":
                        audio = EasyID3(path)
                    elif path.suffix.lower() == ".flac":
                        audio = FLAC(path)
                    else:
                        continue
                except Exception:
                    continue
                artist = (audio.get("artist") or [None])[0]
                if artist and artist.lower() not in artists:
                    artists[artist.lower()] = "tag"
        return artists

    def get_spotify_listen_list(self) -> set[str]:
        """Return a deduped lower-cased set of artist names the user listens to."""
        logging.info("Building Spotify listen list...")
        listen: set[str] = set()

        for term in ("short_term", "medium_term", "long_term"):
            logging.info(f"  fetching top artists ({term})")
            try:
                results = self.sp.current_user_top_artists(limit=50, time_range=term)
                for a in results["items"]:
                    listen.add(a["name"].lower())
            except Exception as exc:  # noqa: BLE001
                logging.warning(f"  [warn] top_artists {term}: {exc}")

        logging.info("  sampling liked songs")
        try:
            results = self.sp.current_user_saved_tracks(limit=50)
            while results and len(listen) < 500:
                for item in results["items"]:
                    for a in item["track"]["artists"]:
                        listen.add(a["name"].lower())
                if results["next"]:
                    results = self.sp.next(results)
                else:
                    break
        except Exception as exc:  # noqa: BLE001
            logging.warning(f"  [warn] saved_tracks: {exc}")

        logging.info(f"Listen list: {len(listen)} unique artists.")
        return listen

    # ---- playlist ----
    def get_or_create_playlist(self, name: str) -> str:
        if name in self.playlist_cache:
            return self.playlist_cache[name]

        results = self.sp.current_user_playlists()
        while results:
            for item in results["items"]:
                if item["name"].strip().lower() == name.strip().lower():
                    self.playlist_cache[name] = item["id"]
                    return item["id"]
            if results["next"]:
                results = self.sp.next(results)
            else:
                break

        try:
            logging.info(f"Creating genre playlist: {name}")
            user_id = get_current_user_id(self.sp)
            pl = self.sp.user_playlist_create(
                user_id, name,
                public=False,
                description="Sonic Phoenix discovery sync",
            )
            self.playlist_cache[name] = pl["id"]
            return pl["id"]
        except Exception as exc:  # noqa: BLE001
            logging.error(f"  [CRITICAL] cannot create playlist '{name}': {exc}")
            logging.error(
                "\n" + "=" * 60 + "\n"
                "Spotify blocked playlist creation. To fix:\n"
                "  1. https://developer.spotify.com/dashboard\n"
                "  2. Open your app → 'Users and Access'\n"
                "  3. Add your Spotify account email\n"
                "  4. Re-run this script.\n"
                "OR manually create an empty playlist named exactly:\n"
                f"     {name}\n"
                + "=" * 60 + "\n"
            )
            raise SystemExit("Discovery sync halted: Spotify permission block.")

    # ---- main ----
    def run_sync(self) -> None:
        logging.info("--- Phase 6E: Discovery sync ---")
        config.require_music_root()
        config.ensure_dirs()

        local_artists = self.get_local_artists()
        spotify_artists = self.get_spotify_listen_list()

        intersection = [name for name in local_artists if name in spotify_artists]
        logging.info(f"Intersection: {len(intersection)} high-interest artists.")

        for artist_name in intersection:
            status = self.state["processed_artists"].get(artist_name)
            if (
                status
                and status != "no_tracks"
                and not (isinstance(status, str) and status.startswith("error"))
            ):
                continue

            lang = local_artists[artist_name]
            logging.info(f"Processing {artist_name} ({lang})")

            try:
                results = self.sp.search(
                    q=f"artist:{artist_name}", type="artist", limit=1
                )
                items = results["artists"]["items"]
                if not items:
                    logging.warning(f"  [miss] not on Spotify: {artist_name}")
                    self.state["processed_artists"][artist_name] = "not_found"
                    continue

                artist_obj = items[0]
                genre = map_genres(artist_obj.get("genres", []))
                playlist_name = f"Essentials — {lang} — {genre}"

                logging.info(f"  [search] favorites for {artist_name}")
                search_results = self.sp.search(
                    q=f'artist:"{artist_name}"', type="track", limit=10
                )
                track_uris = [t["uri"] for t in search_results["tracks"]["items"]]
                if not track_uris:
                    logging.warning(f"  [no tracks] {artist_name}")
                    self.state["processed_artists"][artist_name] = "no_tracks"
                    continue

                pl_id = self.get_or_create_playlist(playlist_name)
                if pl_id:
                    self.sp.playlist_add_items(pl_id, track_uris)
                    logging.info(
                        f"  [synced] +{len(track_uris)} → '{playlist_name}'"
                    )
                    self.state["processed_artists"][artist_name] = {
                        "status": "synced",
                        "playlist": playlist_name,
                    }
            except Exception as exc:  # noqa: BLE001
                logging.error(f"  [error] {artist_name}: {exc}")
                self.state["processed_artists"][artist_name] = f"error: {exc}"
            finally:
                # Terminal states (not_found, no_tracks, error) are persisted
                # here so every path through the loop writes state.
                self._save_state()
                time.sleep(0.5)

        logging.info("--- Discovery sync complete ---")


def main() -> None:
    _setup_logger()
    DiscoveryEngine().run_sync()


if __name__ == "__main__":
    main()
