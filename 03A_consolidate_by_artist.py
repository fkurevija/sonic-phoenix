"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : consolidate_by_artist.py
Status      : HISTORICAL EVOLUTION
Description : Strict deduplication script merging feature-artists into primary-artist folders (e.g., 'Akon feat Eminem' -> 'Akon').

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization
# Purpose: Zero-Risk Consolidation that merges fragmented artist folders.
#
# TECHNIQUES APPLIED:
# 1. Fuzzy Match Consolidation: Uses regex-based pattern matching and a "Master Artist 
#    Map" (standardization dictionary) to identify identical artists with subtle 
#    spelling variations (e.g., 'A.R. Rahman' vs 'AR Rahman').
# 2. Site-Branded Residue Purge: Specifically targets and "rescues" music files from 
#    heavily branded site folders (e.g., Pagalworld, Songs.PK), normalizing their 
#    location into the primary artist hierarchy.
# 3. Conflict Staging: Implements a "Zero-Risk" move policy where files with identical 
#    names but different paths are automatically de-conflicted using suffix-incremented 
#    filenames (e.g., 'Song (1).mp3').
# 4. Multi-Track Atomic Move: Ensures associated .jpg and .txt files are moved 
#    synchronously with the audio file to maintain metadata integrity.

import os
import shutil
import re
import json
import hashlib
from datetime import datetime
from pathlib import Path
from mutagen.easyid3 import EasyID3
try:
    from mutagen.flac import FLAC
except ImportError:
    FLAC = None

# CONFIGURATION
SORTED_ROOT = Path(r"T:\Music\Sorted")
LANGUAGES = ["English", "Hindi"]
DRY_RUN = False  # SET TO FALSE FOR ACTUAL EXECUTION
DATA_DIR = Path(r"T:\Music\.data")
Sonic Phoenix_DIR = Path(r"T:\Music\sonic-phoenix")
LOG_FILE = DATA_DIR / "consolidation_log.json"
MISMATCH_FILE = DATA_DIR / "mismatch_report.json"
SHAZAM_RESULTS = DATA_DIR / "shazam_hash_results.json"
IDENTITY_CACHE = DATA_DIR / "artist_identity_cache.json"
MUSIC_EXTS = ('.mp3', '.flac')

# STANDARDIZATION MAP
MASTER_ARTIST_MAP = {
    "AC_DC": "AC/DC",
    "AcDc": "AC/DC",
    "A$AP ROCKY": "A$AP Rocky",
    "JAY-Z": "Jay-Z",
    "JAŸ-Z": "Jay-Z",
    "K.K.": "KK",
    "K.K": "KK",
    "B.O.B": "B.o.B",
    "B.O.B_": "B.o.B",
    "ZUBIN GARG": "Zubeen Garg",
    "A. R. RAHMAN": "A.R. Rahman",
    "A. R. RAHMAN & JAVED AKHTAR": "A.R. Rahman",
    "A. R. Rahman": "A.R. Rahman",
    "AR RAHMAN": "A.R. Rahman",
    "A R RAHMAN": "A.R. Rahman",
    "SHANKAR EHSAAN LOY": "Shankar Ehsaan Loy",
    "SHANKAR-EHSAAN-LOY": "Shankar Ehsaan Loy",
    "SHANKAR, EHSAAN, LOY": "Shankar Ehsaan Loy",
    "SHANKAR‐EHSAAN‐LOY": "Shankar Ehsaan Loy",
    "SHANKAR–EHSAAN–LOY": "Shankar Ehsaan Loy",
    "SHANKAR-EHSAAN-LOY & JAVED AKHTAR": "Shankar Ehsaan Loy",
    "SHANKAR–EHSAAN–LOY & GULZAR": "Shankar Ehsaan Loy",
    "SHANKAR EHSAAN LOY & JAVED AKHTAR": "Shankar Ehsaan Loy",
    "VISHAL BHARADWAJ": "Vishal Bhardwaj",
    "VISHAL-SHEKHAR": "Vishal & Shekhar",
    "VISHAL - SHEKHAR": "Vishal & Shekhar",
    "VISHAL–SHEKHAR": "Vishal & Shekhar"
}


# PRE-LOAD DATA
def load_json(path):
    if path.exists():
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

shazam_data = load_json(SHAZAM_RESULTS)
id_cache = load_json(IDENTITY_CACHE)

# HELPERS
def get_file_hash(path):
    """Calculates SHA-256 hash for Shazam lookup (matches catalog.json logic)."""
    hash_sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_sha256.update(chunk)
    return hash_sha256.hexdigest()

def clean_artist_name(name):
    if not name: return "Unknown"
    name = name.strip()
    
    # Check Master Map
    for key, val in MASTER_ARTIST_MAP.items():
        if name.upper() == key.upper():
            return val
    
    # Standardize variations
    separators = [r" & ", r", ", r" feat ", r" ft ", r" feat. ", r" and ", r"; ", r" featuring ", r" Featuring "]
    pattern = "|".join(separators)
    primary = re.split(pattern, name, flags=re.IGNORECASE)[0].strip()
    primary = re.sub(r"[_.]+$", "", primary).strip()
    
    # Title Case if not in special list
    all_caps = ["KK", "B.o.B", "AC/DC", "A$AP Rocky"] 
    if primary not in all_caps and primary.upper() not in [ac.upper() for ac in all_caps]:
        primary = primary.title()
    return primary

def sanitize_folder_name(name):
    return re.sub(r'[<>:"/\\|?*]', "", name).strip()

def is_safe_consolidation(proposed, current):
    """
    Returns True if 'proposed' is a valid target for the 'current' folder.
    Example: 'Eminem' is a safe target for 'Eminem feat. Dr. Dre'.
    """
    if not proposed or not current: return False
    p = re.sub(r'\W+', '', proposed).lower()
    c = re.sub(r'\W+', '', current).lower()
    if p == c: return True
    if p in c: return True # Covers 'Eminem' in 'Eminem feat. X'
    return False

def log_event(log_data, action, src, dst, rationale, confidence):
    log_data.append({
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "source": str(src),
        "destination": str(dst),
        "rationale": rationale,
        "confidence": confidence
    })

def consolidate():
    print(f"--- Zero-Risk Consolidation Launching (DRY_RUN={DRY_RUN}) ---")
    log_data = []
    mismatch_data = []
    move_count = 0
    flagged_count = 0
    skip_count = 0
    
    for lang in LANGUAGES:
        lang_path = SORTED_ROOT / lang
        if not lang_path.exists(): continue
        
        print(f"\nScanning {lang}...")
        for root, dirs, files in os.walk(lang_path):
            current_folder = Path(root).name
            if current_folder == lang: continue # Skip the root lang dir
            
            print(f"  Processing folder: {current_folder}...")
            is_site_folder = "www." in current_folder or "Pagalworld" in current_folder or "Songs.PK" in current_folder
            
            for file in sorted(files):
                if not file.lower().endswith(('.mp3', '.flac')): continue
                file_path = Path(root) / file
                
                # --- PURE FOLDER OVERRIDE ---
                # If the folder itself is a known variant, we FORCE merge everything inside it!
                folder_override = None
                for key, val in MASTER_ARTIST_MAP.items():
                    if current_folder.upper() == key.upper():
                        folder_override = val
                        break
                        
                if folder_override:
                    proposed_artist = folder_override
                    rationale = "Master Artist Dictionary (Folder Name Override)"
                    confidence = "Absolute"
                    
                else:
                    # --- FAST PATH: Check tags FIRST without hashing ---
                    proposed_artist = None
                    rationale = "Metadata Tag (iTunes Polished)"
                    confidence = "Medium"
                    
                    try:
                        audio = EasyID3(file_path) if file.endswith('.mp3') else FLAC(file_path)
                        tag_artist = audio.get('artist', [None])[0]
                        if tag_artist:
                            proposed_artist = clean_artist_name(tag_artist)
                    except:
                        pass

                    # If Metadata is EXACT match for folder AND it's not a site mess, skip hashing!
                    if proposed_artist == current_folder and not is_site_folder:
                        # It's already in the PERFECT place!
                        pass
                    else:
                        # --- DEEP IDENTITY PIPELINE: HASHING REQUIRED ---
                        f_hash = get_file_hash(file_path)
                        shazam_match = shazam_data.get(f_hash)
                        
                        if shazam_match and shazam_match.get('success'):
                            proposed_artist = clean_artist_name(shazam_match['artist'])
                            rationale = "Shazam Match (Audio Verified)"
                            confidence = "High"
                
                # --- DECISION LOGIC ---
                if not proposed_artist or proposed_artist == "Unknown":
                    log_event(log_data, "SKIP", file_path, "None", "Option B: Insufficient Metadata", "Low")
                    continue
                
                # --- CONSOLIDATION LOGIC ---
                if confidence != "Absolute" and not is_safe_consolidation(proposed_artist, current_folder):
                    # Exception: Site folders are always lower-confidence than anything
                    if is_site_folder:
                        rationale += " | RESCUING from Site Folder"
                    else:
                        # REAL MISMATCH: Shazam artist is entirely different from current folder
                        mismatch_entry = {
                            "file": str(file_path.relative_to(SORTED_ROOT)),
                            "current_folder": current_folder,
                            "proposed_artist": proposed_artist,
                            "rationale": rationale
                        }
                        mismatch_data.append(mismatch_entry)
                        log_event(log_data, "FLAGGED", file_path, "None", f"Mismatch: {proposed_artist} vs {current_folder}", "Conflict")
                        continue

                # --- PHYSICAL MOVE ---
                target_dir = lang_path / sanitize_folder_name(proposed_artist)
                related_files = [file]
                for ext in ['.jpg', '.txt']:
                    p_file = file_path.with_suffix(ext)
                    if p_file.exists(): related_files.append(p_file.name)
                
                for f_move in related_files:
                    src = Path(root) / f_move
                    dst = target_dir / f_move
                    
                    if src == dst:
                        if f_move.lower().endswith(MUSIC_EXTS):
                            print(f"    [STAYS] {f_move}")
                        continue
                    
                    if not DRY_RUN:
                        target_dir.mkdir(parents=True, exist_ok=True)
                        if dst.exists():
                            count = 1
                            while dst.exists():
                                dst = target_dir / f"{Path(f_move).stem} ({count}){Path(f_move).suffix}"
                                count += 1
                        shutil.move(src, dst)
                        print(f"  [MOVE] {src.name} -> {proposed_artist}")
                        move_count += 1
                    
                    action_str = "PROPOSED_MOVE" if DRY_RUN else "MOVE"
                    log_event(log_data, action_str, src, dst, rationale, confidence)
                    if DRY_RUN:
                        print(f"  [DRY] {src.name} -> {proposed_artist} ({rationale})")
                        move_count += 1

    # SAVE AUDIT
    with open(LOG_FILE, 'w', encoding='utf-8') as f: json.dump(log_data, f, indent=2)
    with open(MISMATCH_FILE, 'w', encoding='utf-8') as f: json.dump(mismatch_data, f, indent=2)
    print(f"\n--- DONE ---")
    print(f"Moves: {move_count}")
    print(f"Logs: {LOG_FILE.name}, Mismatches: {MISMATCH_FILE.name}")

if __name__ == "__main__":
    consolidate()
