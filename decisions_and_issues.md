# Decisions and Issues Log

## Initial Setup & Strategy
- **Decision:** All workspace settings, logs, and executable AI artifacts will be placed inside the repo directory or under `<DATA_DIR>` (see `config.py`). Nothing writes into the user's live music hierarchy.
- **Decision:** Deletion of any duplicate file is explicitly prohibited without user intervention. Instead, strict duplicates will be moved to a `Duplicates_Staging` folder.
- **Decision:** As a primary method to deduplicate without relying strictly on potentially altered ID3 tags, we will first capture standard file hashes (SHA-256). For files with identical hashes, only one copy is needed.

## Phase 2 Update
- **Issue:** Python 3.13 cannot install `shazamio-core` because it lacks pre-compiled wheels for this brand new python version, prompting a local Rust build that fails.
- **Decision:** User chose Option B to use an older Python version (e.g. Python 3.12) to create the environment rather than using AcoustID.
- **Pivotal Decision:** Junk ID3 metadata in the collection (e.g. "01", "SongsLover.pk") rendered the initial metadata extraction unreliable. The new strategy is to force **every single file (~7,000)** through `shazamio` acoustic fingerprinting to establish a clean source of truth, ignoring local tags entirely.
- **Strategy:** Use `shazam_all_files.py` with 20-way concurrency to identify the entire library and save to `shazam_final_results.json`.
- **Target Sorting Logic:** `<SORTED_ROOT>/<Language>/<Artist>/<Album>/<Artist> - <Title>.<ext>`

## Phase 3 Update

- **Issue:** Post-Shazam, the library still contained fragmented artist folders (e.g. `Akon feat. Eminem`, `Akon ft Snoop Dogg`, `AKON`) that represented the same primary artist but lived in separate directories.
- **Decision:** Introduce a fuzzy-matching consolidation pass (`03A_consolidate_by_artist.py`) using `difflib.SequenceMatcher` with a ≥70% similarity threshold to merge feature-artist folders into the primary artist.
- **Decision:** Maintain a hardcoded master artist standardization map inside the consolidation script to normalize canonical variations (e.g. `A.R. Rahman` vs `AR RAHMAN`, `Vishal–Shekhar` with en-dash).
- **Issue:** A significant subset of files had site-branded residue in their folder paths (`Pagalworld`, `Songs.PK`, `Mr-Jatt`, `SongsLover.pk`) that the initial sort missed.
- **Decision:** Add a site-branded residue purge step that rescues orphaned MP3s out of branded folders and re-routes them through the canonical hierarchy.
- **Decision:** Run `03D_titanium_resort.py` as the final structural enforcer, guaranteeing absolute compliance with `/Sorted/<Language>/<Artist>/<Album>/` — any file not matching the structure is re-sorted.
- **Decision:** Resolve byte-level hash mismatches for near-duplicate files via `03F_reorganize_binary.py` rather than treating them as unique tracks.

## Phase 4 Update
- **Decision:** Use a local NLP classifier (`langdetect`) to categorize tracks by language based on the clean artist/title strings produced by Shazam.
- **Decision:** Enrich metadata via the iTunes Music Search API (official artist, title, album, release date, high-resolution artwork) as the primary enrichment source — no API key required, permissive rate limits.
- **Issue:** iTunes API returned sporadic 403/rate-limit responses when queried from a single country code.
- **Decision:** Rotate queries across `US` and `GB` country codes to bypass per-region rate limits.
- **Decision:** Fetch synchronized lyrics from the LrcLib API (free, no auth) rather than paid lyrics providers.
- **Issue:** A large portion of tags contained junk patterns — website URLs (`.com`, `.pk`, `.in`), torrent-site branding (`jaynyctorrents`, `mp3zica`, `wapking`, `freshmaza`), quality markers (`128kbps`, `320kbps`, `VBR`, `HQ`, `CDRip`), and description artifacts (`official video`, `full song`, `dj remix`).
- **Decision:** Apply a regex denoise pass (14+ patterns) inside `04I_polish_and_enrich_v6.py` to strip junk before writing canonical tags.
- **Issue:** Some files had the Artist and Title fields swapped (inverted tags) due to upstream ripping tools.
- **Decision:** Detect and auto-correct inverted tags using fuzzy comparison against the Shazam ground truth.
- **Issue:** Mutagen failed to save tags on files mixing ID3v2.3 and ID3v2.4 headers.
- **Decision:** Normalize all files to a single ID3 version during the save step in `04H_polish_and_enrich_v5.py`, addressed definitively in `v6`.
- **Decision:** Embed 1000×1000px (or higher) cover art directly into ID3/FLAC tags via `04F_deep_art_sync.py`; also migrate any orphaned `folder.jpg` art from legacy directories.
- **Decision:** `04I_polish_and_enrich_v6.py` is the canonical enrichment entry point — earlier iterations (`04A`–`04H`) are retained for reference but superseded.

## Phase 5 Update

- **Issue:** The accumulated 2MB+ JSON data stores (`shazam_final_results.json`, catalog files) contained trailing commas and malformed entries after multiple append-style writes.
- **Decision:** Add `05A_repair_json.py` to sanitize data stores before any downstream merge operation.
- **Decision:** Strip residual junk metadata tags in `05B_sanitize_results_json.py` before the finalization step.
- **Decision:** Audit `langdetect` confidence intervals in `05C_confidence_auditor.py` and flag low-confidence tracks for manual review rather than silently accepting them.
- **Decision:** Hard-purge remaining site-branded residue via `05D_force_delete_residue.py` — files are moved to `Duplicates_Staging/` (never deleted), per the workspace NO-DELETE rule.
- **Decision:** Run `05H_final_vacuum.py` as the definitive end-to-end directory sweep to remove empty folders left behind by the migration.
- **Decision:** `05I_finalize_catalog.py` merges ID3 tags, Shazam results, and NLP language classification into a single `final_catalog.json`, then locks it to read-only state. This is the canonical library snapshot — downstream phases MUST read from it, not from live file scans.

## Phase 6 Update

- **Decision:** Use Spotify as the streaming backend. `06B_spotify_setup.py` uses Spotipy OAuth with a local server callback and scopes `user-top-read` and `playlist-modify-private`. (An early YouTube Music experiment was attempted and abandoned due to auth friction and inconsistent track matching; the script has been removed from the repo.)
- **Decision:** Always snapshot existing Spotify playlists (`06C_spotify_backup.py`) before any mutation — protects against accidental destruction of user-curated playlists.
- **Issue:** The Spotify Top-Tracks endpoint returned 403 responses for this account.
- **Decision:** Fall back to the Spotify Search API in `06E_spotify_discovery_sync.py` — query each local track against Search and intersect with listening history rather than pulling from Top-Tracks directly.
- **Decision:** Auto-generate genre-based "Essentials" playlists (e.g. `Hip Hop Essentials`, `Bollywood Essentials`) using a hardcoded genre mapping table, seeded by the intersection of the local library and Spotify listening history.
- **Decision:** Persist resumable sync state in `spotify_sync_state.json` and `discovery_sync_state.json` so interrupted runs can pick up where they left off without re-querying the full library.

## ClawHub Skill Update

- **Decision:** Package the pipeline's operational knowledge as a reusable AI agent skill under `ultimate-music-manager/` and publish to [ClawHub](https://clawhub.ai/) (slug: `ultimate-music-manager`).
- **Decision:** Include helper shell scripts (`preflight.sh`, `run-pipeline.sh`, `status.sh`) inside the skill bundle so they are usable both via ClawHub install and directly from the repo.
- **Decision:** Add a `PreToolUse` safety-guard hook that intercepts destructive utility scripts (`05D`, `05F`, `total_scrub`, `absolute_zero_sort`) and injects a confirmation warning into the agent context. Zero overhead on non-destructive commands.
- **Decision:** Ship reference docs (`data-files.md`, `language-hints-guide.md`) inside the skill bundle to keep `SKILL.md` focused on orchestration while providing deep-dive material the agent can consult on demand.
- **Decision:** The `06A_yt_music_setup.py` script (YouTube Music experiment) was removed from the repo — it was non-functional and not part of the canonical pipeline.
