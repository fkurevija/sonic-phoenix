"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 1: Discovery
Script Name : test_matching.py
Status      : HISTORICAL EVOLUTION
Description : Diagnostics to test fuzzy string matching on Shazam artist payloads.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 6: Matching Validation (Internal Phase 15.2.3)
# Purpose: Test search accuracy on a small sample before full sync.

from pathlib import Path
from spotify_sync_engine import SyncEngine, get_track_metadata
import os

SORTED_ROOT = Path(r"t:\Music\Sorted")

def test_samples():
    print("--- Spotify Matching Test (Sample 10) ---")
    engine = SyncEngine()
    
    samples = []
    for root, dirs, files in os.walk(SORTED_ROOT):
        for file in files:
            if file.lower().endswith(('.mp3', '.flac')):
                samples.append(Path(root) / file)
                if len(samples) >= 10: break
        if len(samples) >= 10: break

    results = []
    for s in samples:
        meta = get_track_metadata(s)
        print(f"\nLocal File: {s.name}")
        print(f"Meta:       {meta['artist']} - {meta['title']}")
        
        match = engine.search_spotify(meta['title'], meta['artist'])
        if match:
            print(f"Match:      [OK] {match['name']} by {match['artists'][0]['name']}")
            results.append(True)
        else:
            print(f"Match:      [MISS] No Spotify results found.")
            results.append(False)

    print(f"\n--- Test Results: {sum(results)}/10 Match Rate ---")
    print("If this looks good, run 'python sonic-phoenix/spotify_sync_engine.py' for the full library.")

if __name__ == "__main__":
    test_samples()
