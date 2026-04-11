"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : scan_remnants.py
Status      : HISTORICAL EVOLUTION
Description : Sweeping the working directory for un-processed leftovers.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 1: Cataloging & Metadata Extraction
# Purpose: Scans remnants and unidentified files to attempt Shazam identification.

import os
import json
import asyncio
import hashlib
import shutil
from pathlib import Path
from shazamio import Shazam

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"
REMNANTS_DIR = MUSIC_ROOT / "Sorted" / "Unidentified" / "Remnants"

# FFmpeg Setup
FFMPEG_BIN = MUSIC_ROOT / "ffmpeg" / "bin"
if FFMPEG_BIN.exists():
    os.environ["PATH"] = str(FFMPEG_BIN) + os.pathsep + os.environ["PATH"]

CONCURRENCY_LIMIT = 2
RETRY_ATTEMPTS = 2
TIMEOUT_SECONDS = 45

def get_hash(file_path):
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        h.update(f.read(1024 * 1024))
    return h.hexdigest()

async def scan_remnants():
    print("--- Phase 9: Target Remnant Scan Started ---")
    
    if not REMNANTS_DIR.exists():
        print("Error: Remnants folder not found.")
        return

    # Load existing results
    if RESULTS_FILE.exists():
        with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
            results = json.load(f)
    else:
        results = {}

    shazam = Shazam()
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    
    files_to_scan = []
    for f in REMNANTS_DIR.iterdir():
        if f.is_file() and f.suffix.lower() == ".mp3":
            h = get_hash(f)
            # Only scan if not already successfully identified
            if h not in results or not results[h].get("success"):
                files_to_scan.append((h, f))

    if not files_to_scan:
        print("No new remnants to scan.")
        return

    print(f"Total Remnants to Scan: {len(files_to_scan)}")
    
    tasks = []
    for h, f in files_to_scan:
        tasks.append(identify_task(shazam, semaphore, h, f, results))
    
    await asyncio.gather(*tasks)
    
    # Final Save
    with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=4)
        
    print(f"\n--- Scan Complete ---")
    print(f"Items Updated: {len(files_to_scan)}")

async def identify_task(shazam, semaphore, h, f, results):
    async with semaphore:
        for attempt in range(RETRY_ATTEMPTS):
            try:
                print(f"  [SCANNING] {f.name}...")
                out = await asyncio.wait_for(shazam.recognize(str(f)), timeout=TIMEOUT_SECONDS)
                
                if 'track' in out:
                    track = out['track']
                    results[h] = {
                        "artist": track.get('subtitle'),
                        "title": track.get('title', 'Unknown Title'),
                        "album": track.get('sections', [{}])[0].get('metadata', [{}])[0].get('text', 'Unknown Album') if 'sections' in track else 'Unknown Album',
                        "success": True
                    }
                    print(f"  [MATCH] {results[h]['artist']} - {results[h]['title']}")
                else:
                    results[h] = {"success": False, "error": "No match found"}
                    print(f"  [NO MATCH] {f.name}")
                break
            except Exception as e:
                if attempt == RETRY_ATTEMPTS - 1:
                    results[h] = {"success": False, "error": str(e)}
                    print(f"  [ERROR] {f.name}: {e}")
                else:
                    await asyncio.sleep(2)

if __name__ == "__main__":
    asyncio.run(scan_remnants())
