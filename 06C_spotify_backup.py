"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 6: Web APIs
Script Name : spotify_backup.py
Status      : HISTORICAL EVOLUTION
Description : Utility to snapshot and backup existing Spotify playlists prior to sync mutations.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 6: Spotify Data Preservation (Internal Phase 15.2.1)
# Purpose: Snapshot existing Spotify playlists to local JSON for safety.

import json
from pathlib import Path
from spotify_setup import get_spotify_client

MUSIC_ROOT = Path(r"t:\Music")
BACKUP_DIR = MUSIC_ROOT / ".data" / "spotify"

def backup_playlists():
    print("--- Spotify Backup Started ---")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    
    try:
        sp = get_spotify_client()
        user_info = sp.current_user()
        print(f"Backing up playlists for: {user_info['display_name']}\n")
        
        # Get all playlists
        playlists = []
        results = sp.current_user_playlists()
        playlists.extend(results['items'])
        while results['next']:
            results = sp.next(results)
            playlists.extend(results['items'])
            
        manifest = []
        
        for pl in playlists:
            name = pl['name']
            pl_id = pl['id']
            # Sanitize name for filename
            safe_name = "".join([c if c.isalnum() or c in " _-" else "_" for c in name])
            file_path = BACKUP_DIR / f"{safe_name}_{pl_id}.json"
            
            print(f"  [BACKUP] {name}...")
            
            # Get tracks
            tracks = []
            try:
                track_results = sp.playlist_items(pl_id)
                tracks.extend(track_results['items'])
                while track_results['next']:
                    track_results = sp.next(track_results)
                    tracks.extend(track_results['items'])
            except Exception as e:
                if "403" in str(e):
                    print(f"  [SKIP] Access forbidden for {name} (probably not your playlist)")
                    continue
                else:
                    raise e
            
            # Clean track data to only relevant fields
            clean_tracks = []
            for item in tracks:
                track = item.get('track')
                if not track: continue
                clean_tracks.append({
                    "name": track.get('name'),
                    "artist": ", ".join([a['name'] for a in track.get('artists', [])]),
                    "album": track.get('album', {}).get('name'),
                    "uri": track.get('uri'),
                    "id": track.get('id')
                })
            
            pl_data = {
                "id": pl_id,
                "name": name,
                "description": pl.get('description'),
                "owner": pl.get('owner', {}).get('id'),
                "track_count": len(clean_tracks),
                "tracks": clean_tracks
            }
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(pl_data, f, indent=4)
            
            manifest.append({
                "name": name,
                "id": pl_id,
                "file": file_path.name,
                "count": len(clean_tracks)
            })
            
        # Save manifest
        with open(BACKUP_DIR / "manifest.json", 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=4)
            
        print(f"\n--- Backup Complete! ---")
        print(f"Snapshot saved for {len(manifest)} playlists to: {BACKUP_DIR}")
        
    except Exception as e:
        print(f"\n[ERROR] Backup failed: {e}")

if __name__ == "__main__":
    backup_playlists()
