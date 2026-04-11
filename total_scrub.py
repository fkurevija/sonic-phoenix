# PHASE 4: Cleanup & Finalization (Internal Phase 11)
# Purpose: Total Root Clearance that removes all unprotected folders from the root.

import os
import shutil
import stat
from pathlib import Path

# Configuration
MUSIC_ROOT = Path(r"t:\Music")

def remove_readonly(func, path, excinfo):
    """Error handler for shutil.rmtree to remove read-only attribute."""
    os.chmod(path, stat.S_IWRITE)
    func(path)

def total_scrub():
    print("--- Phase 11: Total Root Clearance Started ---")
    
    stats = {"deleted_files": 0, "deleted_folders": 0}
    
    # We protect only these 3 folders
    protected = {"sonic-phoenix", "Sorted", ".venv", ".agents", "ffmpeg", "Duplicates_Staging"}

    for item in MUSIC_ROOT.iterdir():
        if item.name in protected:
            continue
            
        print(f"[CLEAN] Removing: {item.name}...")
        
        try:
            if item.is_dir():
                # For directories, we use a robust rmtree that handles read-only files
                shutil.rmtree(item, onerror=remove_readonly)
                stats["deleted_folders"] += 1
            else:
                # For files, we clear read-only first
                os.chmod(item, stat.S_IWRITE)
                item.unlink()
                stats["deleted_files"] += 1
        except Exception as e:
            print(f"  [ERROR] Could not remove {item.name}: {e}")

    print(f"\n--- Total Clearance Complete ---")
    print(f"Folders Removed: {stats['deleted_folders']}")
    print(f"Root Files Removed: {stats['deleted_files']}")
    print("t:\Music is now clean (excluding managed folders).")

if __name__ == "__main__":
    total_scrub()
