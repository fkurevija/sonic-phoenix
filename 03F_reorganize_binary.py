"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : reorganize_binary.py
Status      : HISTORICAL EVOLUTION
Description : Resolving binary byte-level hash mismatches.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization (Internal Phase 13)
# Purpose: Binary Sort & Flatten that simplifies the library into a primary English/Hindi split.
#
# TECHNIQUES APPLIED:
# 1. Structural Flattening: Automatically collapses nested "Unknown Album" directories, 
#    moving orphan tracks directly into the Artist's root folder for a cleaner 
#    user-facing hierarchy.
# 2. Language Group Consolidation: Uses a defined "Hindi Group" (hi, pa, ur, te, ta, etc.) 
#    to merge multiple language sub-folders into a simplified "Hindi" vs "English" binary 
#    split, optimized for the user's listening habits.
# 3. Semantic Hierarchy Retention: Intelligently preserves Album sub-structures only 
#    when valid album names are detected, ensuring high-quality metadata is not lost 
#    during the flattening process.

import os
import shutil
from pathlib import Path

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")

# Language Consolidation Map
HINDI_GROUP = {'hindi', 'punjabi', 'urdu', 'hi', 'pa', 'ur', 'so', 'sw', 'tl', 'id', 'te', 'ta'}
# All others will go to English for now as per user listen preferences

def simplify_library():
    print("--- Phase 13: Binary Sort & Flatten Started ---")
    
    stats = {"consolidated": 0, "flattened": 0, "pruned": 0}
    
    # 1. First Pass: Move everything to the new Binary structure
    for lang_dir in SORTED_ROOT.iterdir():
        if not lang_dir.is_dir(): continue
        if lang_dir.name == "Unidentified": continue # Handle separately
        
        # Determine target language group
        lang_lower = lang_dir.name.lower()
        target_lang = "Hindi" if lang_lower in HINDI_GROUP else "English"
        target_lang_dir = SORTED_ROOT / target_lang
        target_lang_dir.mkdir(exist_ok=True)
        
        print(f"[CONSOLIDATE] Reviewing {lang_dir.name} -> {target_lang}")
        
        # 2. Iterate through Artist folders
        for artist_dir in lang_dir.iterdir():
            if not artist_dir.is_dir(): continue
            
            target_artist_dir = target_lang_dir / artist_dir.name
            target_artist_dir.mkdir(exist_ok=True)
            
            # 3. Iterate through Album folders
            for album_dir in artist_dir.iterdir():
                if not album_dir.is_dir(): continue
                
                # Check for "Unknown Album"
                is_unknown = album_dir.name.lower() in ["unknown album", "unknown"]
                
                # Move files
                for file in album_dir.iterdir():
                    if not file.is_file(): continue
                    
                    if is_unknown:
                        # FLATTEN: Move directly to Artist folder
                        dest_path = target_artist_dir / file.name
                        stats["flattened"] += 1
                    else:
                        # KEEP HIERARCHY: Move to target Artist/Album
                        target_album_dir = target_artist_dir / album_dir.name
                        target_album_dir.mkdir(exist_ok=True)
                        dest_path = target_album_dir / file.name
                    
                    # Handle collisions
                    if dest_path.exists() and dest_path != file:
                        dest_path = dest_path.with_stem(f"{dest_path.stem}_dup")
                    
                    try:
                        shutil.move(file, dest_path)
                        stats["consolidated"] += 1
                    except Exception as e:
                        print(f"  [ERROR] {e}")

    # 3. Final Pruning
    print("\n[CLEANUP] Pruning empty language and album folders...")
    for root, dirs, files in os.walk(SORTED_ROOT, topdown=False):
        current_dir = Path(root)
        if current_dir == SORTED_ROOT: continue
        if not os.listdir(root):
            try:
                os.rmdir(root)
                stats["pruned"] += 1
            except: pass

    print(f"\n--- Binary Sort & Flatten Complete ---")
    print(f"Tracks Consolidated: {stats['consolidated']}")
    print(f"Albums Flattened:     {stats['flattened']}")
    print(f"Empty Folders Pruned: {stats['pruned']}")

if __name__ == "__main__":
    simplify_library()
