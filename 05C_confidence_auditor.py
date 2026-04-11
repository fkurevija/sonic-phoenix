"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : confidence_auditor.py
Status      : HISTORICAL EVOLUTION
Description : Reviewing algorithm confidence intervals for the NLP detector.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 4: Cleanup & Finalization (Internal Phase 13A)
# Purpose: High-Confidence Audit that assigns confidence scores to language sorting.

import os
import json
import urllib.request
import urllib.parse
from pathlib import Path
from langdetect import detect, detect_langs, DetectorFactory

# Consistent results
DetectorFactory.seed = 0

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
Sonic Phoenix_DIR = MUSIC_ROOT / "sonic-phoenix"
RESULTS_FILE = DATA_DIR / "shazam_hash_results.json"
SORTED_ROOT = MUSIC_ROOT / "Sorted"

# High-Confidence Filters
HINDI_GENRES = {"bollywood", "indian", "world", "indian classical", "ghazal", "filmi", "sufi", "bhangra"}
ENGLISH_GENRES = {"pop", "rock", "dance", "electronic", "hip-hop", "rap", "metal", "country", "jazz", "r&b", "soul"}

def get_artist_info_itunes(artist):
    """Query iTunes API for primary genre of an artist."""
    try:
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(artist)}&entity=musicArtist&limit=1"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            if data['resultCount'] > 0:
                results = data['results'][0]
                return results.get('primaryGenreName', 'Unknown').lower(), results.get('country', 'Unknown')
    except: pass
    return "Unknown", "Unknown"

def audit_library():
    print("--- Phase 13A: High-Confidence Audit Started ---")
    
    if not RESULTS_FILE.exists():
        print("Error: Shazam results not found.")
        return

    with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
        shazam_results = json.load(f)

    audit_log = []
    stats = {"Hindi": 0, "English": 0, "Review Needed": 0}
    artist_cache = {}

    # 1. Walk through Sorted
    for root, dirs, files in os.walk(SORTED_ROOT):
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() not in {'.mp3', '.flac', '.m4a'}: continue
            
            score_hindi = 0
            score_english = 0
            reasons = []
            
            # --- SIGNAL 1: LYRICS ---
            lyric_file = file_path.with_suffix('.txt')
            if lyric_file.exists():
                try:
                    with open(lyric_file, 'r', encoding='utf-8') as f:
                        text = f.read()[:500] 
                    if len(text) > 20:
                        langs = detect_langs(text)
                        primary = langs[0]
                        if primary.lang in ['hi', 'pa', 'ur']:
                            score_hindi += 10
                            reasons.append(f"Lyrics:{primary.lang}({primary.prob:.2f})")
                        elif primary.lang == 'en':
                            score_english += 10
                            reasons.append(f"Lyrics:en({primary.prob:.2f})")
                except: pass

            # --- SIGNAL 2: SHAZAM METADATA ---
            # We'd need the hash here. Let's rely on Artist name for now or do a quick hash.
            # (Assuming folder structure: Lang/Artist/Album)
            parts = file_path.relative_to(SORTED_ROOT).parts
            current_lang = parts[0]
            artist = parts[1] if len(parts) > 1 else "Unknown"
            
            # --- SIGNAL 3: ITUNES API ---
            if artist not in artist_cache:
                print(f"  [API] Looking up {artist}...")
                genre, country = get_artist_info_itunes(artist)
                artist_cache[artist] = (genre, country)
            
            genre, country = artist_cache[artist]
            
            if any(g in genre for g in HINDI_GENRES) or country == "IND":
                score_hindi += 5
                reasons.append(f"ArtistGenre:{genre}")
            if any(g in genre for g in ENGLISH_GENRES) and country != "IND":
                score_english += 5
                reasons.append(f"ArtistGenre:{genre}")

            # FINAL CLASSIFICATION
            final_choice = "Review Needed"
            if score_hindi > score_english:
                final_choice = "Hindi"
            elif score_english > score_hindi:
                final_choice = "English"
            elif current_lang == "English": # Default to current if tied
                final_choice = "English"
            
            stats[final_choice] += 1
            audit_log.append({
                "file": file,
                "current": current_lang,
                "target": final_choice,
                "reasons": ", ".join(reasons)
            })

    # Save Audit Report
    with open(Sonic Phoenix_DIR / "confidence_report.json", 'w', encoding='utf-8') as f:
        json.dump(audit_log, f, indent=4)

    print(f"\n--- Audit Summary ---")
    print(f"Hindi:       {stats['Hindi']}")
    print(f"English:     {stats['English']}")
    print(f"Uncertain:   {stats['Review Needed']}")
    print(f"Report saved to sonic-phoenix/confidence_report.json")

if __name__ == "__main__":
    audit_library()
