"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 1: Discovery
Script Name : shazam_all_files.py
Status      : HISTORICAL EVOLUTION
Description : The full 20-way concurrent Shazam pipeline that ran against 5,032 local files to build the ground truth.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment
# Purpose: High-concurrency mass identification using Shazam.

import os
import json
import asyncio
from pathlib import Path
from shazamio import Shazam

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
RESULTS_FILE = DATA_DIR / "shazam_final_results.json"
CONCURRENCY_LIMIT = 20  # How many songs to identify at once over the network

async def identify_file(shazam, semaphore, filepath, results):
    """Identifies a single file and stores the result."""
    if str(filepath) in results:
        return

    async with semaphore:
        try:
            # We only upload a snippet (shazamio handles this) to save bandwidth
            out = await shazam.recognize(str(filepath))
            
            if 'track' in out:
                track = out['track']
                results[str(filepath)] = {
                    "artist": track.get('subtitle'),
                    "title": track.get('title'),
                    "genres": track.get('genres', {}).get('primary', 'Unknown'),
                    "success": True
                }
                print(f"MATCH: {results[str(filepath)]['artist']} - {results[str(filepath)]['title']}")
            else:
                results[str(filepath)] = {"artist": None, "title": None, "success": False, "error": "No match found"}
                print(f"NO MATCH: {filepath.name}")
        except Exception as e:
            # results[str(filepath)] = {"artist": None, "title": None, "success": False, "error": str(e)}
            print(f"ERROR processing {filepath.name}: {e}")

async def run_mass_identification():
    # Load existing results to allow resume
    results = {}
    if RESULTS_FILE.exists():
        try:
            with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
                results = json.load(f)
                print(f"Resuming... Loaded {len(results)} existing identifications.")
        except:
            pass

    shazam = Shazam()
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    
    # Gather all audio files
    extensions = {'.mp3', '.m4a', '.flac', '.wav', '.ogg'}
    all_files = []
    
    print("Gathering file list...")
    for root, dirs, files in os.walk(MUSIC_ROOT):
        if "sonic-phoenix" in root or ".gemini" in root:
            continue
        for file in files:
            path = Path(root) / file
            if path.suffix.lower() in extensions:
                if str(path) not in results:
                    all_files.append(path)

    if not all_files:
        print("All files already processed!")
        return

    print(f"Starting identification for {len(all_files)} files...")
    
    # We process in chunks to save the file periodically
    chunk_size = 100
    for i in range(0, len(all_files), chunk_size):
        chunk = all_files[i:i + chunk_size]
        tasks = [identify_file(shazam, semaphore, f, results) for f in chunk]
        await asyncio.gather(*tasks)
        
        # Periodic save
        with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=4)
        
        print(f"Progress: {min(i + chunk_size, len(all_files))}/{len(all_files)} files processed...")

    print(f"\nCleanup Identification Complete! Results saved to {RESULTS_FILE}")

if __name__ == "__main__":
    if not Sonic Phoenix_DIR.exists():
        Sonic Phoenix_DIR.mkdir(parents=True)
    asyncio.run(run_mass_identification())
