"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : final_scrub.py
Status      : HISTORICAL EVOLUTION
Description : Removing dead empty folders.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization (Internal Phase 8)
# Purpose: The Nuclear Scrub that wipes non-music remnants and empty folders.
#
# TECHNIQUES APPLIED:
# 1. Heuristic Garbage Classification: Uses a multi-tiered dictionary of illegal 
#    extensions (.db, .ini, .nfo, .m3u) and system-branded filenames (Thumbs.db, 
#    desktop.ini) to identify non-essential files with zero aesthetic or metadata 
#    value.
# 2. Leftover Art Pruning: Implements a "Discard by Default" policy for image files 
#    remaining in the source tree AFTER the Art Decorator (Phase 2) has already 
#    migrated high-quality assets, ensuring only high-res covers are retained.
# 3. Recursive Bottom-Up Pruning: Traverses the directory tree in reverse (topdown=False) 
#    to collapse and delete empty nested structures in a single pass without logic 
#    ghosting.

import os
import shutil
from pathlib import Path

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
SORTED_ROOT = MUSIC_ROOT / "Sorted"

# Files to delete immediately
GARBAGE_EXTS = {'.db', '.ini', '.nfo', '.m3u', '.txt', '.html', '.pdf', '.log', '.sfv', '.md5', '.cue', '.dat', '.bc!'}
GARBAGE_NAMES = {'thumbs.db', 'desktop.ini', 'albumartsmall.jpg', 'folder.jpg', 'albumart.pamp'}

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif'}

def nuclear_scrub():
    print("--- Phase 8: The Nuclear Scrub Started ---")
    
    stats = {"deleted_files": 0, "deleted_folders": 0}
    skip_dirs = {"sonic-phoenix", "Sorted", ".agents", ".venv", "Duplicates_Staging", "ffmpeg"}

    # Walk through everything EXCEPT Sorted and sonic-phoenix
    for root, dirs, files in os.walk(MUSIC_ROOT, topdown=False):
        current_dir = Path(root)
        
        # Security check: Never touch protected folders
        if any(skip in current_dir.parts for skip in skip_dirs):
            continue
            
        for file in files:
            file_path = current_dir / file
            file_lower = file.lower()
            ext = file_path.suffix.lower()
            
            should_delete = False
            
            # 1. Check if it's explicitly garbage
            if ext in GARBAGE_EXTS or file_lower in GARBAGE_NAMES:
                should_delete = True
            
            # 2. Check if it's a "small" image or leftover art
            elif ext in IMAGE_EXTS:
                # User said: "If you don't know where to put it, delete it"
                # We'll assume at this stage everything left is a remnant
                should_delete = True
            
            # 3. Check for unfinished downloads or other fragments
            elif ext in {'.dat', '.piece_part', '.!ut'}:
                should_delete = True

            if should_delete:
                try:
                    file_path.unlink()
                    stats["deleted_files"] += 1
                except Exception as e:
                    print(f"Error deleting {file}: {e}")

        # 4. Attempt to delete the folder now that it's hopefully empty
        if current_dir != MUSIC_ROOT:
            try:
                # Check again if truly empty (excluding hidden/system files)
                if not os.listdir(root):
                    os.rmdir(root)
                    stats["deleted_folders"] += 1
                    print(f"[CLEAN] Deleted folder: {current_dir.relative_to(MUSIC_ROOT)}")
                else:
                    # If STILL not empty, it means there's a file we didn't catch (like a .zip or .doc)
                    # We'll leave it but report it
                    contents = os.listdir(root)
                    if len(contents) > 0:
                        print(f"[STUBBORN] {current_dir.relative_to(MUSIC_ROOT)} contains: {contents}")
            except: pass

    print(f"\n--- Nuclear Scrub Complete ---")
    print(f"Files Wiped:    {stats['deleted_files']}")
    print(f"Folders Pruned: {stats['deleted_folders']}")

if __name__ == "__main__":
    nuclear_scrub()
