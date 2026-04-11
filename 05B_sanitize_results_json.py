"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : sanitize_results_json.py
Status      : HISTORICAL EVOLUTION
Description : Stripping out junk metadata tags before final migration.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

import json
from pathlib import Path

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
RESULTS_FILE = Sonic Phoenix_DIR / "shazam_hash_results.json"

def sanitize_string(name, max_length=50):
    if not name: return "Unknown"
    
    # Handle long comma lists
    if "," in name and len(name) > max_length:
        parts = [p.strip() for p in name.split(",")]
        if len(parts) > 1:
            name = f"{parts[0]} et al"
            
    # Final truncation
    return name.strip()[:max_length]

def sanitize_results():
    if not RESULTS_FILE.exists():
        print("No results file found to sanitize.")
        return

    print("Sanitizing shazam_hash_results.json...")
    with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
        results = json.load(f)

    count = 0
    for h, data in results.items():
        if data.get("success"):
            old_artist = data.get("artist", "")
            old_title = data.get("title", "")
            
            new_artist = sanitize_string(old_artist, 40)
            new_title = sanitize_string(old_title, 60)
            
            if new_artist != old_artist or new_title != old_title:
                data["artist"] = new_artist
                data["title"] = new_title
                count += 1

    with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=4)

    print(f"Sanitization complete! Updated {count} records with shorter names.")

if __name__ == "__main__":
    sanitize_results()
