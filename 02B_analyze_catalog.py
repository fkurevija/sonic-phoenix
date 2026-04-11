"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 2: Consolidation
Script Name : analyze_catalog.py
Status      : HISTORICAL EVOLUTION
Description : Quick analytic script to parse the JSON and spot misaligned tracks before movement.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 1: Cataloging & Metadata Extraction
# Purpose: Quick analysis of the catalog to identify unique vs duplicate files.

import json
from pathlib import Path

CATALOG_FILE = Path(r"t:\Music\.data\catalog.json")

def analyze():
    if not CATALOG_FILE.exists():
        print("Catalog not found.")
        return
        
    with open(CATALOG_FILE, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    total_files = len(data.get('files', []))
    hashes = data.get('hashes', {})
    unique_hashes = len(hashes)
    
    print(f"Total files: {total_files}")
    print(f"Unique files (by hash): {unique_hashes}")
    print(f"Duplicate files to skip: {total_files - unique_hashes}")

if __name__ == "__main__":
    analyze()
