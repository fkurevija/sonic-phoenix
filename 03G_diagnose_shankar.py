"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : diagnose_shankar.py
Status      : HISTORICAL EVOLUTION
Description : Targeted debugging script to address specific edge cases in Bollywood feature credits.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

import os
import re
from pathlib import Path
from mutagen.easyid3 import EasyID3

ROOT = Path(r"T:\Music\Sorted\Hindi\Shankar-Ehsaan-Loy")

MASTER_ARTIST_MAP = {
    "SHANKAR EHSAAN LOY": "Shankar Ehsaan Loy",
    "SHANKAR-EHSAAN-LOY": "Shankar Ehsaan Loy",
    "SHANKAR, EHSAAN, LOY": "Shankar Ehsaan Loy",
}

def clean_artist_name(name):
    if not name: return "Unknown"
    name = name.strip()
    for key, val in MASTER_ARTIST_MAP.items():
        if name.upper() == key.upper(): return val
    separators = [r" & ", r", ", r" feat ", r" ft ", r" feat. ", r" and ", r"; ", r" featuring ", r" Featuring "]
    pattern = "|".join(separators)
    primary = re.split(pattern, name, flags=re.IGNORECASE)[0].strip()
    primary = re.sub(r"[_.]+$", "", primary).strip()
    return primary.title()

def is_safe_consolidation(proposed, current):
    if not proposed or not current: return False
    p = re.sub(r'\W+', '', proposed).lower()
    c = re.sub(r'\W+', '', current).lower()
    return p in c

def diagnose():
    if not ROOT.exists():
        print(f"Directory {ROOT} not found!")
        return
        
    for file in os.listdir(ROOT):
        if not file.lower().endswith('.mp3'): continue
        
        file_path = ROOT / file
        audio = EasyID3(file_path)
        tag_artist = audio.get('artist', [None])[0]
        proposed = clean_artist_name(tag_artist)
        
        print(f"--- File: {file} ---")
        print(f"  Tag Artist      : {tag_artist}")
        print(f"  Proposed Artist : '{proposed}'")
        print(f"  Current Folder  : '{ROOT.name}'")
        
        # Simulated fast path check
        fast_match = (proposed == ROOT.name)
        print(f"  Fast Path hit?  : {fast_match}")
        
        safe = is_safe_consolidation(proposed, ROOT.name)
        print(f"  Is Safe Move?   : {safe}")
        
        # Simulate target
        target = Path(r"T:\Music\Sorted\Hindi") / proposed
        print(f"  Target Dir      : {target}")
        print(f"  src == dst?     : {file_path == (target / file)}")
        print("-" * 40)
        break # Just check the first file

if __name__ == "__main__":
    diagnose()
