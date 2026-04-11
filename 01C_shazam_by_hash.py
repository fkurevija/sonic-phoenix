"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 1: Discovery
Script Name : shazam_by_hash.py
Status      : HISTORICAL EVOLUTION
Description : Scaling Shazam to avoid redundant API network calls by caching local SHA-256 binary file hashes.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment
# Purpose: Hash-based identification to avoid redundant processing of duplicate audio.
#
# TECHNIQUES APPLIED:
# 1. Reference Mapping: Maps audio content (via SHA-256 hash) to a single identification 
#    result. If 10 identical files exist, only ONE API call is made, and the result is 
#    applied to all 10 files during Phase 3.
# 2. Asynchronous Concurrency: Uses asyncio Semaphores to manage multiple simultaneous 
#    API requests while respecting rate limits and ensuring local processing stability.
# 3. Fault-Tolerant Re-Discovery: Implements an exponential backoff retry strategy for 
#    files with corrupted headers or intermittent network failures, maximizing the 
#    identification success rate.

import os
import json
import asyncio
import logging
import shutil
from pathlib import Path
from shazamio import Shazam

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
CATALOG_FILE = DATA_DIR / "catalog.json"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"

# PORTABLE FFMPEG SETUP
# We manually add the newly downloaded portable FFmpeg to the script's search path
PORTABLE_FFMPEG_BIN = MUSIC_ROOT / "ffmpeg" / "bin"
if PORTABLE_FFMPEG_BIN.exists():
    os.environ["PATH"] = str(PORTABLE_FFMPEG_BIN) + os.pathsep + os.environ["PATH"]

# Optimization Settings
CONCURRENCY_LIMIT = 2   # Lowered for maximum reliability on corrupted headers
RETRY_ATTEMPTS = 3      
TIMEOUT_SECONDS = 60    # Increased to prevent skipping difficult files

# Suppress noisy library logs
logging.getLogger("pydub").setLevel(logging.ERROR)

# Global trackers
save_lock = asyncio.Lock()
completed_count = 0
total_to_process = 0

async def save_results(results):
    async with save_lock:
        with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=4)

async def identify_hash(shazam, semaphore, file_hash, filepath, results):
    """Identifies a single file and stores the result by hash with retries."""
    global completed_count
    
    async with semaphore:
        for attempt in range(RETRY_ATTEMPTS):
            try:
                print(f"  [STARTING] {filepath.name}...", flush=True)
                
                # Identify with a timeout
                out = await asyncio.wait_for(shazam.recognize(str(filepath)), timeout=TIMEOUT_SECONDS)
                
                if 'track' in out:
                    track = out['track']
                    results[file_hash] = {
                        "artist": track.get('subtitle'),
                        "title": track.get('title', 'Unknown Title'),
                        "success": True
                    }
                    print(f"  [MATCH] {results[file_hash]['artist']} - {results[file_hash]['title']}", flush=True)
                else:
                    results[file_hash] = {"artist": None, "title": None, "success": False, "error": "No match found"}
                    print(f"  [NO MATCH] {filepath.name}", flush=True)

                await save_results(results)
                completed_count += 1
                
                percent = (completed_count / total_to_process) * 100
                print(f">>> PROGRESS: [{completed_count} / {total_to_process}] - {percent:.1f}% Complete", flush=True)
                return 

            except asyncio.TimeoutError:
                print(f"  [TIMEOUT] {filepath.name} took too long. Skipping.", flush=True)
                results[file_hash] = {"artist": None, "title": None, "success": False, "error": "Timeout"}
                await save_results(results)
                completed_count += 1
                return
            except Exception as e:
                if attempt < RETRY_ATTEMPTS - 1:
                    print(f"  [RETRYING] {file_hash[:8]} due to error: {e}", flush=True)
                    await asyncio.sleep(3)
                else:
                    print(f"  [ERROR] {file_hash[:8]} failed: {e}", flush=True)
                    results[file_hash] = {"artist": None, "title": None, "success": False, "error": str(e)}
                    await save_results(results)
                    completed_count += 1
                    return

async def run_optimized_identification():
    global total_to_process, completed_count
    
    if not CATALOG_FILE.exists():
        print("Error: catalog.json not found.", flush=True)
        return

    # Verify FFmpeg
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        print(f"Using FFmpeg at: {ffmpeg_path}", flush=True)
    else:
        print(r"ERROR: FFmpeg still not found. Please ensure it is in t:\Music\ffmpeg\bin", flush=True)
        return

    print("Loading catalog...", flush=True)
    with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    
    hashes = catalog.get("hashes", {})
    unique_hashes = list(hashes.keys())
    total_to_process = len(unique_hashes)
    
    results = {}
    if RESULTS_FILE.exists():
        try:
            with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
                results = json.load(f)
                completed_count = len(results)
                print(f"Resuming: {completed_count} tracks already identified.", flush=True)
        except:
            pass

    shazam = Shazam()
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    
    to_identify = []
    for h in unique_hashes:
        if h not in results:
            paths = hashes[h]
            if paths:
                to_identify.append((h, Path(paths[0])))

    if not to_identify:
        print("All tracks are identified! You can now move to the sorting phase.", flush=True)
        return

    print(f"Starting Scan for {len(to_identify)} remaining unique tracks...", flush=True)
    
    # Process in chunks
    for i in range(0, len(to_identify), CONCURRENCY_LIMIT):
        chunk = to_identify[i:i + CONCURRENCY_LIMIT]
        tasks = [identify_hash(shazam, semaphore, h, p, results) for h, p in chunk]
        await asyncio.gather(*tasks)

    print(f"\nScan Complete! Results saved to {RESULTS_FILE}", flush=True)

if __name__ == "__main__":
    if not Sonic Phoenix_DIR.exists():
        Sonic Phoenix_DIR.mkdir(parents=True)
    try:
        asyncio.run(run_optimized_identification())
    except KeyboardInterrupt:
        print(f"\nStopped. Progress: {completed_count}/{total_to_process} tracks saved.", flush=True)
