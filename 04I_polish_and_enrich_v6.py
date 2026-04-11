"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 4: Enrichment
Script Name : polish_and_enrich_v6.py
Status      : FINAL / CROWN JEWEL
Description : The absolute final enrichment state with bulletproof error handling.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 2: Identification & Enrichment (Internal Phase 15.6)
# Purpose: The ACTUAL Bulletproof Polisher with iTunes/LrcLib integration.

import os
import json
import time
import urllib.request
import urllib.parse
import difflib
import re
from pathlib import Path
from mutagen.easyid3 import EasyID3
try:
    from mutagen.flac import FLAC
except:
    pass

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")

ITUNES_URL = "https://itunes.apple.com/search"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"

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
    # DONT STRIP DIGITS GLOBALLY! It destroys 50 Cent and 2 Chainz.
    # ONLY strip if it looks like a track number: "01. " or "01- "
    clean = re.sub(r'^(\d+[-.])+\s*', '', clean)
    for pattern in JUNK_PATTERNS:
        clean = re.sub(pattern, '', clean, flags=re.IGNORECASE)
    clean = clean.replace('_', ' ')
    clean = re.sub(r'\s+', ' ', clean).strip(' -')
    return clean

def clean_alpha(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())

def get_fuzzy_ratio(s1, s2):
    return difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

def is_match(q_art, q_tit, r_art, r_tit):
    c_qa, c_qt = clean_alpha(q_art), clean_alpha(q_tit)
    c_ra, c_rt = clean_alpha(r_art), clean_alpha(r_tit)
    if len(c_qa) < 2 and len(c_qt) < 2: return False
    
    art_match = False
    if len(c_qa) > 2 and (c_qa in c_ra or c_ra in c_qa): art_match = True
    elif len(c_qa) > 2 and get_fuzzy_ratio(c_qa, c_ra) > 0.7: art_match = True
    
    tit_match = False
    if len(c_qt) > 2 and (c_qt in c_rt or c_rt in c_qt): tit_match = True
    elif len(c_qt) > 2 and get_fuzzy_ratio(c_qt, c_rt) > 0.7: tit_match = True

    # If ID3 tags are completely backwards (Artist is Title, Title is Artist)
    inverted_match = (
        len(c_qa) > 2 and len(c_qt) > 2 
        and (c_qa in c_rt or c_rt in c_qa) 
        and (c_qt in c_ra or c_ra in c_qt)
    )
    
    return (art_match and tit_match) or inverted_match

def get_tags(file_path):
    artist, title = None, None
    try:
        if file_path.suffix.lower() == '.mp3':
            audio = EasyID3(file_path)
            artist = audio.get('artist', [None])[0]
            title = audio.get('title', [None])[0]
    except: pass

    if artist:
        chk = clean_alpha(artist)
        if 'unknown' in chk or 'noartist' in chk or 'various' in chk: artist = None

    filename = file_path.stem
    if not artist:
        if ' - ' in filename:
            parts = filename.split(' - ', 1)
            artist, title = parts[0], parts[1]
        else:
            artist, title = file_path.parent.name, filename
            
    if artist:
        chk = clean_alpha(artist)
        if 'unknown' in chk or 'noartist' in chk or 'soundtrack' in chk: artist = ""
            
    return denoise(artist), denoise(title)

def get_search_queries(artist, title):
    queries = []
    # If the string STILL has a leading track number without a dash (e.g. "04 2 Chainz"), safely omit the "04"
    s_art = artist
    if s_art and s_art.split() and s_art.split()[0].isdigit():
        s_art = " ".join(s_art.split()[1:])
    s_tit = title
    if s_tit and s_tit.split() and s_tit.split()[0].isdigit():
        s_tit = " ".join(s_tit.split()[1:])
    queries.append(f"{s_art} {s_tit}".strip())
    if s_art and ',' in s_art: queries.append(f"{s_art.split(',')[0]} {s_tit}".strip())
    if s_tit: queries.append(s_tit)
    return queries

def fetch_official(artist, title):
    search_queries = get_search_queries(artist, title)
    for query in search_queries:
        if len(query) < 2: continue
        
        retries = 3
        while retries > 0:
            try:
                # Add country=GB to potentially bypass local IP layer-7 rate limits
                params = urllib.parse.urlencode({"term": query, "entity": "musicTrack", "limit": 10, "country": "GB"})
                url = f"{ITUNES_URL}?{params}"
                req = urllib.request.Request(url, headers={'User-Agent': 'iTunes/12.12.9 (Windows; Microsoft Windows 10 x64)'})
                with urllib.request.urlopen(req) as response:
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
                time.sleep(1.5) # Slower, respectful baseline pace
                break # Success or no match
            except urllib.error.HTTPError as e:
                if e.code in (403, 429):
                    print(f"  [RATE LIMIT] Apple blocked us ({e.code}). Sleeping 5s before retry...")
                    time.sleep(5)
                    retries -= 1
                else:
                    break
            except Exception as e:
                break
    return None

def fetch_lyrics(artist, title):
    try:
        params = urllib.parse.urlencode({"q": f"{artist} {title}"})
        req = urllib.request.Request(f"{LRCLIB_SEARCH_URL}?{params}", headers={'User-Agent': 'MusicPolisher/1.0'})
        with urllib.request.urlopen(req) as response:
            results = json.loads(response.read().decode())
            for res in results:
                if is_match(artist, title, res.get('artistName', ''), res.get('trackName', '')):
                    return res.get('plainLyrics', res.get('syncedLyrics', None))
    except Exception as e:
        pass
    return None

def rename_file(file_path, official_title):
    try:
        clean_title = "".join([c for c in official_title if c.isalnum() or c in (' ', '-', '_')]).strip()
        new_path = file_path.parent / f"{clean_title}{file_path.suffix}"
        if file_path == new_path: return file_path
        counter = 1
        while new_path.exists():
            new_path = file_path.parent / f"{clean_title} ({counter}){file_path.suffix}"
            counter += 1
        os.rename(file_path, new_path)
        return new_path
    except: return file_path

def polish_and_enrich():
    print("--- Phase 15.6: The ACTUAL Bulletproof Polisher Started ---")
    files_to_process = []
    for lang in [SORTED_ROOT / "English", SORTED_ROOT / "Hindi"]:
        if lang.exists():
            for root, _, files in os.walk(lang):
                for f in files:
                    if f.lower().endswith(('.mp3', '.flac')):
                        files_to_process.append(Path(root) / f)

    total = len(files_to_process)
    for idx, fpath in enumerate(files_to_process):
        art, tit = get_tags(fpath)
        
        art_path = fpath.with_suffix('.jpg')
        lyr_path = fpath.with_suffix('.txt')
        ps = clean_alpha(str(fpath))
        is_cln = not any(x in ps for x in ['unknown', 'noartist', 'songslover', 'pagalworld'])
        
        if art_path.exists() and lyr_path.exists() and is_cln:
            if idx % 100 == 0: print(f"[{idx}/{total}] Skipping (Clean): {tit}")
            continue

        print(f"[{idx}/{total}] Checking: '{art}' - '{tit}'")
        
        meta = fetch_official(art, tit)
        curr_file = fpath
        
        if meta:
            # 1. Tags
            try:
                if curr_file.suffix.lower() == '.mp3':
                    aud = EasyID3(curr_file)
                    aud['artist'], aud['title'], aud['album'] = meta['artist'], meta['title'], meta['album']
                    aud.save()
                elif curr_file.suffix.lower() == '.flac':
                    aud = FLAC(curr_file)
                    aud['artist'], aud['title'], aud['album'] = meta['artist'], meta['title'], meta['album']
                    aud.save()
            except: pass
            
            # 2. Rename
            new_file = rename_file(curr_file, meta['title'])
            if new_file != curr_file:
                print(f"  [RENAME] {curr_file.name} -> {new_file.name}")
                curr_file = new_file
            
            # 3. Art
            apath = curr_file.with_suffix('.jpg')
            if not apath.exists():
                try:
                    urllib.request.urlretrieve(meta['art_url'], apath)
                    print(f"  [ART] Success (1000x1000)")
                except: pass
            
            # 4. Lyrics
            lpath = curr_file.with_suffix('.txt')
            if not lpath.exists():
                lyrics = fetch_lyrics(meta['artist'], meta['title'])
                if lyrics:
                    try:
                        with open(lpath, 'w', encoding='utf-8') as f: f.write(lyrics)
                        print(f"  [LYRICS] Success")
                    except: pass
            
            print(f"  [SUCCESS] Officially Synced: {meta['title']}")
        else:
            print(f"  [SKIP] No matches found on iTunes.")
        time.sleep(0.3)

if __name__ == "__main__":
    polish_and_enrich()
