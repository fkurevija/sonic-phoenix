import os
from pathlib import Path

# The exact chronological sequence of script evolution to organize the timeline.
# Tuples of (original_name, new_prefix, phase, description)
SEQUENCE = [
    ("extract_metadata.py", "01A_", "Phase 1: Discovery", "The initial attempt to extract ID3 tags. Failed due to junk metadata (e.g., 'SongsLover.pk', '01-track'). Led to the decision to use acoustic fingerprinting."),
    ("shazam_identify.py", "01B_", "Phase 1: Discovery", "First experimental use of shazamio to acoustically fingerprint track signatures. Proved highly effective."),
    ("shazam_by_hash.py", "01C_", "Phase 1: Discovery", "Scaling Shazam to avoid redundant API network calls by caching local SHA-256 binary file hashes."),
    ("shazam_all_files.py", "01D_", "Phase 1: Discovery", "The full 20-way concurrent Shazam pipeline that ran against 5,032 local files to build the ground truth."),
    ("test_matching.py", "01E_", "Phase 1: Discovery", "Diagnostics to test fuzzy string matching on Shazam artist payloads."),
    
    ("catalog_music.py", "02A_", "Phase 2: Consolidation", "Built the core metadata JSON backbone separating 'English' and 'Hindi' using NLP (langdetect) classification."),
    ("analyze_catalog.py", "02B_", "Phase 2: Consolidation", "Quick analytic script to parse the JSON and spot misaligned tracks before movement."),
    ("organize_files.py", "02C_", "Phase 2: Consolidation", "The early prototype for physically moving files into /Sorted/Lang/Artist directories."),
    ("organize_music.py", "02D_", "Phase 2: Consolidation", "The finalized script for initial hierarchical language/artist directory structure."),

    ("consolidate_by_artist.py", "03A_", "Phase 3: Hierarchical Audit", "Strict deduplication script merging feature-artists into primary-artist folders (e.g., 'Akon feat Eminem' -> 'Akon')."),
    ("master_audit_sort.py", "03B_", "Phase 3: Hierarchical Audit", "Broad pass scanner looking for empty folders or orphaned site-branded mp3s."),
    ("high_confidence_resort.py", "03C_", "Phase 3: Hierarchical Audit", "Re-evaluating low-confidence tracks against the established JSON catalog."),
    ("titanium_resort.py", "03D_", "Phase 3: Hierarchical Audit", "The ultimate structural enforcement script to force absolute compliance with the /Sorted/Language/Artist structure."),
    ("scan_remnants.py", "03E_", "Phase 3: Hierarchical Audit", "Sweeping the working directory for un-processed leftovers."),
    ("reorganize_binary.py", "03F_", "Phase 3: Hierarchical Audit", "Resolving binary byte-level hash mismatches."),
    ("diagnose_shankar.py", "03G_", "Phase 3: Hierarchical Audit", "Targeted debugging script to address specific edge cases in Bollywood feature credits."),
    
    ("enrich_library.py", "04A_", "Phase 4: Enrichment", "Initial conceptual script for fetching lyrics and high-res art over APIs."),
    ("enrich_library_v2.py", "04B_", "Phase 4: Enrichment", "Intermediate iteration adding API error handling."),
    ("polish_library.py", "04C_", "Phase 4: Enrichment", "Refining the enrichment bounds and standardizing artwork dimension minimums."),
    ("fetch_lyrics.py", "04D_", "Phase 4: Enrichment", "Standalone lyrics API wrapper."),
    ("art_decorator.py", "04E_", "Phase 4: Enrichment", "Standalone module handling Mutagen ID3 manipulation and image embedding."),
    ("deep_art_sync.py", "04F_", "Phase 4: Enrichment", "Targeted forced-sync to grab 1000x1000px artwork covering API failures."),
    ("polish_and_enrich.py", "04G_", "Phase 4: Enrichment", "The master enrichment script integrating lyrics, art, and metadata."),
    ("polish_and_enrich_v5.py", "04H_", "Phase 4: Enrichment", "Version 5 addressing Mutagen saving bugs and ID3 version mismatch crashes."),
    ("polish_and_enrich_v6.py", "04I_", "Phase 4: Enrichment", "The absolute final enrichment state with bulletproof error handling."),

    ("repair_json.py", "05A_", "Phase 5: Cleaning", "Script to fix trailing commas and corruptions in the 2MB data stores."),
    ("sanitize_results_json.py", "05B_", "Phase 5: Cleaning", "Stripping out junk metadata tags before final migration."),
    ("confidence_auditor.py", "05C_", "Phase 5: Cleaning", "Reviewing algorithm confidence intervals for the NLP detector."),
    ("force_delete_residue.py", "05D_", "Phase 5: Cleaning", "Hard-purging Site-Branded MP3s (e.g. 'downloaded_from.com')."),
    ("final_cleanup.py", "05E_", "Phase 5: Cleaning", "First pass directory vacuum."),
    ("final_scrub.py", "05F_", "Phase 5: Cleaning", "Removing dead empty folders."),
    ("final_migration.py", "05G_", "Phase 5: Cleaning", "Migrating all validated content to the permanent archive."),
    ("final_vacuum.py", "05H_", "Phase 5: Cleaning", "The definitive end-to-end directory sweep."),
    ("finalize_catalog.py", "05I_", "Phase 5: Cleaning", "Locking the JSON stores to a read-only final state."),
    
    ("yt_music_setup.py", "06A_", "Phase 6: Web APIs", "Early attempt to map the library to YouTube Music instead of Spotify."),
    ("spotify_setup.py", "06B_", "Phase 6: Web APIs", "Setting up Spotipy OAuth, local server routing, and scoping (`user-top-read`, `playlist-modify-private`)."),
    ("spotify_backup.py", "06C_", "Phase 6: Web APIs", "Utility to snapshot and backup existing Spotify playlists prior to sync mutations."),
    ("spotify_sync_engine.py", "06D_", "Phase 6: Web APIs", "Initial sync engine design targeting standard playlists."),
    ("spotify_discovery_sync.py", "06E_", "Phase 6: Web APIs", "The crown jewel: Reads Spotify history, intersects 5,000 local files vs listen habits, utilizes Search API to bypass Top-Tracks 403 blocks, and auto-generates genre 'Essentials' playlists.")
]

Sonic Phoenix_DIR = Path(r"t:\Music\sonic-phoenix")

def run_organizer():
    print("--- Starting Directory Curation ---")
    
    for filename, prefix, phase, desc in SEQUENCE:
        file_path = Sonic Phoenix_DIR / filename
        if not file_path.exists():
            print(f"[SKIP] The file {filename} was not found (maybe already renamed?).")
            continue
            
        new_name = f"{prefix}{filename}"
        new_path = Sonic Phoenix_DIR / new_name
        
        # Read the file to prepend the header
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        if "GEKRO BLOG ARCHIVE HEADER" not in content:
            header = f'''"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : {phase}
Script Name : {filename}
Status      : {'FINAL / CROWN JEWEL' if '06E' in prefix or '03D' in prefix or '04I' in prefix else 'HISTORICAL EVOLUTION'}
Description : {desc}

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""\n\n'''
            content = header + content
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
        
        # Rename the file
        os.rename(file_path, new_path)
        print(f"[OK] Documented and Renamed: {filename} -> {new_name}")
        
    print("\n--- Sequence Organization Complete ---")

if __name__ == "__main__":
    run_organizer()
