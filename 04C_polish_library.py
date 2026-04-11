"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : polish_library.py
Status      : HISTORICAL EVOLUTION
Description : Refining the enrichment bounds and standardizing artwork dimension minimums.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization (Internal Phase V2)
# Purpose: Final Library Polisher that consolidates language folders and runs a final census.

import os
import json
from pathlib import Path

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
Sonic Phoenix_DIR = Path(r"t:\Music\sonic-phoenix")
DUPLICATES_DIR = Sonic Phoenix_DIR / "Duplicates_Staging"

# Extended Language Mapping
LANG_MAP = {
    'hi': 'Hindi', 'pa': 'Punjabi', 'en': 'English', 'te': 'Telugu', 'ta': 'Tamil',
    'es': 'Spanish', 'fr': 'French', 'de': 'German', 'it': 'Italian', 'nl': 'Dutch',
    'pt': 'Portuguese', 'ru': 'Russian', 'ja': 'Japanese', 'ko': 'Korean',
    'id': 'Indonesian', 'tr': 'Turkish', 'ar': 'Arabic',
    'af': 'Afrikaans', 'ca': 'Catalan', 'cs': 'Czech', 'cy': 'Welsh', 'da': 'Danish',
    'et': 'Estonian', 'fi': 'Finnish', 'hr': 'Croatian', 'hu': 'Hungarian',
    'lt': 'Lithuanian', 'no': 'Norwegian', 'pl': 'Polish', 'ro': 'Romanian',
    'sl': 'Slovenian', 'so': 'Somali', 'sq': 'Albanian', 'sv': 'Swedish',
    'sw': 'Swahili', 'tl': 'Tagalog', 'vi': 'Vietnamese', 'zh-cn': 'Chinese',
}

def polish_library():
    print("--- Final Library Polisher (V2) Started ---")
    
    # 1. Inspect all folders in Sorted
    if not SORTED_ROOT.exists():
        print("Error: Sorted folder not found.")
        return

    for item in SORTED_ROOT.iterdir():
        if not item.is_dir(): continue
        
        iso = item.name.lower()
        if (len(iso) == 2 or iso in ['zh-cn']) and iso in LANG_MAP:
            target_name = LANG_MAP[iso]
            target_path = SORTED_ROOT / target_name
            
            print(f"[POLISH] Consolidating {item.name} -> {target_name}")
            
            if target_path.exists() and target_path != item:
                # Move contents manually
                for sub in item.iterdir():
                    try:
                        shutil_move_robust(sub, target_path / sub.name)
                    except: pass
                try: os.rmdir(item)
                except: pass
            else:
                try: os.rename(item, target_path)
                except: pass

    # 2. Final Census
    total_sorted = 0
    print("\n--- Final Census Report ---")
    report = []
    for lang_dir in SORTED_ROOT.iterdir():
        if not lang_dir.is_dir(): continue
        count = sum([len(files) for r, d, files in os.walk(lang_dir)])
        total_sorted += count
        report.append(f"[{lang_dir.name}]: {count} files")
    
    for line in sorted(report):
        print(line)

    duplicate_count = 0
    if DUPLICATES_DIR.exists():
        duplicate_count = sum([len(files) for r, d, files in os.walk(DUPLICATES_DIR)])

    print(f"\nSorted Tracks:  {total_sorted}")
    print(f"Duplicates:     {duplicate_count}")
    print(f"--------------------------")
    print(f"GRAND TOTAL:    {total_sorted + duplicate_count}")
    print(f"Original Count: 7247")

def shutil_move_robust(src, dst):
    import shutil
    try:
        shutil.move(src, dst)
    except shutil.Error:
        if src.is_dir() and dst.is_dir():
            for s in src.iterdir():
                shutil_move_robust(s, dst / s.name)
            try: os.rmdir(src)
            except: pass

if __name__ == "__main__":
    polish_library()
