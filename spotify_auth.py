"""
=============================================================================
Sonic Phoenix — Shared Spotify authentication helper
=============================================================================

This module exists for two reasons:

1. **Python import hygiene.** The Phase 6 scripts are named ``06B_…``,
   ``06C_…``, ``06D_…`` so that their execution order is obvious in a file
   listing. Unfortunately Python will not ``import 06B_spotify_setup`` — the
   leading digit is a syntax error. So we expose ``get_spotify_client()``
   and friends from a sibling module with a plain identifier name, and any
   script that needs a client just does ``from spotify_auth import
   get_spotify_client``.

2. **Single code path for auth.** Every phase-6 script used to open its own
   ``SpotifyOAuth`` instance with slightly different scopes. Consolidating
   them here means the user authenticates once, the OAuth token gets cached
   in ``config.SPOTIFY_TOKEN_CACHE``, and every subsequent script reuses it.

Usage
-----
    from spotify_auth import get_spotify_client

    sp = get_spotify_client()
    me = sp.current_user()
    print(me["display_name"])

The first call pops a browser window to complete OAuth. Subsequent calls in
the same machine reuse the cached token until it expires, at which point
spotipy refreshes it automatically.
=============================================================================
"""

from __future__ import annotations

import logging

import atexit
import os

from typing import Optional

import config


def _harden_token_cache() -> None:
    """Restrict the cached OAuth token to the current user where possible."""
    path = config.SPOTIFY_TOKEN_CACHE
    try:
        if path.exists():
            path.chmod(0o600)
    except OSError as exc:
        logging.getLogger(__name__).debug("Suppressed exception", exc_info=True)


atexit.register(_harden_token_cache)


def get_spotify_client() -> "spotipy.Spotify":  # noqa: F821 — forward string ref
    """Return an authenticated ``spotipy.Spotify`` client.

    Credentials are pulled from ``config.SPOTIFY_CLIENT_ID`` /
    ``SPOTIFY_CLIENT_SECRET`` (which in turn come from the environment or
    ``.env``). Raises ``SystemExit`` with a friendly message if they are not
    set — we prefer a loud failure here over a mysterious 401 later.
    """
    # Local imports so the rest of the project can import this module even
    # when spotipy is not installed (Phase 1–5 do not need it).
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth

    client_id, client_secret, redirect_uri = config.require_spotify_credentials()

    # Make sure the cache directory exists before spotipy tries to write its
    # token file into it.
    config.SPOTIFY_TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)

    auth_manager = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scope=config.SPOTIFY_SCOPES,
        cache_path=str(config.SPOTIFY_TOKEN_CACHE),
        open_browser=True,
    )
    _harden_token_cache()
    return spotipy.Spotify(auth_manager=auth_manager)


def get_current_user_id(sp: Optional["spotipy.Spotify"] = None) -> str:  # noqa: F821
    """Return the authenticated user's Spotify ID.

    Convenience wrapper used by the playlist-creation scripts. Pass an
    existing ``sp`` client to avoid re-authenticating, or call without
    arguments and we'll create one for you.
    """
    sp = sp or get_spotify_client()
    user_id = sp.current_user()["id"]
    _harden_token_cache()
    return user_id
