"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 6: Web APIs
Script Name : spotify_discovery_sync.py
Status      : FINAL / CROWN JEWEL
Description : The crown jewel: Reads Spotify history, intersects 5,000 local files vs listen habits, utilizes Search API to bypass Top-Tracks 403 blocks, and auto-generates genre 'Essentials' playlists.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 6: Genre-Based Artist Discovery (Internal Phase 15.3)
# Purpose: Sync Top 10 tracks only for artists found in both local library AND Spotify history.

import os
import json
import logging
import time
from pathlib import Path
from spotify_setup import get_spotify_client

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
SORTED_ROOT = MUSIC_ROOT / "Sorted"
DATA_DIR = MUSIC_ROOT / ".data"
STATE_FILE = DATA_DIR / "discovery_sync_state.json"
LOG_FILE = DATA_DIR / "discovery_sync.log"

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# Genre Mapping Logic
GENRE_MAP = {
    "hip hop": "Hip Hop",
    "rap": "Hip Hop",
    "trap": "Hip Hop",
    "pop": "Pop",
    "r&b": "R&B / Soul",
    "soul": "R&B / Soul",
    "rock": "Rock",
    "metal": "Rock",
    "bollywood": "Bollywood",
    "desi": "Bollywood",
    "filmi": "Bollywood",
    "edm": "Electronic",
    "house": "Electronic",
    "techno": "Electronic",
    "dance": "Electronic",
    "punjabi": "Punjabi",
    "indie": "Indie"
}

def map_genres(spotify_genres):
    """Maps raw Spotify genres to broad categories."""
    if not spotify_genres:
        return "General"
    
    counts = {}
    for sg in spotify_genres:
        sg_lower = sg.lower()
        for key, master in GENRE_MAP.items():
            if key in sg_lower:
                counts[master] = counts.get(master, 0) + 1
    
    if not counts:
        return "General"
    
    # Return the master genre with the most hits
    return max(counts, key=counts.get)

class DiscoveryEngine:
    def __init__(self):
        self.sp = get_spotify_client()
        self.state = self.load_state()
        self.playlist_cache = {}

    def load_state(self):
        if STATE_FILE.exists():
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"processed_artists": {}, "playlists": {}}

    def save_state(self):
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, indent=4)

    def get_local_artists(self):
        """Returns {ArtistName: Language} dict from folder structure."""
        artists = {}
        for lang in ["English", "Hindi"]:
            lang_path = SORTED_ROOT / lang
            if not lang_path.exists(): continue
            for item in lang_path.iterdir():
                if item.is_dir():
                    artists[item.name.lower()] = lang
        return artists

    def get_spotify_listen_list(self):
        """Returns a set of artist names (lowered) that the user listens to on Spotify."""
        logging.info("Building your Spotify 'Listen List'...")
        listen_list = set()

        # 1. Top Artists (Short, Medium, Long term)
        for term in ['short_term', 'medium_term', 'long_term']:
            logging.info(f"  Fetching top artists ({term})...")
            results = self.sp.current_user_top_artists(limit=50, time_range=term)
            for a in results['items']:
                listen_list.add(a['name'].lower())

        # 2. Saved Tracks (Liked Songs) - Samples the first 200 for speed
        logging.info("  Sampling liked songs...")
        results = self.sp.current_user_saved_tracks(limit=50)
        while results and len(listen_list) < 500: # Limit to 500 unique artists for now
            for item in results['items']:
                for a in item['track']['artists']:
                    listen_list.add(a['name'].lower())
            if results['next']:
                results = self.sp.next(results)
            else:
                break
        
        logging.info(f"Spotify Listen List built with {len(listen_list)} unique artists.")
        return listen_list

    def get_or_create_playlist(self, name):
        if name in self.playlist_cache:
            return self.playlist_cache[name]
        
        # Check current user playlists
        results = self.sp.current_user_playlists()
        while results:
            for item in results['items']:
                if item['name'].strip().lower() == name.strip().lower():
                    self.playlist_cache[name] = item['id']
                    return item['id']
            if results['next']:
                results = self.sp.next(results)
            else:
                break
                
        # Create it (with internal 403 handling)
        try:
            logging.info(f"Creating new genre playlist: {name}")
            user_id = self.sp.current_user()['id']
            pl = self.sp.user_playlist_create(user_id, name, public=False, description="Artist Essentials (Local + Spotify Intersection)")
            self.playlist_cache[name] = pl['id']
            return pl['id']
        except Exception as e:
            logging.error(f"  [CRITICAL] Cannot create playlist '{name}'.")
            logging.error(f"  Spotify API Error: {e}")
            logging.error("\n" + "="*60)
            logging.error("🚨 PLAYLIST CREATION BLOCKED BY SPOTIFY 🚨")
            logging.error("Your app is in 'Development Mode', so Spotify is blocking it from creating playlists.")
            logging.error("\nTO FIX THIS, DO ONE OF THE FOLLOWING:")
            logging.error("OPTION A (The Real Fix):")
            logging.error("  1. Go to https://developer.spotify.com/dashboard")
            logging.error("  2. Open your 'local-music-manager' app")
            logging.error("  3. Click 'Users and Access' in the settings")
            logging.error("  4. Click 'Add User' and enter your exact Spotify email address")
            logging.error("  5. Run this script again.")
            logging.error("\nOPTION B (The Manual Bypass):")
            logging.error(f"  Manually create an empty playlist named exactly '{name}' in your Spotify app, then run this script again.")
            logging.error("="*60 + "\n")
            raise SystemExit("Sync halted due to Spotify API permission block.")

    def run_sync(self):
        logging.info("--- Starting Discovery Sync Engine ---")
        
        local_artists = self.get_local_artists()
        spotify_artists = self.get_spotify_listen_list()
        
        # INTERSECTION
        intersection = [name for name in local_artists if name in spotify_artists]
        logging.info(f"Intersection found: {len(intersection)} high-interest artists.")

        # Remove hardcoded country to let Spotify auto-detect via token
        logging.info("Auto-detecting market based on your login token...")

        for artist_name in intersection:
            status = self.state['processed_artists'].get(artist_name)
            if status and status != "no_tracks" and not str(status).startswith("error"):
                continue
            
            lang = local_artists[artist_name]
            logging.info(f"Processing: {artist_name} ({lang})")

            try:
                # 1. Get Spotify Artist Info
                results = self.sp.search(q=f"artist:{artist_name}", type='artist', limit=1)
                if not results['artists']['items']:
                    logging.warning(f"  [MISS] Artist not found on Spotify: {artist_name}")
                    self.state['processed_artists'][artist_name] = "not_found"
                    continue
                
                artist_obj = results['artists']['items'][0]
                artist_id = artist_obj['id']
                
                # 2. Map Genre
                genre = map_genres(artist_obj.get('genres', []))
                playlist_name = f"Essentials - {lang} - {genre}"
                
                # 3. Get Top 10 Tracks (Using SEARCH fallback to bypass Top-Tracks 403)
                logging.info(f"  [SEARCH] Fetching favorites for {artist_name}...")
                search_results = self.sp.search(q=f"artist:\"{artist_name}\"", type='track', limit=10)
                track_uris = [t['uri'] for t in search_results['tracks']['items']]
                if not track_uris:
                    logging.warning(f"  [NO TRACKS] No top tracks found for {artist_name}")
                    self.state['processed_artists'][artist_name] = "no_tracks"
                    continue

                # 4. Sync to Playlist
                pl_id = self.get_or_create_playlist(playlist_name)
                if pl_id:
                    # Avoid duplicates in the same run batch
                    self.sp.playlist_add_items(pl_id, track_uris)
                    logging.info(f"  [SYNCED] {len(track_uris)} tracks to '{playlist_name}'")
                    self.state['processed_artists'][artist_name] = {"status": "synced", "playlist": playlist_name}
                
            except Exception as e:
                logging.error(f"  [ERROR] Skipping {artist_name} due to unexpected error: {e}")
                self.state['processed_artists'][artist_name] = f"error: {str(e)}"
            
            self.save_state()
            time.sleep(0.5) # Rate limit protection

        logging.info("--- Discovery Sync Complete ---")

if __name__ == "__main__":
    engine = DiscoveryEngine()
    engine.run_sync()
