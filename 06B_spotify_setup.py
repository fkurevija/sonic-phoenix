"""
Sonic Phoenix Engine Documentation
=============================================================================
"""

# PHASE 6: Spotify Synchronization (Internal Phase 15.2)
# Purpose: Authenticate with Spotify API and sync local music library to Spotify playlists.
#
# REQUIRES:
#   pip install spotipy
#
# SETUP:
#   1. Go to https://developer.spotify.com/dashboard
#   2. Create an App → set Redirect URI to http://localhost:8888/callback
#   3. Copy your Client ID and Client Secret below (or set as env vars)

import os
import json
from pathlib import Path
import spotipy
from spotipy.oauth2 import SpotifyOAuth

# ---------------------------------------------------------------------------
# CONFIGURATION — fill these in OR set as environment variables
# ---------------------------------------------------------------------------
CLIENT_ID     = os.environ.get("SPOTIFY_CLIENT_ID", "PASTE_YOUR_CLIENT_ID_HERE")
CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "PASTE_YOUR_CLIENT_SECRET_HERE")
REDIRECT_URI  = "http://127.0.0.1:8888/callback"

# Scopes needed: read library, create/modify playlists
SCOPES = (
    "user-library-read "
    "user-library-modify "
    "playlist-read-private "
    "playlist-read-collaborative "
    "playlist-modify-public "
    "playlist-modify-private "
    "user-top-read "
    "user-follow-read "
    "user-library-read "
    "user-read-private "
    "user-read-email"
)

MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR   = MUSIC_ROOT / ".data"
CACHE_FILE = DATA_DIR / ".spotify_token_cache"

# ---------------------------------------------------------------------------
# AUTH
# ---------------------------------------------------------------------------
def get_spotify_client() -> spotipy.Spotify:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    auth_manager = SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        scope=SCOPES,
        cache_path=str(CACHE_FILE),
        open_browser=True,   # auto-opens your browser for the auth URL
    )

    sp = spotipy.Spotify(auth_manager=auth_manager)
    return sp

# ---------------------------------------------------------------------------
# VERIFICATION
# ---------------------------------------------------------------------------
def verify_auth():
    print("--- Phase 15.2: Spotify Authentication Setup ---")

    if "PASTE_YOUR" in CLIENT_ID:
        print("\n[ERROR] You haven't set your credentials yet!")
        print("Either edit this file and replace PASTE_YOUR_CLIENT_ID_HERE / PASTE_YOUR_CLIENT_SECRET_HERE,")
        print("or set environment variables before running:")
        print("  $env:SPOTIFY_CLIENT_ID     = 'your_client_id'")
        print("  $env:SPOTIFY_CLIENT_SECRET = 'your_client_secret'")
        return None

    print("\nConnecting to Spotify... your browser will open for authorization.")
    print("(First-time only — token is cached after this.)\n")

    try:
        sp = get_spotify_client()
        me = sp.current_user()
        print(f"[OK] Authenticated as: {me['display_name']} ({me['id']})")
        print(f"     Followers: {me['followers']['total']}")

        playlists = sp.current_user_playlists(limit=5)
        print(f"\n[OK] Found {playlists['total']} playlists. Sample:")
        for pl in playlists['items']:
            track_count = (pl.get('tracks') or {}).get('total', '?')
            print(f"     - {pl['name']} ({track_count} tracks)")

        print("\nSetup complete! Token cached at:", CACHE_FILE)
        return sp

    except Exception as e:
        print(f"\n[ERROR] {e}")
        print("Check your Client ID, Secret, and that the Redirect URI in your Spotify Dashboard")
        print("matches exactly: http://localhost:8888/callback")
        return None

if __name__ == "__main__":
    verify_auth()
