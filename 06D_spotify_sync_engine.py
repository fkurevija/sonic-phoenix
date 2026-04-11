"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 6: Web APIs
Script Name : spotify_sync_engine.py
Status      : HISTORICAL EVOLUTION
Description : Initial sync engine design targeting standard playlists.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 6: Spotify Library Sync Engine (Internal Phase 15.2.2)
# Purpose: Resumable sync from local Sorted/ folders to Spotify playlists.

import os
import json
import time
import logging
from pathlib import Path
from spotify_setup import get_spotify_client

# Try to import mutagen for metadata, fallback to filename parsing
try:
    from mutagen.easyid3 import EasyID3
    from mutagen.flac import FLAC
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
SORTED_ROOT = MUSIC_ROOT / "Sorted"
DATA_DIR = MUSIC_ROOT / ".data"
STATE_FILE = DATA_DIR / "spotify_sync_state.json"
LOG_FILE = DATA_DIR / "spotify_sync.log"

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler()
    ]
)

def get_track_metadata(file_path: Path):
    """Fallback-ready metadata extraction."""
    meta = {"title": file_path.stem, "artist": "Unknown"}
    
    if HAS_MUTAGEN:
        try:
            if file_path.suffix.lower() == ".mp3":
                audio = EasyID3(file_path)
                meta["title"] = audio.get("title", [file_path.stem])[0]
                meta["artist"] = audio.get("artist", ["Unknown"])[0]
            elif file_path.suffix.lower() == ".flac":
                audio = FLAC(file_path)
                meta["title"] = audio.get("title", [file_path.stem])[0]
                meta["artist"] = audio.get("artist", ["Unknown"])[0]
        except:
            pass
            
    # If artist is still unknown, try to guess from parent folder (Artist name)
    if meta["artist"] == "Unknown":
        parts = file_path.relative_to(SORTED_ROOT).parts
        if len(parts) >= 2:
            # Sorted/English/ArtistName/File.mp3
            meta["artist"] = parts[1]
            
    return meta

class SyncEngine:
    def __init__(self):
        self.sp = get_spotify_client()
        self.state = self.load_state()
        self.playlist_cache = {}

    def load_state(self):
        if STATE_FILE.exists():
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"processed_files": {}, "playlists": {}}

    def save_state(self):
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, indent=4)

    def get_or_create_playlist(self, name):
        if name in self.playlist_cache:
            return self.playlist_cache[name]
            
        logging.info(f"Looking for playlist: {name}")
        
        # Check current user playlists
        try:
            results = self.sp.current_user_playlists()
            while results:
                for item in results['items']:
                    if item['name'].strip().lower() == name.strip().lower():
                        logging.info(f"  [FOUND] Existing playlist: {name} ({item['id']})")
                        self.playlist_cache[name] = item['id']
                        return item['id']
                if results['next']:
                    results = self.sp.next(results)
                else:
                    break
        except Exception as e:
            logging.error(f"  [ERROR] Could not list playlists: {e}")
                
        # If we reach here, we didn't find it. Try to create it.
        try:
            logging.info(f"  [CREATE] Attempting to create new playlist: {name}")
            user_id = self.sp.current_user()['id']
            pl = self.sp.user_playlist_create(user_id, name, public=False, description="Consolidated Local Library Sync")
            self.playlist_cache[name] = pl['id']
            return pl['id']
        except Exception as e:
            logging.error(f"  [CRITICAL] Spotify blocked playlist creation: {e}")
            logging.error("  [ACTION REQUIRED] Please manually create a playlist named exactly:")
            logging.error(f"      '{name}'")
            logging.error("  Then run this script again. It will find the manually created one.")
            raise SystemExit("Sync halted due to playlist creation error.")

    def search_spotify(self, title, artist):
        query = f"track:{title} artist:{artist}"
        results = self.sp.search(q=query, type='track', limit=1)
        if results['tracks']['items']:
            return results['tracks']['items'][0]
            
        # Try broader search if specific fails
        query_broad = f"{artist} {title}"
        results = self.sp.search(q=query_broad, type='track', limit=1)
        if results['tracks']['items']:
            return results['tracks']['items'][0]
            
        return None

    def run_sync(self):
        logging.info("--- Starting Spotify Sync Resilience Engine ---")
        
        # 1. Collect all local files
        local_files = []
        for root, dirs, files in os.walk(SORTED_ROOT):
            for file in files:
                if file.lower().endswith(('.mp3', '.flac', '.m4a')):
                    local_files.append(Path(root) / file)
        
        logging.info(f"Found {len(local_files)} local files to evaluate.")
        
        pending_by_playlist = {} # {playlist_id: [uris]}
        
        count = 0
        for file_path in local_files:
            rel_path = str(file_path.relative_to(SORTED_ROOT))
            
            # Skip if already matched
            if rel_path in self.state['processed_files'] and self.state['processed_files'][rel_path]['status'] == 'synced':
                continue

            # Determine Target Playlist (English or Hindi)
            lang = file_path.relative_to(SORTED_ROOT).parts[0] # English or Hindi
            playlist_name = f"Local Library - {lang}"
            playlist_id = self.get_or_create_playlist(playlist_name)
            
            meta = get_track_metadata(file_path)
            logging.info(f"Processing: {meta['artist']} - {meta['title']}")
            
            track_data = self.search_spotify(meta['title'], meta['artist'])
            
            if track_data:
                uri = track_data['uri']
                logging.info(f"  [MATCH] Found: {track_data['name']} by {track_data['artists'][0]['name']}")
                
                if playlist_id not in pending_by_playlist: pending_by_playlist[playlist_id] = []
                pending_by_playlist[playlist_id].append(uri)
                
                self.state['processed_files'][rel_path] = {
                    "status": "matched",
                    "uri": uri,
                    "matched_as": f"{track_data['name']} / {track_data['artists'][0]['name']}"
                }
            else:
                logging.warning(f"  [MISS] No Spotify match for: {meta['artist']} - {meta['title']}")
                self.state['processed_files'][rel_path] = {"status": "failed", "reason": "No search results"}

            count += 1
            if count % 10 == 0:
                self.save_state()
                self.execute_pending(pending_by_playlist)
                pending_by_playlist = {}
                time.sleep(0.5) # Prevent rate limiting

        # Final batch
        self.execute_pending(pending_by_playlist)
        self.save_state()
        logging.info("--- Sync Cycle Complete ---")

    def execute_pending(self, pending):
        for pl_id, uris in pending.items():
            if not uris: continue
            try:
                # Spotify limit is 100 per call
                for i in range(0, len(uris), 100):
                    batch = uris[i:i+100]
                    self.sp.playlist_add_items(pl_id, batch)
                
                # Mark as synced in state
                for uri in uris:
                    for rel_path, info in self.state['processed_files'].items():
                        if info.get('uri') == uri:
                            info['status'] = 'synced'
                
                logging.info(f"  [SYNC] Added {len(uris)} tracks to playlist {pl_id}")
            except Exception as e:
                logging.error(f"  [SYNC FAILED] {e}")

if __name__ == "__main__":
    if not HAS_MUTAGEN:
        print("\n[WARNING] Mutagen library not found. Falling back to filename/folder metadata.")
        print("Run 'pip install mutagen' for better accuracy.\n")
    
    engine = SyncEngine()
    engine.run_sync()
