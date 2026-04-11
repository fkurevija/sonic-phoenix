"""
=============================================================================
Sonic Phoenix — Phase 6B: Spotify OAuth bootstrap (CANONICAL)
=============================================================================
Status : CANONICAL — first script you run before any other Phase 6
         script. Confirms credentials, opens the browser to complete
         OAuth, and caches the token under
         ``config.SPOTIFY_TOKEN_CACHE`` for every subsequent script.
Run if : You want to enable the Spotify Phase-6 features (backup,
         playlist sync, discovery sync). Skip Phase 6 entirely if you
         only want local file organisation.

Setup checklist
---------------
1. Create a Spotify app at https://developer.spotify.com/dashboard
2. In the app settings, add this Redirect URI EXACTLY:
       http://127.0.0.1:8888/callback
   (The default; override via ``SPOTIFY_REDIRECT_URI`` in your .env if
   you have a reason to use a different one.)
3. Copy the Client ID and Client Secret into your ``.env`` file:
       SPOTIFY_CLIENT_ID=<your client id>
       SPOTIFY_CLIENT_SECRET=<your client secret>
4. Run ``python 06B_spotify_setup.py``. Your browser will open to the
   Spotify consent screen; approve it, and the script confirms by
   reading your profile and listing the first five playlists.

The actual OAuth machinery lives in ``spotify_auth.py`` so every Phase
6 script can do ``from spotify_auth import get_spotify_client`` and
share the same cached token.

This file contains NO credentials — they are read from environment
variables only. ``config.require_spotify_credentials()`` will raise a
friendly ``SystemExit`` if either is missing.
=============================================================================
"""

from __future__ import annotations

import config
from spotify_auth import get_spotify_client


def verify_auth() -> None:
    print("--- Phase 6B: Spotify authentication ---")
    config.require_music_root()
    config.ensure_dirs()
    config.require_spotify_credentials()

    print("\nConnecting to Spotify... your browser will open for authorization.")
    print("(First time only — token is cached for subsequent runs.)\n")

    try:
        sp = get_spotify_client()
        me = sp.current_user()
        print(f"[ok] authenticated as {me['display_name']} ({me['id']})")
        print(f"     followers: {me['followers']['total']}")

        playlists = sp.current_user_playlists(limit=5)
        print(f"\n[ok] found {playlists['total']} playlists. Sample:")
        for pl in playlists["items"]:
            track_count = (pl.get("tracks") or {}).get("total", "?")
            print(f"     - {pl['name']} ({track_count} tracks)")

        print(f"\n[ok] token cached at {config.SPOTIFY_TOKEN_CACHE}")
    except Exception as exc:  # noqa: BLE001
        print(f"\n[error] {exc}")
        print(
            "        Check your client ID / secret, and that the Redirect URI in\n"
            "        your Spotify Dashboard EXACTLY matches:\n"
            f"           {config.SPOTIFY_REDIRECT_URI}"
        )


if __name__ == "__main__":
    verify_auth()
