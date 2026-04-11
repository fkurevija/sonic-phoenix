"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : high_confidence_resort.py
Status      : HISTORICAL EVOLUTION
Description : Re-evaluating low-confidence tracks against the established JSON catalog.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization (Internal Phase 13.2)
# Purpose: Cache-Powered Re-Sorting to differentiate between English and Hindi libraries.
#
# TECHNIQUES APPLIED:
# 1. Genre-Weighted Confidence Scoring: Uses the iTunes API to fetch the primary genre 
#    of an artist and checks it against a high-probability "Hindi Genre" set (Bollywood, 
#    Ghazal, etc.), assigning a linguistic classification with quantifiable confidence.
# 2. NLP Lyric Cross-Validation: For tracks with unknown or ambiguous genres, the system 
#    analyzes the first 500 characters of the associated .txt lyric file using 
#    'langdetect' to confirm the actual language of the audio content.
# 3. Persistent Identity Caching: Stores confirmed artist-to-language mappings in 
#    'artist_identity_cache.json' to minimize API calls and ensure consistent sorting 
#    across future sessions.

import os
import json
import urllib.request
import urllib.parse
import time
from pathlib import Path
from langdetect import detect, DetectorFactory

# Set seed for consistent language detection
DetectorFactory.seed = 0

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
DATA_DIR = SORTED_ROOT.parent / ".data"
ENGLISH_ROOT = SORTED_ROOT / "English"
HINDI_ROOT = SORTED_ROOT / "Hindi"
CACHE_FILE = DATA_DIR / "artist_identity_cache.json"

# High-Confidence Keywords
HINDI_GENRES = {"bollywood", "indian", "world", "indian classical", "ghazal", "filmi", "sufi", "bhangra", "punjabi"}

# Pre-extracted confirmed Hindi artists from previous run
HINDI_CONFIRMED = {
    "Aadesh Shrivastava et al", "Abhijeet", "Amir Jamal", "Amrinder Gill", "Anaida", "Anand Raj Anand", 
    "Anu Malik & Neeraj Shridhar", "Anusha Mani", "Armaan Malik", "Arvinder Singh", "Asha Bhosle", "Aslam", 
    "Ayushmann Khurrana", "Benny Dayal", "Bhupinder Singh", "Craig Pruess", "DJ Sanj", "Ganesh Hegde", 
    "Ghulam Ali", "Himesh Reshammiya", "Himesh Reshammiya, Krishna & Ahir", "Ilaiyaraaja & K. J. Yesudas", 
    "Indian Ocean", "Jasleen Royal", "Jassi Sidhu", "Jatin-Lalit", "Jawad Ahmad", "Jaz Dhami", "Jazzy B", 
    "Jigar Saraiya & Priya Saraiya", "Kamaal Khan", "Khaled", "Kishore Kumar & Asha Bhosle", "Kumar Sanu", 
    "Kumar Sanu & Kavita Krishnamurthy", "Kumar Sanu, Nadeem Shravan & Sameer", "Lucky Ali", "Mika Singh", 
    "Mohd. Rafi & Chorus", "Neeraj Shridhar", "Nitin Bali", "Palak Muchhal", "Panjabi Hit Squad", 
    "Partners In Rhyme", "R.D. Burman", "Rabbi Shergill", "Rani Randeep", "Rashid Ali", "Rashid Khan", 
    "Ravi Shankar", "RDB", "Remo Fernandes", "Robert Uhlmarash", "Satinath Mukhopadhyay", "Shaan", 
    "Shaan & Kailash Kher", "Shaan & Vishal & Shekhar", "Shailendra Singh", "Shefali Alvares", "Sukhbir", 
    "Sukriti Kakar & Siddharth Mahadevan", "Sultana & Jyoti Nooran", "Te Vaka", "Wes", "Yo Yo Honey Singh", 
    "Yo Yo Honey Singh et al", "Arijit Singh", "Shreya Ghoshal", "Shankar Ehsaan Loy", "Mohit Chauhan"
}

artist_cache = {}

def load_cache():
    if CACHE_FILE.exists():
        with open(CACHE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {name: "bollywood" for name in HINDI_CONFIRMED}

def save_cache(cache):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, indent=4)

def get_itunes_genre(artist):
    if artist in artist_cache:
        return artist_cache[artist]
    
    try:
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(artist)}&entity=musicArtist&limit=1"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode())
            if data['resultCount'] > 0:
                genre = data['results'][0].get('primaryGenreName', 'Unknown').lower()
                artist_cache[artist] = genre
                return genre
    except: pass
    artist_cache[artist] = "unknown"
    return "unknown"

def audit_and_resort():
    global artist_cache
    print("--- Phase 13.2: Cache-Powered Re-Sorting Started ---")
    
    artist_cache = load_cache()
    
    if not ENGLISH_ROOT.exists():
        print("Error: English folder not found.")
        return

    stats = {"moved_to_hindi": 0, "stayed_english": 0}
    HINDI_ROOT.mkdir(exist_ok=True)

    # Process English folder
    for artist_dir in ENGLISH_ROOT.iterdir():
        if not artist_dir.is_dir(): continue
        
        artist_name = artist_dir.name
        
        # Check cache/keywords
        genre = artist_cache.get(artist_name, get_itunes_genre(artist_name))
        is_hindi = any(g in genre.lower() for g in HINDI_GENRES) or artist_name in HINDI_CONFIRMED
        
        final_target_lang = HINDI_ROOT if is_hindi else ENGLISH_ROOT
        
        print(f"[AUDIT] {artist_name} ({genre}) -> {'Hindi' if is_hindi else 'English'}")
        
        # Walk Artist contents
        items = list(artist_dir.iterdir())
        for item in items:
            files_to_process = []
            if item.is_file(): files_to_process.append(item)
            elif item.is_dir(): files_to_process.extend([f for f in item.iterdir() if f.is_file()])

            for file in files_to_process:
                if file.suffix.lower() not in {'.mp3', '.flac', '.m4a'}: continue
                
                # Double-check with lyrics if available
                track_is_hindi = is_hindi
                lyric_file = file.with_suffix('.txt')
                if not track_is_hindi and lyric_file.exists():
                    try:
                        with open(lyric_file, 'r', encoding='utf-8') as f:
                            text = f.read()[:500]
                        if len(text) > 20:
                            top_lang = detect(text)
                            if top_lang in ['hi', 'pa', 'ur']:
                                track_is_hindi = True
                                print(f"  [LYRIC MATCH] {file.name} -> Hindi")
                    except: pass

                dest_lang = HINDI_ROOT if track_is_hindi else ENGLISH_ROOT
                dest_artist_dir = dest_lang / artist_name
                dest_artist_dir.mkdir(exist_ok=True)
                dest_path = dest_artist_dir / file.name

                if dest_path != file:
                    try:
                        if dest_path.exists(): dest_path = dest_path.with_stem(f"{dest_path.stem}_dup")
                        os.replace(file, dest_path)
                        if lyric_file.exists():
                            os.replace(lyric_file, dest_path.with_suffix('.txt'))
                        
                        if dest_lang == HINDI_ROOT:
                            stats["moved_to_hindi"] += 1
                            print(f"  [MOVE] -> Hindi: {file.name}")
                    except Exception as e:
                        print(f"  [ERROR] {e}")

    save_cache(artist_cache)
    
    # Prune
    print("\n[CLEANUP] Pruning empty folders...")
    for root, dirs, files in os.walk(SORTED_ROOT, topdown=False):
        if not os.listdir(root):
            try: os.rmdir(root)
            except: pass

    print(f"\n--- Re-Sorting Complete ---")
    print(f"Moved to Hindi:   {stats['moved_to_hindi']}")

if __name__ == "__main__":
    audit_and_resort()
