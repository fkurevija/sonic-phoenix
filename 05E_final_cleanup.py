"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : final_cleanup.py
Status      : HISTORICAL EVOLUTION
Description : First pass directory vacuum.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

import os
import shutil
from pathlib import Path

ROOT = Path(r"T:\Music\Sorted")
MUSIC_EXTS = ('.mp3', '.flac')

def cleanup():
    count = 0
    folders_removed = 0
    
    print("--- Final Cleanup & Census ---")
    
    # 1. Census
    for root, dirs, files in os.walk(ROOT):
        for f in files:
            if f.lower().endswith(MUSIC_EXTS):
                count += 1
                
    # 2. Prune Empty Folders (Bottom-Up)
    JUNK_FILES = {'cover.jpg', 'folder.jpg', 'thumbs.db', 'desktop.ini'}
    
    for root, dirs, files in os.walk(ROOT, topdown=False):
        current_path = Path(root)
        if current_path == ROOT or current_path.parent == ROOT: continue
        
        # Check if dir is truly empty OR only contains generic junk files
        remaining = [f.lower() for f in os.listdir(root)]
        if not remaining or all(f in JUNK_FILES for f in remaining):
            try:
                shutil.rmtree(root)
                folders_removed += 1
            except:
                pass

    print(f"\nFinal Census: {count} tracks found.")
    print(f"Empty folders removed: {folders_removed}")
    
    if count == 5032:
        print("\nSUCCESS: All 5,032 tracks are accounted for!")
    else:
        print(f"\nWARNING: Census mismatch! Expected 5032, found {count}.")

if __name__ == "__main__":
    cleanup()
