#!/usr/bin/env bash
# =============================================================================
# Sonic Phoenix — Happy-Path Pipeline Runner
# =============================================================================
# Executes the canonical pipeline phases in the correct order with progress
# output. Stops on the first script that exits non-zero.
#
# Usage:
#   ./scripts/run-pipeline.sh                  # full pipeline (Phases 1-5)
#   ./scripts/run-pipeline.sh --skip-shazam    # skip acoustic fingerprinting
#   ./scripts/run-pipeline.sh --spotify        # include Phase 6 (Spotify sync)
#   ./scripts/run-pipeline.sh --dry-run        # print the plan without running
#   ./scripts/run-pipeline.sh --resume         # skip already-completed stages
#   ./scripts/run-pipeline.sh --status         # show saved stage status and exit
#   ./scripts/run-pipeline.sh --reset          # clear saved stage status and exit
#
# Prerequisites:
#   - Run preflight.sh first (or let this script do it for you).
#   - Virtual environment must be active.
#   - MUSIC_ROOT must be set.
#
# What runs (in order):
#   Default: 01A → enrich_in_place (Lidarr metadata, in-place writes, no copies)
#   --legacy-sorted:
#     Phase 1: 01A → 01D   (extract metadata, Shazam fingerprint everything)
#     Phase 2: 02A → 02D   (SHA-256 catalog, sort into Artist/Album)
#     Phase 3: 03A          (consolidate artist folders)
#     Phase 4: 04I → 04J    (enrich tags, re-sort after album tags are filled)
#     Phase 5: 05I → 05J    (lock catalog, publish finished files back to homes)
#     Phase 6: 06B-06E      (Spotify sync — only with --spotify flag)
# =============================================================================

set -euo pipefail

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

# ---------------------------------------------------------------------------
# Parse arguments
# ---------------------------------------------------------------------------
SKIP_SHAZAM=false
INCLUDE_SPOTIFY=false
DRY_RUN=false
IN_PLACE=true
IN_PLACE_DRY=false
LYRICS=false
FLATTEN_LANGUAGE=false
SKIP_PUBLISH=false
RESUME=false
SHOW_STATUS=false
RESET_STATE=false

for arg in "$@"; do
    case "$arg" in
        --skip-shazam) SKIP_SHAZAM=true ;;
        --spotify)     INCLUDE_SPOTIFY=true ;;
        --dry-run)     DRY_RUN=true ;;
        --in-place)    IN_PLACE=true ;;
        --in-place-dry) IN_PLACE=true; IN_PLACE_DRY=true ;;
        --lyrics|--in-place-lyrics) LYRICS=true ;;
        --legacy-sorted|--shazam-sort) IN_PLACE=false ;;
        --flatten-language) FLATTEN_LANGUAGE=true ;;
        --skip-publish) SKIP_PUBLISH=true ;;
        --resume)      RESUME=true ;;
        --status)      SHOW_STATUS=true ;;
        --reset)       RESET_STATE=true ;;
        -h|--help)
            echo "Usage: run-pipeline.sh [--in-place-dry | --legacy-sorted] [--lyrics] [--skip-shazam] [--spotify] [--dry-run] [--flatten-language] [--skip-publish] [--resume] [--status] [--reset]"
            echo ""
            echo "  --skip-shazam   Skip Phase 1 acoustic fingerprinting (use existing results)"
            echo "  --spotify       Include Phase 6 Spotify sync after the main pipeline"
            echo "  (default)       Enrich files in place from Lidarr metadata (no Sorted tree/copies)"
            echo "  --legacy-sorted Use the old Shazam/Sorted pipeline (also: --shazam-sort)"
            echo "  --in-place-dry  Preview in-place changes without writing"
            echo "  --lyrics        Also fetch/write LrcLib lyric sidecars (off by default)"
            echo "  --dry-run       Print the execution plan without running anything"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg (use --help)"
            exit 1
            ;;
    esac
done

# ---------------------------------------------------------------------------
# Locate repo root
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
if [ ! -f "$REPO_ROOT/config.py" ]; then
    # Source checkout: Python modules live at the repo root, one level above
    # the installed-skill directory.
    REPO_ROOT="$(dirname "$REPO_ROOT")"
fi

if [ ! -f "$REPO_ROOT/config.py" ]; then
    printf "${RED}[error]${NC} Cannot find config.py at $REPO_ROOT\n"
    exit 1
fi

# ---------------------------------------------------------------------------
# Resolve Python
# ---------------------------------------------------------------------------
PYTHON=""
for candidate in python3.12 python3 python; do
    if command -v "$candidate" &>/dev/null; then
        ver=$("$candidate" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "")
        if [ "$ver" = "3.12" ]; then
            PYTHON="$candidate"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    printf "${RED}[error]${NC} Python 3.12 not found. Run preflight.sh for details.\n"
    exit 1
fi

STATE_HELPER="$REPO_ROOT/pipeline_state.py"
if [ ! -f "$STATE_HELPER" ]; then
    printf "${RED}[error]${NC} Missing pipeline_state.py stage ledger.\n"
    exit 1
fi
if [ "$RESET_STATE" = true ]; then
    "$PYTHON" "$STATE_HELPER" reset
    exit 0
fi
if [ "$SHOW_STATUS" = true ]; then
    "$PYTHON" "$STATE_HELPER" show
    exit 0
fi

# ---------------------------------------------------------------------------
# Build the execution plan
# ---------------------------------------------------------------------------
STEPS=()

if [ "$IN_PLACE" = true ]; then
    # Recommended path for a Lidarr-managed library: no Sorted tree, no copies.
    STEPS+=("Phase 7|01A_extract_metadata.py|Snapshot existing tags")
    IN_PLACE_ARGS="--apply"
    if [ "$IN_PLACE_DRY" = true ]; then
        IN_PLACE_ARGS="--dry"
    fi
    if [ "$LYRICS" = true ]; then
        IN_PLACE_ARGS="$IN_PLACE_ARGS --lyrics"
    fi
    if [ "$IN_PLACE_DRY" = true ]; then
        STEPS+=("Phase 7|enrich_in_place.py|Preview in-place enrichment from Lidarr|$IN_PLACE_ARGS")
    else
        STEPS+=("Phase 7|enrich_in_place.py|Enrich files in place from Lidarr metadata|$IN_PLACE_ARGS")
    fi
else
# Phase 1 — Extraction & Identification
STEPS+=("Phase 1|01A_extract_metadata.py|Extract ID3/FLAC tags from all audio files")
if [ "$SKIP_SHAZAM" = false ]; then
    STEPS+=("Phase 1|01D_shazam_all_files.py|Acoustic fingerprint every file via Shazam (this takes a while)")
fi

# Phase 2 — Cataloguing & Sorting
STEPS+=("Phase 2|02A_catalog_music.py|Build SHA-256 hash catalog + detect duplicates")
STEPS+=("Phase 2|02D_organize_music.py|Sort files into Artist/Album hierarchy")

# Phase 3 — Consolidation
STEPS+=("Phase 3|03A_consolidate_by_artist.py|Merge fragmented artist folders")
if [ "$FLATTEN_LANGUAGE" = true ]; then
    STEPS+=("Phase 3|04K_flatten_language_dirs.py|One-time migration from legacy Language folders")
fi

# Phase 4 — Enrichment
STEPS+=("Phase 4|04I_polish_and_enrich_v6.py|Enrich tags (iTunes + LrcLib lyrics + cover art)")
STEPS+=("Phase 4|04J_resort_enriched.py|Re-sort files after enrichment fills album tags")

# Phase 5 — Finalization
STEPS+=("Phase 5|05I_finalize_catalog.py|Lock the master catalog (final_catalog.json)")
if [ "$SKIP_PUBLISH" = false ]; then
    STEPS+=("Phase 5|05J_publish_to_home.py|Copy finished files back to original library homes")
fi

# Phase 6 — Spotify (optional)
if [ "$INCLUDE_SPOTIFY" = true ]; then
    STEPS+=("Phase 6|06B_spotify_setup.py|Spotify OAuth handshake (run once)")
    STEPS+=("Phase 6|06C_spotify_backup.py|Snapshot existing Spotify playlists")
    STEPS+=("Phase 6|06D_spotify_sync_engine.py|Create a Local Library Spotify playlist")
    STEPS+=("Phase 6|06E_spotify_discovery_sync.py|Generate genre-based Essentials playlists")
fi
fi

TOTAL=${#STEPS[@]}

# ---------------------------------------------------------------------------
# Print the plan
# ---------------------------------------------------------------------------
echo ""
printf "${BOLD}Sonic Phoenix — Pipeline Execution Plan${NC}\n"
echo "========================================"
echo ""

for i in "${!STEPS[@]}"; do
    IFS='|' read -r phase script desc args <<< "${STEPS[$i]}"
    step_num=$((i + 1))
    if [ "$RESUME" = true ] && [ "$("$PYTHON" "$STATE_HELPER" get "$script")" = "completed" ]; then
        printf "  %2d. [%-7s] %-35s %s ${CYAN}[skip: completed]${NC}\n" "$step_num" "$phase" "$script" "$desc"
    else
        printf "  %2d. [%-7s] %-35s %s\n" "$step_num" "$phase" "$script" "$desc"
    fi
done

echo ""
echo "$TOTAL steps total."

if [ "$DRY_RUN" = true ]; then
    echo ""
    printf "${CYAN}Dry run — no scripts were executed.${NC}\n"
    exit 0
fi

# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------
echo ""
printf "${BOLD}Starting pipeline...${NC}\n"
echo ""

STARTED=$(date +%s)
"$PYTHON" -c "import pipeline_utils; pipeline_utils.log_event('pipeline_start', steps=$TOTAL)"

for i in "${!STEPS[@]}"; do
    IFS='|' read -r phase script desc args <<< "${STEPS[$i]}"
    step_num=$((i + 1))

    if [ "$RESUME" = true ] && [ "$("$PYTHON" "$STATE_HELPER" get "$script")" = "completed" ]; then
        printf "${CYAN}[%d/%d] %s — %s ${DIM}[skip: completed]${NC}\n" "$step_num" "$TOTAL" "$phase" "$script"
        continue
    fi

    printf "${CYAN}[%d/%d] %s — %s${NC}\n" "$step_num" "$TOTAL" "$phase" "$script"
    printf "       %s\n" "$desc"
    echo ""

    STEP_START=$(date +%s)
    "$PYTHON" "$STATE_HELPER" mark "$script" running

    if ! "$PYTHON" "$REPO_ROOT/$script" $args; then
        stage_status=$("$PYTHON" "$STATE_HELPER" get "$script")
        if [ "$stage_status" = "completed_with_failures" ]; then
            printf "${YELLOW}[WARN]${NC} %s finished with failures but did not abort the pipeline.${NC}\n" "$script"
        else
            "$PYTHON" "$STATE_HELPER" mark "$script" failed
            "$PYTHON" -c "import pipeline_utils; pipeline_utils.log_event('pipeline_step', stage='$script', status='failed')"
            echo ""
            printf "${RED}[FAILED] %s exited with a non-zero status.${NC}\n" "$script"
            printf "         Pipeline stopped at step %d of %d.\n" "$step_num" "$TOTAL"
            printf "         Fix the issue and re-run with --resume to skip completed stages.\n"
            exit 1
        fi
    elif [ "$("$PYTHON" "$STATE_HELPER" get "$script")" != "completed_with_failures" ]; then
        "$PYTHON" "$STATE_HELPER" mark "$script" completed
    fi
    "$PYTHON" -c "import pipeline_utils; pipeline_utils.log_event('pipeline_step', stage='$script', status='completed')"

    STEP_END=$(date +%s)
    STEP_ELAPSED=$(( STEP_END - STEP_START ))
    echo ""
    printf "${GREEN}[DONE]${NC} %s completed in %ds\n" "$script" "$STEP_ELAPSED"
    echo "------------------------------------------------------------------------"
    echo ""
done

FINISHED=$(date +%s)
TOTAL_ELAPSED=$(( FINISHED - STARTED ))
MINUTES=$(( TOTAL_ELAPSED / 60 ))
SECONDS_REM=$(( TOTAL_ELAPSED % 60 ))

echo ""
printf "${GREEN}${BOLD}Pipeline complete!${NC}\n"
printf "Total time: %dm %ds\n" "$MINUTES" "$SECONDS_REM"
echo ""
echo "Next steps:"
echo "  - Review duplicates in Duplicates_Staging/"
echo "  - Check Sorted/ for your organised library"
echo "  - Run: $PYTHON $REPO_ROOT/config.py   (verify paths)"
if [ "$INCLUDE_SPOTIFY" = false ]; then
    echo "  - Optional: re-run with --spotify to sync to Spotify"
fi

"$PYTHON" -c "import pipeline_utils; pipeline_utils.log_event('pipeline_end', steps=$TOTAL)"
