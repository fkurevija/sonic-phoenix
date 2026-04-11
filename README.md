# Sonic Phoenix

A reproducible, resumable, language-agnostic pipeline for turning a chaotic folder of audio files into a clean `Language/Artist/Album/Artist - Title.ext` library with correct ID3 tags, embedded cover art, and synchronised lyrics — and optionally pushing the result into Spotify playlists.

The pipeline is broken up into six phases numbered `01`–`06`. Each phase is a series of small, independent scripts that write their state to disk so you can stop, inspect, edit, and resume at any point without redoing work.

---

## Table of contents

1. [What this does](#what-this-does)
2. [Requirements](#requirements)
3. [Install](#install)
4. [Configure](#configure)
5. [Optional: language hint files](#optional-language-hint-files)
6. [Running the pipeline](#running-the-pipeline)
7. [Phase-by-phase reference](#phase-by-phase-reference)
8. [Utility scripts](#utility-scripts)
9. [Data files produced](#data-files-produced)
10. [Troubleshooting](#troubleshooting)
11. [Design notes](#design-notes)

---

## What this does

Given a pile of audio files (MP3/FLAC/M4A/WAV/OGG/WMA/AAC/OPUS) scattered across an arbitrary folder tree, the pipeline will:

1. **Deduplicate** bit-for-bit via SHA-256 (never deletes — stages duplicates for review).
2. **Identify** every track by acoustic fingerprint via [shazamio](https://github.com/shazamio/ShazamIO), ignoring any existing junk tags.
3. **Classify** each track's language using [langdetect](https://github.com/Mimino666/langdetect) plus optional per-language hint files you control.
4. **Organise** everything into `<SORTED_ROOT>/<Language>/<Artist>/<Album>/<Artist> - <Title>.<ext>`.
5. **Enrich** the library by fetching canonical metadata from the iTunes Search API, synchronised lyrics from [LrcLib](https://lrclib.net), and embedding 1000×1000 cover art.
6. **Sync** the finalised local library up to Spotify as either a full mirror playlist or a curated set of per-genre "Essentials" playlists cross-referenced against your actual listening history.

No part of the pipeline assumes any particular language. Drop a JSON file per language you care about into `config/language_hints/` and the pipeline routes into those buckets automatically.

---

## Requirements

- **Python 3.12.** Python 3.13+ will not work today: the `shazamio-core` wheel does not yet publish binaries for 3.13, and the source build needs Rust. Python 3.10 and 3.11 will work if you downgrade `langdetect`, but 3.12 is the supported target.
- **~2 GB of free disk** for the Shazam cache, the metadata catalog, cover art thumbnails, and Duplicates_Staging.
- **(Optional) FFmpeg** on `PATH`. Shazam only needs it to decode non-MP3 containers (FLAC/M4A/OPUS). If you don't have it globally, drop a portable build at `<MUSIC_ROOT>/ffmpeg/` and the pipeline will pick it up automatically.
- **(Optional) A Spotify developer app** if you want Phase 6. See [Phase 6: Spotify](#phase-6-spotify-sync) below.

---

## Install

### 1. Clone the repo into your music folder

The zero-config layout the defaults expect is `<MUSIC_ROOT>/sonic-phoenix/`. You don't have to follow it — every path is overridable via environment variables — but it's the shortest path to running.

```bash
cd /path/to/your/music      # whatever you want MUSIC_ROOT to be
git clone https://github.com/<you>/sonic-phoenix.git
cd sonic-phoenix
```

### 2. Create a Python 3.12 virtual environment

```bash
# macOS / Linux
python3.12 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Windows (cmd)
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
```

Verify:

```bash
python --version     # should print Python 3.12.x
```

### 3. Install Python dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

The heavy dependency is `shazamio-core` (a Rust binary wheel). If pip tries to build it from source you are not on Python 3.12 — stop and fix the interpreter.

---

## Configure

All configuration lives in environment variables. The only one you are **required** to set is `MUSIC_ROOT`.

### 1. Copy the env template

```bash
# macOS / Linux
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

### 2. Edit `.env`

Minimum:

```bash
MUSIC_ROOT=/absolute/path/to/your/music
```

On Windows you can use forward OR back slashes: `MUSIC_ROOT=C:/Users/you/Music` and `MUSIC_ROOT=C:\Users\you\Music` both work.

Everything else is optional. See [`.env.example`](./.env.example) for the full list with inline documentation.

### 3. Verify the config

```bash
python config.py
```

Prints a summary of every resolved path and tells you whether Spotify credentials were picked up. If `MUSIC_ROOT` points somewhere that doesn't exist, the individual scripts will fail loudly via `config.require_music_root()` — not silently.

### 4. `.env` is gitignored

The repo ships with a `.gitignore` that excludes `.env`, `.venv/`, `.data/`, `Sorted/`, `Duplicates_Staging/`, and the Spotify token cache. You cannot accidentally commit credentials or your music.

---

## Optional: language hint files

The pipeline's language classifier uses `langdetect` by default, which does fine on obvious cases (English titles → English, Spanish titles → Spanish) but has a well-known failure mode: **Latin-script transliterations of non-Latin-script languages** (Hindi/Urdu/Punjabi written with English letters) get classified as English.

The fix is an explicit per-language hint file. Every file at `config/language_hints/<Language>.json` is loaded automatically. The filename (without `.json`) is the target folder name under `SORTED_ROOT`.

**This is how you add a new language.** It's the single user-facing extension point.

### Starter templates

Example files ship under [`config/language_hints/examples/`](./config/language_hints/examples/):

- `English.json` — template for any Latin-script language
- `Hindi.json` — the transliterated-Hindi use case the system was built for
- `Spanish.json` — a second Latin-script example to show the pattern
- `merge_groups.json` — optional, consumed by `03F --merge-languages`
- `genres.json` — optional, consumed by `05C_confidence_auditor`

To activate any of them, copy them one directory up (out of `examples/`):

```bash
cp config/language_hints/examples/English.json config/language_hints/English.json
cp config/language_hints/examples/Hindi.json   config/language_hints/Hindi.json
```

Then edit your copies. The full field reference lives in [`config/language_hints/examples/README.md`](./config/language_hints/examples/README.md).

> **Language-agnostic by construction.** There is nothing Hindi- or English-specific in the Python code. If you only care about French and Japanese, ship only `French.json` and `Japanese.json` — the pipeline will produce `Sorted/French/` and `Sorted/Japanese/` folders and nothing else.

---

## Running the pipeline

The scripts are designed to be run in order. Each one is an independent Python file that imports `config` and picks up its inputs from disk, so you can absolutely stop after any phase, inspect the intermediate state under `<MUSIC_ROOT>/.data/`, fix anything by hand, and resume.

### The happy path (minimal run)

For a first-time run against a fresh pile of audio files, the minimum sequence that gets you from chaos to a clean sorted library is:

```bash
# Phase 1 — identify everything via acoustic fingerprint
python 01A_extract_metadata.py
python 01D_shazam_all_files.py       # long-running; resumable

# Phase 2 — classify by language and build the hash catalog
python 02A_catalog_music.py
python 02D_organize_music.py          # physically moves files into Sorted/<Lang>/<Artist>/

# Phase 3 — audit and re-sort
python 03A_consolidate_by_artist.py
python 03D_titanium_resort.py         # requires config/language_hints/*.json

# Phase 4 — enrich with tags, lyrics, cover art
python 04I_polish_and_enrich_v6.py

# Phase 5 — finalise the master catalog
python 05I_finalize_catalog.py
```

That's it. You now have a clean library under `<SORTED_ROOT>/` and a read-only catalog at `<DATA_DIR>/final_catalog.json`.

### Optional extras

- If you want to dedupe site-branded or junk files before enrichment: `05D_force_delete_residue.py`, `05F_final_scrub.py`.
- If you want empty-folder cleanup mid-pipeline: `05E_final_cleanup.py`, `05H_final_vacuum.py`.
- If you want to push everything to Spotify: see [Phase 6: Spotify](#phase-6-spotify-sync) below.
- If you want deep art fetch (1000×1000 HD): `04F_deep_art_sync.py`.

### The historical / kitchen-sink path

Phases 1–5 each have multiple script versions that represent the evolution of the project. The `01A`–`01E`, `04A`–`04I`, and `05A`–`05I` scripts are a chronological record: running any one of them in order from A→Z reproduces the full history that got us to `04I` (the canonical enrichment script). **Reading them in order is by far the fastest way to understand why the project does what it does**, but you do not need to run every one. The "happy path" above is the canonical sequence.

Every script has a docstring at the top marked with one of three statuses:

- **CANONICAL** — the recommended version. Run this.
- **HISTORICAL** — an earlier iteration kept for reference. Safe to skip.
- **UTILITY** — standalone tool, not part of the main flow.
- **DESTRUCTIVE UTILITY** — removes files. Read the docstring before running.

---

## Phase-by-phase reference

### Phase 1 — Discovery & identification

| Script | Status | What it does |
|---|---|---|
| [`01A_extract_metadata.py`](./01A_extract_metadata.py) | HISTORICAL | Pulls ID3 tags via mutagen. Useful as a quick sanity scan of what your files claim to contain, but the tags are usually junk on a pile of pirated MP3s. |
| [`01B_shazam_identify.py`](./01B_shazam_identify.py) | HISTORICAL | Smoke test for shazamio — identifies a single file. |
| [`01C_shazam_by_hash.py`](./01C_shazam_by_hash.py) | HISTORICAL | Hash-keyed Shazam cache. Predecessor to `01D`. |
| [`01D_shazam_all_files.py`](./01D_shazam_all_files.py) | **CANONICAL** | 20-way concurrent Shazam over the whole library. Resumable. Writes to `.data/shazam_final_results.json`. This is the script you actually run. |
| [`01E_test_matching.py`](./01E_test_matching.py) | UTILITY | Diagnostics for fuzzy string matching. Handy when debugging why an artist didn't match. |

### Phase 2 — Consolidation & initial sort

| Script | Status | What it does |
|---|---|---|
| [`02A_catalog_music.py`](./02A_catalog_music.py) | **CANONICAL** | Builds `catalog.json` with one entry per file: `{hash, tags, language, source}`. Uses langdetect for language classification. |
| [`02B_analyze_catalog.py`](./02B_analyze_catalog.py) | UTILITY | Prints human-readable stats over the catalog (tracks per language, duplicates, etc). Read-only. |
| [`02C_organize_files.py`](./02C_organize_files.py) | HISTORICAL | Early prototype mover. Superseded by `02D`. |
| [`02D_organize_music.py`](./02D_organize_music.py) | **CANONICAL** | Physically moves every file into `<SORTED_ROOT>/<Lang>/<Artist>/`. Stages duplicates into `Duplicates_Staging/` instead of deleting. |

### Phase 3 — Hierarchical audit & re-sort

| Script | Status | What it does |
|---|---|---|
| [`03A_consolidate_by_artist.py`](./03A_consolidate_by_artist.py) | **CANONICAL** | Merges feature-credited artist folders into their canonical parent (e.g. "Akon feat Eminem" → "Akon"). Reads overrides from `config/language_hints/artist_map.json`. |
| [`03B_master_audit_sort.py`](./03B_master_audit_sort.py) | **CANONICAL** | Hint-driven audit pass. Flags orphans, empty folders, and site-branded files. Requires `config/language_hints/*.json`. |
| [`03C_high_confidence_resort.py`](./03C_high_confidence_resort.py) | HISTORICAL | Re-evaluates low-confidence classifications against the hash catalog. |
| [`03D_titanium_resort.py`](./03D_titanium_resort.py) | **CANONICAL** | Final structural enforcement. Uses hint files' `artists`, `dna`, `keywords`, and `lang_codes` to hard-route every remaining ambiguous artist to a language. |
| [`03E_scan_remnants.py`](./03E_scan_remnants.py) | UTILITY | Sweeps `MUSIC_ROOT` for unprocessed leftovers not under `Sorted/`. |
| [`03F_reorganize_binary.py`](./03F_reorganize_binary.py) | UTILITY | Resolves byte-level hash mismatches. With `--merge-languages` it unifies adjacent language buckets per `merge_groups.json`. |
| [`03G_diagnose_shankar.py`](./03G_diagnose_shankar.py) | HISTORICAL | Targeted debugger for feature-credit parsing edge cases. Named after the Bollywood trio Shankar-Ehsaan-Loy, which was the original test case. |

### Phase 4 — Enrichment (tags, lyrics, cover art)

| Script | Status | What it does |
|---|---|---|
| [`04A_enrich_library.py`](./04A_enrich_library.py) | HISTORICAL | First iteration of the enricher. |
| [`04B_enrich_library_v2.py`](./04B_enrich_library_v2.py) | HISTORICAL | v2 with structured API error handling. |
| [`04C_polish_library.py`](./04C_polish_library.py) | HISTORICAL | Tightens enrichment bounds and artwork dimension minimums. |
| [`04D_fetch_lyrics.py`](./04D_fetch_lyrics.py) | HISTORICAL | Standalone Lyrics.ovh wrapper. Superseded by LrcLib in `04I`. |
| [`04E_art_decorator.py`](./04E_art_decorator.py) | HISTORICAL | Standalone ID3 APIC image embedder. |
| [`04F_deep_art_sync.py`](./04F_deep_art_sync.py) | UTILITY | Deep art rescue — forces 1000×1000 fetch when the normal pass failed. Run this if your library has sporadic missing cover art after `04I`. |
| [`04G_polish_and_enrich.py`](./04G_polish_and_enrich.py) | HISTORICAL | Master enricher, v3. |
| [`04H_polish_and_enrich_v5.py`](./04H_polish_and_enrich_v5.py) | HISTORICAL | v5 with strict subset matcher. |
| [`04I_polish_and_enrich_v6.py`](./04I_polish_and_enrich_v6.py) | **CANONICAL / CROWN JEWEL** | The one you run. iTunes country rotation, HTTP 429/403 backoff, synchronised lyrics via LrcLib, optional Pillow-based APIC embedding, strict subset matcher. |

### Phase 5 — Cleaning & finalisation

| Script | Status | What it does |
|---|---|---|
| [`05A_repair_json.py`](./05A_repair_json.py) | UTILITY | Fixes trailing-comma / truncation corruption in the JSON data stores. Run if a prior script was killed mid-write. |
| [`05B_sanitize_results_json.py`](./05B_sanitize_results_json.py) | UTILITY | Strips junk tags (e.g. "featuring 47 people") before the final migration. |
| [`05C_confidence_auditor.py`](./05C_confidence_auditor.py) | UTILITY | Confidence-scored audit over the classified library. Uses `config/language_hints/genres.json` to rank suspicious classifications. Read-only. |
| [`05D_force_delete_residue.py`](./05D_force_delete_residue.py) | **DESTRUCTIVE UTILITY** | Hard-purges site-branded MP3s matching a denoise pattern. Read the docstring first. |
| [`05E_final_cleanup.py`](./05E_final_cleanup.py) | UTILITY | Bottom-up empty-folder vacuum. Never touches the root or per-language tops. |
| [`05F_final_scrub.py`](./05F_final_scrub.py) | **DESTRUCTIVE UTILITY** | Nuclear scrub of garbage extensions and fragment files. Skips the `Sorted/` subtree entirely. |
| [`05G_final_migration.py`](./05G_final_migration.py) | HISTORICAL | Final migration engine that writes ID3 tags before moving. Superseded by `04I`'s in-place enrichment. |
| [`05H_final_vacuum.py`](./05H_final_vacuum.py) | UTILITY | Zero-remnant vacuum for a specific language bucket (defaults to "Rescued"). |
| [`05I_finalize_catalog.py`](./05I_finalize_catalog.py) | **CANONICAL** | Writes `.data/final_catalog.json`, the read-only master catalog. Three-tier classification (ID3 → Shazam → filename fallback). Run this as the last step of the main pipeline. |

### Phase 6: Spotify sync

Entirely optional. Skip the whole phase if you just want a clean local library.

| Script | Status | What it does |
|---|---|---|
| [`06A_yt_music_setup.py`](./06A_yt_music_setup.py) | HISTORICAL | Early YouTube Music experiment. Kept for anyone who prefers YT Music. Not part of the main flow. |
| [`06B_spotify_setup.py`](./06B_spotify_setup.py) | **CANONICAL** | First Phase 6 script — completes the Spotify OAuth handshake and caches the token. Run once. |
| [`06C_spotify_backup.py`](./06C_spotify_backup.py) | **CANONICAL** | Snapshots every playlist you own into `.data/spotify_backups/`. Run before 06D/06E so you have a rollback path. |
| [`06D_spotify_sync_engine.py`](./06D_spotify_sync_engine.py) | **CANONICAL** | Mirrors `<SORTED_ROOT>/<Lang>/` into a "Local Library — <Lang>" playlist per language. Resumable. |
| [`06E_spotify_discovery_sync.py`](./06E_spotify_discovery_sync.py) | **CANONICAL / CROWN JEWEL** | Cross-references your local artists with your actual Spotify listening history and auto-generates per-genre "Essentials — <Lang> — <Genre>" playlists for the intersection. |

#### Setting up Spotify

1. Go to https://developer.spotify.com/dashboard and create an app.
2. In the app settings, add this exact **Redirect URI**:
   ```
   http://127.0.0.1:8888/callback
   ```
3. Copy the Client ID and Client Secret into your `.env`:
   ```
   SPOTIFY_CLIENT_ID=your_client_id
   SPOTIFY_CLIENT_SECRET=your_client_secret
   ```
4. Run `python 06B_spotify_setup.py`. Your browser opens, you approve the scopes, the script confirms and caches the token at `.data/.spotify_token_cache`.
5. From then on every other `06*` script will pick up the cached token silently.

If `06D` or `06E` return a 403 on playlist creation, your app is in Spotify's "Development Mode" and needs the user explicitly added under "Users and Access" in the Dashboard. The scripts print the exact fix message.

---

## Utility scripts

Tools that live at the repo root, not part of a numbered phase.

| Script | Status | Purpose |
|---|---|---|
| [`absolute_zero_sort.py`](./absolute_zero_sort.py) | UTILITY | Final-pass classifier for `Sorted/Unidentified/Audit_Needed/`. Hint-driven. Deletes the Unidentified tree after moving what it can. |
| [`common_sense_sort.py`](./common_sense_sort.py) | UTILITY | Non-destructive sibling of `absolute_zero_sort`. Moves what it can but leaves `Unidentified/` intact so you can inspect what's left. |
| [`total_scrub.py`](./total_scrub.py) | **DESTRUCTIVE UTILITY** | Deletes every top-level folder under `MUSIC_ROOT` that is not in the protected set. Only run when you are 100% done and only want the finalised library to remain. |
| [`format_and_rename_project.py`](./format_and_rename_project.py) | HISTORICAL | One-shot bootstrap that renamed the original scripts to their phase-prefixed form. Running it today just prints the phase table. |
| [`spotify_auth.py`](./spotify_auth.py) | LIBRARY | Shared Spotipy OAuth helper imported by every `06*` script. Not runnable on its own. |
| [`config.py`](./config.py) | LIBRARY | Single source of truth for every path, tuning knob, and environment variable. Import only. Running `python config.py` prints a config summary. |

---

## Data files produced

All working state lives under `<DATA_DIR>` (default `<MUSIC_ROOT>/.data/`). Every file here is regenerable — safe to delete if you want to start over.

| File | Written by | Purpose |
|---|---|---|
| `metadata_catalog.json` | `01A` | ID3 tag dump per file (pre-Shazam) |
| `shazam_final_results.json` | `01D` | Acoustic identification for every file |
| `shazam_hash_results.json` | `01C` | Hash-keyed Shazam cache |
| `catalog.json` | `02A` | Master SHA-256 catalog with language classification |
| `enrichment_report.json` | `04I` | Per-file enrichment status |
| `mismatch_report.json` | `04I` | Files where iTunes returned a mismatched track |
| `final_catalog.json` | `05I` | Read-only master catalog |
| `confidence_report.json` | `05C` | Audit confidence scores |
| `.spotify_token_cache` | `06B` | Cached OAuth token (gitignored) |
| `spotify_sync_state.json` | `06D` | Resumable per-file sync state |
| `discovery_sync_state.json` | `06E` | Resumable per-artist discovery state |
| `spotify_backups/` | `06C` | Rollback snapshot of every Spotify playlist |
| `spotify_sync.log` | `06D` | Full sync log |
| `discovery_sync.log` | `06E` | Discovery sync log |

---

## Troubleshooting

**`shazamio-core` fails to install / "no matching wheel".**
You are not on Python 3.12. `python --version` inside your activated venv should say `3.12.x`. Recreate the venv with `py -3.12 -m venv .venv`.

**Shazam returns HTTP 429.**
Drop `SHAZAM_CONCURRENCY` in your `.env` to `5` or `10` and rerun `01D`. The script is resumable — it skips anything already identified.

**iTunes returns HTTP 403.**
`ITUNES_COUNTRIES=US,GB,AU,CA` — add more countries to rotate through. `04I` already retries with backoff.

**`[config] MUSIC_ROOT does not exist`.**
Your `.env` is not being read, or `MUSIC_ROOT` is set to a path that doesn't exist. `python config.py` will tell you exactly which path it tried.

**Every artist ends up under "English".**
You need `config/language_hints/*.json` files for the languages you care about. Out of the box langdetect can only tell apart actual script families — transliterated Hindi, romanised Japanese, and similar cases need hints. Copy `config/language_hints/examples/` templates and edit.

**Spotify 403 when creating a playlist.**
Your developer app is in Development Mode. Go to the Spotify Dashboard → your app → Users and Access → add your Spotify account email. Then rerun.

**Files are "missing" after a run.**
Nothing is ever deleted by the canonical pipeline. Check `Duplicates_Staging/` first — that is where duplicates go to wait for your review.

---

## Design notes

- **Resumable by construction.** Every long-running script writes state to disk after each unit of work and picks up where it left off on the next run. You can kill `01D`, `04I`, `06D`, `06E` at any point with Ctrl-C without losing progress.
- **Nothing is deleted without permission.** The canonical pipeline (01–04, 05I, 06) only moves files. Deletions are gated behind explicit `05D`, `05F`, `absolute_zero_sort`, `total_scrub` which are each marked **DESTRUCTIVE UTILITY** in their docstrings.
- **Single source of truth for config.** Everything that's user-tunable is in `config.py`, which reads from environment variables (optionally via `.env`). No magic constants hidden in individual scripts.
- **No credentials in code.** Spotify keys come from env vars only. A `grep` for client IDs across the repo returns zero hits — the only place they can possibly live is your local `.env` which is gitignored.
- **Language-agnostic.** Zero hardcoded language names anywhere in the Python. All language knowledge is loaded at runtime from `config/language_hints/*.json`.
- **Script status is documented inline.** Every `.py` file's top-of-file docstring begins with a `Status:` line (CANONICAL / HISTORICAL / UTILITY / DESTRUCTIVE UTILITY) and a `Run if:` line. You do not need to read the code to know whether to run a script.

---

## License

No license file is currently shipped — treat this as personal-use software unless you hear otherwise from the repo owner.
