"""
=============================================================================
Sonic Phoenix — Central Configuration Module
=============================================================================

This module is the SINGLE SOURCE OF TRUTH for every path, constant, and tuning
knob used by the Sonic Phoenix pipeline. Every other script imports from here,
which means a new developer can clone this repo, copy ``.env.example`` to
``.env``, point it at their own music folder, and run the pipeline unchanged.

How it works
------------
1. The module first loads environment variables from a ``.env`` file if one
   exists next to this file (via ``python-dotenv``). ``python-dotenv`` is an
   optional dependency — if it is not installed, we silently fall back to
   whatever is already set in the real process environment.
2. Every path is resolved from environment variables with sensible defaults.
   The only variable you MUST set is ``MUSIC_ROOT``; everything else is
   derived from it unless you want to override it.
3. Path constants are exposed as ``pathlib.Path`` objects so downstream
   scripts get type-safe, cross-platform path handling for free.

Required environment variables
------------------------------
MUSIC_ROOT
    Absolute path to the root of the music collection you want to organise.
    Example (Windows): ``C:\\Users\\you\\Music``
    Example (macOS):   ``/Users/you/Music``
    Example (Linux):   ``/home/you/Music``

Optional environment variables (with defaults)
----------------------------------------------
SORTED_ROOT        default: ``<MUSIC_ROOT>/Sorted``
DATA_DIR           default: ``<MUSIC_ROOT>/.data``
DUPLICATES_STAGING default: ``<MUSIC_ROOT>/sonic-phoenix/Duplicates_Staging``
UNIDENTIFIED_DIR   default: ``<SORTED_ROOT>/Unidentified``
FFMPEG_BIN         default: ``<MUSIC_ROOT>/ffmpeg/bin`` (optional; only used
                   by Shazam scripts that need to decode non-MP3 formats)
SHAZAM_CONCURRENCY default: 10   (how many Shazam identify calls run in
                                  parallel — lower this if you get rate
                                  limited)
ITUNES_COUNTRIES   default: "US,GB" (comma-separated list of ITunes country
                                     codes to rotate through when enriching
                                     metadata — helps dodge rate limits)
SPOTIFY_CLIENT_ID      required ONLY for Phase 6 (Spotify sync)
SPOTIFY_CLIENT_SECRET  required ONLY for Phase 6
SPOTIFY_REDIRECT_URI   default: ``http://127.0.0.1:8888/callback``

Design notes
------------
- The module is intentionally dependency-light: it imports only the standard
  library plus an optional ``dotenv`` hook so that it can be imported by every
  script in the project without pulling in heavy runtime deps.
- Nothing in this file writes to disk. Directories are created lazily by the
  scripts that need them (``ensure_dirs()`` is a convenience helper, not a
  side effect at import time).
- Language-agnostic: the pipeline does NOT hardcode any language list. The
  langdetect library in Phase 2 will create whatever language folders your
  collection needs automatically. If you want to bias classification for a
  specific language (e.g. Bollywood / Bhangra artist names the NLP can't
  detect from Latin-script titles), drop a JSON override file under
  ``config/language_hints/`` — see README for the format.
=============================================================================
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Optional .env loader
# ---------------------------------------------------------------------------
# We try to load a .env file sitting next to this module. This is OPTIONAL:
# the pipeline works fine if the user prefers to export environment variables
# in their shell instead. If python-dotenv is not installed, we silently skip
# this step so the import never fails on a clean checkout.
_REPO_DIR = Path(__file__).resolve().parent
_ENV_FILE = _REPO_DIR / ".env"
try:  # pragma: no cover - best-effort, not critical to correctness
    from dotenv import load_dotenv  # type: ignore

    if _ENV_FILE.exists():
        load_dotenv(_ENV_FILE)
except ImportError:
    # python-dotenv not installed — parse the simple KEY=VALUE .env format
    # locally so the skill still works on a clean machine.
    if _ENV_FILE.exists():
        for _line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _key, _value = _line.split("=", 1)
            _key, _value = _key.strip(), _value.strip().strip('"').strip("'")
            os.environ.setdefault(_key, _value)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _env_path(var_name: str, default: Path) -> Path:
    """Read a path from the environment, returning ``default`` if unset.

    The returned path is always resolved to an absolute ``pathlib.Path``.
    """
    raw = os.environ.get(var_name)
    if raw is None or raw.strip() == "":
        return default
    return Path(raw).expanduser().resolve()


def _env_int(var_name: str, default: int) -> int:
    """Read an int from the environment, tolerating whitespace and bad input."""
    raw = os.environ.get(var_name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_list(var_name: str, default: list[str]) -> list[str]:
    """Read a comma-separated list from the environment."""
    raw = os.environ.get(var_name)
    if raw is None or raw.strip() == "":
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core paths
# ---------------------------------------------------------------------------
# MUSIC_ROOT is the only variable the user is REQUIRED to set. If it is
# missing we fall back to the parent of this repo folder, which is the
# expected layout when sonic-phoenix has been cloned directly into the music
# root (``<MUSIC_ROOT>/sonic-phoenix``). This is the workflow the README
# recommends and makes the zero-config experience "just work".
MUSIC_ROOT: Path = _env_path("MUSIC_ROOT", _REPO_DIR.parent)

# The destination hierarchy the pipeline builds:
#   <SORTED_ROOT>/<Language>/<Artist>/<Album>/<Artist> - <Title>.<ext>
SORTED_ROOT: Path = _env_path("SORTED_ROOT", MUSIC_ROOT / "Sorted")

# Working data: catalogs, Shazam results, enrichment caches, transient logs.
# Machine-generated and normally safe to delete between runs -- but check
# STATE_DIR first, because durable backups/state deliberately live there.
DATA_DIR: Path = _env_path("DATA_DIR", MUSIC_ROOT / ".data")

# Durable state: backups, origin maps and resumable ledgers. This directory
# must survive a DATA_DIR cache purge. Back it up before deleting DATA_DIR;
# guard_data_dir_deletion() refuses a purge that would take it with it.
STATE_DIR: Path = _env_path("STATE_DIR", DATA_DIR / "state")

# Staging area for suspected duplicates. The pipeline NEVER deletes audio;
# it only moves into this folder so the user can review and delete manually.
DUPLICATES_STAGING: Path = _env_path(
    "DUPLICATES_STAGING", _REPO_DIR / "Duplicates_Staging"
)

# Fallback destination for files Shazam could not identify. These are kept,
# not deleted, so the user can inspect them later.
UNIDENTIFIED_DIR: Path = _env_path("UNIDENTIFIED_DIR", SORTED_ROOT / "Unidentified")

# Optional: portable FFmpeg install. shazamio can use the system-wide ffmpeg
# if one is on PATH; this variable exists so developers on Windows without
# ffmpeg installed globally can drop a portable copy next to the music root
# and have the Shazam scripts pick it up automatically.
FFMPEG_BIN: Path = _env_path("FFMPEG_BIN", MUSIC_ROOT / "ffmpeg" / "bin")


# ---------------------------------------------------------------------------
# Canonical data file paths
# ---------------------------------------------------------------------------
# These are the JSON artifacts produced and consumed by the pipeline. Keeping
# the filenames centralised here means a developer can track data lineage by
# reading this one block instead of grepping scripts.

# Phase 1 — Metadata extraction (mutagen-based, pre-Shazam)
METADATA_CATALOG = DATA_DIR / "metadata_catalog.json"

# Phase 1 — Shazam acoustic identification (source of truth for tags)
SHAZAM_RESULTS = DATA_DIR / "shazam_final_results.json"
SHAZAM_HASH_RESULTS = DATA_DIR / "shazam_hash_results.json"

# Phase 2 — SHA-256 deduplication catalog
HASH_CATALOG = DATA_DIR / "catalog.json"
HASH_TIMESTAMPS = DATA_DIR / "hash_timestamps.json"

# Phase 4 — Enrichment caches and reports
ENRICHMENT_REPORT = DATA_DIR / "enrichment_report.json"
ORIGIN_MAP = STATE_DIR / "origin_map.json"
PUBLISH_REPORT = DATA_DIR / "publish_report.json"
IN_PLACE_REPORT = DATA_DIR / "in_place_enrichment_report.json"
IN_PLACE_STATE = STATE_DIR / "in_place_state.json"
TAG_BACKUP_DIR = STATE_DIR / "tag_backups"
MISMATCH_REPORT = STATE_DIR / "mismatch_report.json"

# Phase 5 — Finalised, read-only library snapshot
FINAL_CATALOG = DATA_DIR / "final_catalog.json"

# Phase 6 — Spotify sync state (resumable)
SPOTIFY_TOKEN_CACHE = DATA_DIR / ".spotify_token_cache"
SPOTIFY_SYNC_STATE = STATE_DIR / "spotify_sync_state.json"
SPOTIFY_DISCOVERY_STATE = STATE_DIR / "discovery_sync_state.json"
SPOTIFY_BACKUP_DIR = STATE_DIR / "spotify_backups"


# ---------------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------------
# Number of concurrent Shazam recogniser calls. 10 is a safe default
# on a residential connection; drop to 5–10 if you see HTTP 429 responses.
SHAZAM_CONCURRENCY: int = _env_int("SHAZAM_CONCURRENCY", 10)

# Optional fallback for files Shazam cannot identify. Requires an AcoustID
# API key and the fpcalc binary (from chromaprint). Without a key, the
# fallback is skipped silently and Shazam failures remain unchanged.
ACOUSTID_API_KEY: str = os.environ.get("ACOUSTID_API_KEY", "")

# Lidarr API — primary metadata source for in-place enrichment.
LIDARR_API_URL: str = os.environ.get("LIDARR_API_URL", "http://localhost:8686/api/v1")
# Optional host path to a Lidarr config.xml to read the API key from. Prefer
# LIDARR_API_KEY in .env; this path must not be hardcoded in a public repo.
LIDARR_CONFIG_PATH: str = os.environ.get("LIDARR_CONFIG_PATH", "")
LIDARR_INDEX_TTL_SECONDS: int = _env_int("LIDARR_INDEX_TTL_SECONDS", 3600)

# Retry policy for flaky network calls (Shazam, iTunes, LrcLib).
NETWORK_RETRY_ATTEMPTS: int = _env_int("NETWORK_RETRY_ATTEMPTS", 3)
NETWORK_TIMEOUT_SECONDS: int = _env_int("NETWORK_TIMEOUT_SECONDS", 60)
SHAZAM_RETRY_COOLDOWN_SECONDS: int = _env_int("SHAZAM_RETRY_COOLDOWN_SECONDS", 3600)
NETWORK_CACHE_DIR: Path = _env_path("NETWORK_CACHE_DIR", DATA_DIR / "network_cache")

# File-backed breaker policy, shared by the Shazam, Lidarr and iTunes callers.
CIRCUIT_BREAKER_THRESHOLD: int = _env_int("CIRCUIT_BREAKER_THRESHOLD", 5)
CIRCUIT_BREAKER_COOLDOWN_SECONDS: int = _env_int("CIRCUIT_BREAKER_COOLDOWN_SECONDS", 300)
# Ceiling for the adaptive Shazam concurrency controller.
SHAZAM_MAX_CONCURRENCY: int = _env_int("SHAZAM_MAX_CONCURRENCY", 20)

# iTunes Search API country codes we rotate through to dodge regional rate
# limits. If the first country returns a 403 we retry with the next one.
ITUNES_COUNTRIES: list[str] = _env_list("ITUNES_COUNTRIES", ["US", "GB"])

# Audio file extensions the pipeline recognises. Add or remove freely.
AUDIO_EXTENSIONS: set[str] = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".wma", ".aac", ".opus"}

# Discovery is broader than tagging: these are the only formats our tag
# writers (mutagen EasyID3/FLAC/MP4) can actually update. Enrichers must
# explicitly skip discoverable-but-untaggable files.
TAGGABLE_EXTENSIONS: set[str] = {".mp3", ".flac", ".m4a", ".mp4"}


# ---------------------------------------------------------------------------
# Spotify credentials (Phase 6 only)
# ---------------------------------------------------------------------------
# These are read lazily at import time so Phase 1–5 scripts don't fail to
# import just because the user hasn't set up Spotify yet. Phase 6 scripts
# re-check these at run-time and emit a friendly error if they're missing.
SPOTIFY_CLIENT_ID: str | None = os.environ.get("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET: str | None = os.environ.get("SPOTIFY_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI: str = os.environ.get(
    "SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"
)
SPOTIFY_SCOPES: str = (
    "user-library-read "
    "playlist-read-private "
    "playlist-modify-public "
    "playlist-modify-private "
    "user-top-read "
    "user-follow-read"
)


# ---------------------------------------------------------------------------
# Directories the pipeline should skip when walking MUSIC_ROOT
# ---------------------------------------------------------------------------
# Any folder whose name appears in this set is pruned during os.walk so the
# pipeline never tries to re-process its own working state.
SKIP_DIRNAMES: set[str] = {
    "sonic-phoenix",
    ".data",
    ".venv",
    ".venv12",
    ".git",
    ".gemini",
    ".agents",
    "__pycache__",
    "ffmpeg",
    "Duplicates_Staging",
}


# ---------------------------------------------------------------------------
# Convenience helpers
# ---------------------------------------------------------------------------
def ensure_dirs() -> None:
    """Create all standard working directories if they do not exist.

    Scripts call this at the start of ``main()`` so a fresh checkout can run
    end-to-end without the user having to pre-create folders.
    """
    for directory in (DATA_DIR, STATE_DIR, DUPLICATES_STAGING, SORTED_ROOT, UNIDENTIFIED_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def ensure_ffmpeg_on_path() -> None:
    """Prepend ``FFMPEG_BIN`` to the process PATH if the directory exists.

    shazamio invokes ffmpeg as a subprocess to decode non-MP3 audio. On
    Windows without a global ffmpeg install it is handy to drop a portable
    build at ``<MUSIC_ROOT>/ffmpeg/`` and have the pipeline inject it
    automatically.
    """
    if FFMPEG_BIN.exists():
        current = os.environ.get("PATH", "")
        ffmpeg_str = str(FFMPEG_BIN)
        if ffmpeg_str not in current:
            os.environ["PATH"] = ffmpeg_str + os.pathsep + current


def lyrics_enabled(explicit: bool | None = None) -> bool:
    """Single source for the lyric-sidecar policy: opt-in everywhere.

    CLI callers pass their explicit flag; when no flag is given the process
    environment may opt in with SONIC_PHOENIX_LYRICS=1.
    """
    if explicit is not None:
        return bool(explicit)
    return os.environ.get("SONIC_PHOENIX_LYRICS", "").strip().lower() in {
        "1", "true", "yes", "on"}


def guard_data_dir_deletion(path: Path) -> None:
    """Refuse to delete a tree that contains durable state or backups."""
    target = Path(path).resolve()
    durable = STATE_DIR.resolve()
    if target == durable or durable.is_relative_to(target):
        raise SystemExit(
            f"[config] Refusing to delete {target}: durable state lives at "
            f"{durable}. Move or back up STATE_DIR before purging caches."
        )


def require_music_root() -> Path:
    """Assert ``MUSIC_ROOT`` exists, raising a helpful error if not.

    Call this at the very top of every script's ``main()`` so misconfigured
    environments fail loudly and early instead of mysteriously later.
    """
    if not MUSIC_ROOT.exists():
        raise SystemExit(
            f"[config] MUSIC_ROOT does not exist: {MUSIC_ROOT}\n"
            f"         Set MUSIC_ROOT in your .env file or environment, "
            f"or clone this repo inside your music folder."
        )
    return MUSIC_ROOT


def require_spotify_credentials() -> tuple[str, str, str]:
    """Return ``(client_id, client_secret, redirect_uri)`` or raise."""
    if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
        raise SystemExit(
            "[config] Spotify credentials missing.\n"
            "         Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in your\n"
            "         .env file. See README.md → 'Phase 6: Spotify setup'."
        )
    return SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REDIRECT_URI


# ---------------------------------------------------------------------------
# Human-readable summary (handy for `python -m sonic_phoenix.config` style
# sanity checks)
# ---------------------------------------------------------------------------
def describe() -> str:
    lines = [
        "Sonic Phoenix configuration",
        "---------------------------",
        f"MUSIC_ROOT          : {MUSIC_ROOT}",
        f"SORTED_ROOT         : {SORTED_ROOT}",
        f"DATA_DIR            : {DATA_DIR}",
        f"STATE_DIR           : {STATE_DIR}",
        f"DUPLICATES_STAGING  : {DUPLICATES_STAGING}",
        f"UNIDENTIFIED_DIR    : {UNIDENTIFIED_DIR}",
        f"FFMPEG_BIN          : {FFMPEG_BIN} (exists: {FFMPEG_BIN.exists()})",
        f"SHAZAM_CONCURRENCY  : {SHAZAM_CONCURRENCY}",
        f"ITUNES_COUNTRIES    : {ITUNES_COUNTRIES}",
        f"Spotify configured  : {bool(SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET)}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(describe())
