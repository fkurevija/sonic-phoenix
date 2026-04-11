"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : polish_and_enrich_v5.py
Status      : HISTORICAL EVOLUTION
Description : Version 5 addressing Mutagen saving bugs and ID3 version mismatch crashes.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 15.5)
# Purpose: Master Polisher v5 with deep diagnostics.

import os
import json
import time
import urllib.request
import urllib.parse
import difflib
import re
from pathlib import Path
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
DATA_DIR = SORTED_ROOT.parent / ".data"
PROGRESS_FILE = DATA_DIR / "enrichment_progress_v3.json"

# API Endpoints
ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

# JUNK RADAR (Nuclear Domain Update for v6)
JUNK_PATTERNS = [
    r'(www\.)?[a-zA-Z0-9-]+\.(com|net|org|pk|in|me|biz|info|co|uk|cc|us)(\.[a-zA-Z]{2})?',
    r'jaynyctorrents', r'mp3zica', r'mr-jatt', r'wapking', r'freshmaza',
    r'songslover', r'pagalworld', r'djmaza', r'mp3mad', r'hungamatime',
    r'\[.*?\]', r'\(.*?\)', 
    r'128kbps', r'320kbps', r'vbr', r'hq', r'cdrip',
    r'official video', r'full song', r'remix by.*', r'dj .* remix',
    r'kbps', r'original clean', r'exclusive',
]

def denoise(text):
    if not text: return ""
    clean = text
    # Strip leading track numbers and trailing hyphens
    clean = re.sub(r'^(\d+[-.])+\s*', '', clean)
    for pattern in JUNK_PATTERNS:
        clean = re.sub(pattern, '', clean, flags=re.IGNORECASE)
    # Clean redundant spaces/punctuation
    clean = re.sub(r'\s+', ' ', clean).strip(' -_')
    return clean

def clean_alpha(s):
    """Strip all non-alphanumeric chars for bulletproof substring matching."""
    return re.sub(r'[^a-z0-9]', '', s.lower())

def get_fuzzy_ratio(s1, s2):
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

def is_match(q_art, q_tit, r_art, r_tit):
    """v6 Strict Subset Match: Handles collaborations and exact substring fits."""
    c_qa, c_qt = clean_alpha(q_art), clean_alpha(q_tit)
    c_ra, c_rt = clean_alpha(r_art), clean_alpha(r_tit)
    
    # Very weak inputs should fail
    if len(c_qa) < 2 and len(c_qt) < 2: return False
    
    # ARTIST: Subset match (e.g. 'eminem' in 'eminemrbxandstickyfingaz') or 80% fuzzy
    art_match = False
    if len(c_qa) > 2 and (c_qa in c_ra or c_ra in c_qa): art_match = True
    elif len(c_qa) > 2 and get_fuzzy_ratio(c_qa, c_ra) > 0.75: art_match = True
    
    # TITLE: Subset match or 80% fuzzy
    tit_match = False
    if len(c_qt) > 2 and (c_qt in c_rt or c_rt in c_qt): tit_match = True
    elif len(c_qt) > 2 and get_fuzzy_ratio(c_qt, c_rt) > 0.75: tit_match = True

    # Allow inverted (Title in Artist position) if it perfectly matches the result title
    inverted_match = len(c_qa) > 2 and (c_qa in c_rt or c_rt in c_qa)
    
    return art_match and tit_match or inverted_match

def get_tags_v6(file_path):
    artist, title = None, None
    try:
        if file_path.suffix.lower() == '.mp3':
            audio = EasyID3(file_path)
            artist = audio.get('artist', [None])[0]
            title = audio.get('title', [None])[0]
    except: pass

    # Normalize Unknowns
    if artist:
        check = clean_alpha(artist)
        if 'unknown' in check or 'noartist' in check or 'various' in check:
            artist = None

    # Smart Filename Parsing
    filename = file_path.stem
    if not artist:
        if ' - ' in filename:
            parts = filename.split(' - ')
            artist, title = parts[0], ' '.join(parts[1:])
        else:
            artist, title = file_path.parent.name, filename
    
    # Normalizing folder names like _Unknown_
    if artist:
        chk = clean_alpha(artist)
        if 'unknown' in chk or 'noartist' in chk or 'soundtrack' in chk: artist = ""
            
    return denoise(artist), denoise(title)

def fetch_official_v6(artist, title):
    """Fetch official metadata with strict subset matching."""
    queries = [f"{artist} {title}".strip()]
    if title: queries.append(title)
    if artist and ',' in artist: queries.append(f"{artist.split(',')[0]} {title}".strip())
    
    for query in queries:
        if not query: continue
        try:
            params = urllib.parse.urlencode({"term": query, "entity": "musicTrack", "limit": 10})
            url = f"{ITUNES_URL}?{params}"
            with urllib.request.urlopen(url) as response:
                data = json.loads(response.read().decode())
                for res in data.get('results', []):
                    res_art = res.get('artistName', '')
                    res_tit = res.get('trackName', '')
                    
                    if is_match(artist, title, res_art, res_tit):
                        return {
                            "artist": res_art, "title": res_tit, 
                            "album": res.get('collectionName', 'Unknown'),
                            "art_url": res.get('artworkUrl100', '').replace('100x100', '1000x1000')
                        }
            time.sleep(0.3)
        except: pass
    return None

def polish_v5():
    print("--- Phase 15.5: Master Polisher v5 (Deep Diagnostics) Started ---")
    
    # Collect All Files
    files = []
    for lang in [SORTED_ROOT / "English", SORTED_ROOT / "Hindi"]:
        if lang.exists():
            for root, _, fnames in os.walk(lang):
                for f in fnames:
                    if f.lower().endswith(('.mp3', '.flac')):
                        files.append(Path(root) / f)

    total = len(files)
    stats = {"synced": 0, "skipped": 0}

    for idx, file_path in enumerate(files):
        # 1. Parse & Denoise
        artist, title = get_tags_v6(file_path)
        
        # Check if already has art/lyrics next to file
        art_path = file_path.with_suffix('.jpg')
        lyr_path = file_path.with_suffix('.txt')
        
        # Normalize file path checking for unknown variants
        path_str = clean_alpha(str(file_path))
        is_clean_path = not any(x in path_str for x in ['unknown', 'noartist', 'songslover', 'pagalworld'])
        
        if art_path.exists() and lyr_path.exists() and is_clean_path:
            if idx % 100 == 0: print(f"[{idx}/{total}] Skipping (Clean): {title}")
            continue

        print(f"[{idx}/{total}] Checking: '{artist}' - '{title}'")
        
        meta = fetch_official_v6(artist, title)
        if meta:
            # Sync Tags
            try:
                if file_path.suffix.lower() == '.mp3':
                    audio = EasyID3(file_path)
                    audio['artist'], audio['title'], audio['album'] = meta['artist'], meta['title'], meta['album']
                    audio.save()
                
                # Fetch Assets
                if not art_path.exists(): urllib.request.urlretrieve(meta['art_url'], art_path)
                
                # Rename
                clean_t = "".join([c for c in meta['title'] if c.isalnum() or c in (' ', '-', '_')]).strip()
                new_path = file_path.parent / f"{clean_t}{file_path.suffix}"
                if new_path != file_path and not new_path.exists():
                    os.rename(file_path, new_path)
                    file_path = new_path
                
                print(f"  [SUCCESS] Officially Synced: {meta['title']}")
                stats["synced"] += 1
            except: pass
        else:
            print(f"  [SKIP] No high-confidence match found.")

        time.sleep(0.3)

if __name__ == "__main__":
    polish_v5()
