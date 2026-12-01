#!/usr/bin/env bash
# =============================================================================
# Sonic Phoenix — Pipeline Status Dashboard
# =============================================================================
# Prints a quick summary of the current pipeline state: how many files have
# been scanned, identified, sorted, duplicated, and what data files exist.
#
# Usage:
#   ./scripts/status.sh
#
# Answers the question: "Where am I in the pipeline?"
# =============================================================================

set -euo pipefail

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

# ---------------------------------------------------------------------------
# Locate repo root and resolve paths via config.py
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

if [ ! -f "$REPO_ROOT/config.py" ]; then
    echo "[error] Cannot find config.py at $REPO_ROOT"
    exit 1
fi

# Resolve Python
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
    echo "[error] Python 3.12 not found."
    exit 1
fi

# Pull paths from config.py into bash variables
eval "$("$PYTHON" -c "
import sys
sys.path.insert(0, '$REPO_ROOT')
import config
print(f'MUSIC_ROOT=\"{config.MUSIC_ROOT}\"')
print(f'SORTED_ROOT=\"{config.SORTED_ROOT}\"')
print(f'DATA_DIR=\"{config.DATA_DIR}\"')
print(f'DUPLICATES_STAGING=\"{config.DUPLICATES_STAGING}\"')
print(f'UNIDENTIFIED_DIR=\"{config.UNIDENTIFIED_DIR}\"')
" 2>/dev/null)"

# ---------------------------------------------------------------------------
# Counting helpers
# ---------------------------------------------------------------------------
AUDIO_EXTS="mp3|m4a|flac|wav|ogg|wma|aac|opus"

count_audio_files() {
    local dir="$1"
    if [ ! -d "$dir" ]; then
        echo 0
        return
    fi
    find "$dir" -type f -regextype posix-extended \
        -iregex ".*\\.($AUDIO_EXTS)$" 2>/dev/null | wc -l | tr -d ' '
}

count_json_entries() {
    local file="$1"
    if [ ! -f "$file" ]; then
        echo "-"
        return
    fi
    "$PYTHON" -c "
import json, sys
try:
    data = json.load(open('$file', encoding='utf-8'))
    if isinstance(data, dict):
        # For catalogs keyed by path or hash
        if 'files' in data:
            print(len(data['files']))
        else:
            print(len(data))
    elif isinstance(data, list):
        print(len(data))
    else:
        print('?')
except Exception:
    print('ERR')
" 2>/dev/null
}

file_size_human() {
    local file="$1"
    if [ ! -f "$file" ]; then
        echo "-"
        return
    fi
    "$PYTHON" -c "
from pathlib import Path
size = Path('$file').stat().st_size
for unit in ('B','KB','MB','GB'):
    if size < 1024 or unit == 'GB':
        print(f'{size:.1f} {unit}')
        break
    size /= 1024
" 2>/dev/null
}

# ---------------------------------------------------------------------------
# Gather data
# ---------------------------------------------------------------------------
echo ""
printf "${BOLD}Sonic Phoenix — Status Dashboard${NC}\n"
echo "================================"
echo ""

# Music root
printf "${CYAN}Music Root:${NC} %s\n" "$MUSIC_ROOT"
if [ -d "$MUSIC_ROOT" ]; then
    UNSORTED=$(count_audio_files "$MUSIC_ROOT")
    printf "  Total audio files under MUSIC_ROOT: %s\n" "$UNSORTED"
else
    printf "  ${YELLOW}[WARN] MUSIC_ROOT does not exist!${NC}\n"
fi
echo ""

# Sorted library
printf "${CYAN}Sorted Library:${NC} %s\n" "$SORTED_ROOT"
if [ -d "$SORTED_ROOT" ]; then
    SORTED_COUNT=$(count_audio_files "$SORTED_ROOT")
    printf "  Sorted audio files: %s\n" "$SORTED_COUNT"

    # Language breakdown
    if [ -d "$SORTED_ROOT" ]; then
        printf "  Languages:\n"
        for lang_dir in "$SORTED_ROOT"/*/; do
            if [ -d "$lang_dir" ]; then
                lang_name=$(basename "$lang_dir")
                if [ "$lang_name" = "Unidentified" ]; then
                    continue
                fi
                lang_count=$(count_audio_files "$lang_dir")
                if [ "$lang_count" -gt 0 ] 2>/dev/null; then
                    printf "    %-20s %s files\n" "$lang_name" "$lang_count"
                fi
            fi
        done
    fi
else
    printf "  ${DIM}(not created yet — run the pipeline first)${NC}\n"
fi
echo ""

# Unidentified
printf "${CYAN}Unidentified:${NC} %s\n" "$UNIDENTIFIED_DIR"
if [ -d "$UNIDENTIFIED_DIR" ]; then
    UNID_COUNT=$(count_audio_files "$UNIDENTIFIED_DIR")
    printf "  Unidentified files: %s\n" "$UNID_COUNT"
else
    printf "  ${DIM}(none)${NC}\n"
fi
echo ""

# Duplicates staging
printf "${CYAN}Duplicates Staging:${NC} %s\n" "$DUPLICATES_STAGING"
if [ -d "$DUPLICATES_STAGING" ]; then
    DUP_COUNT=$(count_audio_files "$DUPLICATES_STAGING")
    printf "  Staged duplicates: %s\n" "$DUP_COUNT"
else
    printf "  ${DIM}(none)${NC}\n"
fi
echo ""

# Data files
printf "${CYAN}Data Files:${NC} %s\n" "$DATA_DIR"
if [ -d "$DATA_DIR" ]; then
    echo ""
    printf "  %-35s %-10s %s\n" "File" "Entries" "Size"
    printf "  %-35s %-10s %s\n" "----" "-------" "----"

    DATA_FILES=(
        "metadata_catalog.json"
        "shazam_final_results.json"
        "shazam_hash_results.json"
        "catalog.json"
        "enrichment_report.json"
        "mismatch_report.json"
        "final_catalog.json"
        "consolidation_log.json"
        "spotify_sync_state.json"
        "discovery_sync_state.json"
    )

    for df in "${DATA_FILES[@]}"; do
        full_path="$DATA_DIR/$df"
        if [ -f "$full_path" ]; then
            entries=$(count_json_entries "$full_path")
            size=$(file_size_human "$full_path")
            printf "  ${GREEN}%-35s${NC} %-10s %s\n" "$df" "$entries" "$size"
        else
            printf "  ${DIM}%-35s${NC} %-10s %s\n" "$df" "-" "-"
        fi
    done

    # Token cache (not JSON, just check existence)
    if [ -f "$DATA_DIR/.spotify_token_cache" ]; then
        printf "  ${GREEN}%-35s${NC} %-10s %s\n" ".spotify_token_cache" "cached" "$(file_size_human "$DATA_DIR/.spotify_token_cache")"
    fi

    # Spotify backups dir
    if [ -d "$DATA_DIR/spotify_backups" ]; then
        backup_count=$(find "$DATA_DIR/spotify_backups" -name "*.json" 2>/dev/null | wc -l | tr -d ' ')
        printf "  ${GREEN}%-35s${NC} %-10s %s\n" "spotify_backups/" "${backup_count} files" "-"
    fi
else
    printf "  ${DIM}(not created yet)${NC}\n"
fi

# ---------------------------------------------------------------------------
# Pipeline progress estimate
# ---------------------------------------------------------------------------
echo ""
printf "${CYAN}Pipeline Progress:${NC}\n"

required_env_vars=(
    "MUSIC_ROOT" "DATA_DIR" "STATE_DIR" "DUPLICATES_STAGING"
    "SORTED_ROOT" "UNIDENTIFIED_DIR"
)

echo ""
printf "${CYAN}Pipeline Progress:${NC}\n"
for phase_desc in \
    "Phase 1:Metadata extraction:metadata_catalog.json" \
    "Phase 1:Shazam fingerprinting:shazam_final_results.json" \
    "Phase 2:SHA-256 deduplication catalog:catalog.json" \
    "Phase 3:Artist consolidation:consolidation_log.json" \
    "Phase 4:Metadata enrichment:in_place_enrichment_report.json" \
    "Phase 5:Master catalog locked:final_catalog.json" \
    "Phase 6:Spotify authenticated:.spotify_token_cache" \
    "Phase 6:Spotify sync:spotify_sync_state.json" \
    "Phase 6:Spotify discovery:discovery_sync_state.json"; do
    IFS=":" read -r phase desc file <<< "$phase_desc"
    unset IFS
    if [ -f "$STATE_DIR/$file" ] || [ -f "$DATA_DIR/$file" ]; then
        printf "  ${GREEN}[done]${NC}  %-10s %s\n" "$phase" "$desc"
    else
        printf "  ${DIM}[ -- ]  %-10s %s\n" "$phase" "$desc"
    fi
done

echo ""

# Saved stage ledger
if [ -f "$REPO_ROOT/pipeline_state.py" ]; then
    echo ""
    "$PYTHON" "$REPO_ROOT/pipeline_state.py" show
fi

# Structured event metrics
if [ -f "$REPO_ROOT/metrics.py" ]; then
    echo ""
    "$PYTHON" "$REPO_ROOT/metrics.py"
fi
