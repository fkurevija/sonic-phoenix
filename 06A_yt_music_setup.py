"""
=============================================================================
Sonic Phoenix — Phase 6A: YouTube Music auth setup (HISTORICAL)
=============================================================================
Status : HISTORICAL — early experiment with using YouTube Music as the
         streaming target instead of Spotify. The Spotify path (06B–06E)
         turned out to be more reliable for the kind of bulk-sync we
         needed, so this script is no longer part of the main pipeline.
Run if : You prefer YouTube Music over Spotify and want a starting point
         for building a YT-side sync engine.

What it does
------------
Initialises ``ytmusicapi`` using the *Browser Header* authentication
flow (OAuth requires a Google Cloud project — Browser Header is much
simpler for personal scripts). The flow is:

1. Open ``music.youtube.com`` in your browser, log in.
2. Open DevTools → Network tab, filter for ``/browse``.
3. Right-click any matching request → Copy → "Copy as fetch" or
   "Copy Request Headers".
4. Paste the copied block into this script when prompted.
5. ``ytmusicapi.setup()`` parses the headers and writes a usable
   credential file to ``DATA_DIR / browser.json``.

The script then re-authenticates using the saved file and prints the
number of playlists in your library as a smoke test.

Dependencies
------------
- ytmusicapi  (``pip install ytmusicapi``)

This is the only Sonic Phoenix script that depends on ``ytmusicapi``,
so it is left as an optional install — see requirements.txt.
=============================================================================
"""

from __future__ import annotations

import config

AUTH_FILE = config.DATA_DIR / "browser.json"


def setup_youtube_music_auth() -> None:
    print("--- Phase 6A: YouTube Music authentication ---")
    config.require_music_root()
    config.ensure_dirs()

    try:
        import ytmusicapi
        from ytmusicapi import YTMusic
    except ImportError:
        print(
            "[error] ytmusicapi not installed.\n"
            "        pip install ytmusicapi"
        )
        return

    if AUTH_FILE.exists():
        print(f"[info] using existing auth at {AUTH_FILE}")
        try:
            ytmusic = YTMusic(str(AUTH_FILE))
            playlists = ytmusic.get_library_playlists()
            print(f"[ok] authenticated; {len(playlists)} playlists in library.")
            return
        except Exception as exc:  # noqa: BLE001
            print(f"[error] auth failed: {exc}")
            print("        Delete browser.json and re-run to start over.")
            return

    print(
        "\nNo existing tokens found. Follow these steps to grab the headers:\n"
        "  1. Open Chrome/Edge/Firefox\n"
        "  2. Go to https://music.youtube.com and log in\n"
        "  3. Open DevTools (F12) → Network tab\n"
        "  4. Filter for '/browse'\n"
        "  5. Click 'Library' in the YT Music UI to trigger a request\n"
        "  6. Right-click the request → Copy → Copy as fetch (or Headers)\n"
        "  7. Paste the entire blob below and press Enter twice when done\n"
    )

    lines: list[str] = []
    print("PASTE HEADERS NOW (press Enter twice to finish):")
    while True:
        line = input()
        if not line.strip() and lines:
            break
        lines.append(line)
    raw_headers = "\n".join(lines)

    try:
        ytmusicapi.setup(filepath=str(AUTH_FILE), headers_raw=raw_headers)
        print(f"\n[ok] credentials saved to {AUTH_FILE}")

        ytmusic = YTMusic(str(AUTH_FILE))
        playlists = ytmusic.get_library_playlists()
        print(f"[verify] {len(playlists)} playlists found.")
    except Exception as exc:  # noqa: BLE001
        print(f"\n[error] setup failed: {exc}")
        print("        Make sure you copied a /browse request from the Network tab.")


if __name__ == "__main__":
    setup_youtube_music_auth()
