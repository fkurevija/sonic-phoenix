"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 6: Web APIs
Script Name : yt_music_setup.py
Status      : HISTORICAL EVOLUTION
Description : Early attempt to map the library to YouTube Music instead of Spotify.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 6: YouTube Music Synchronization (Internal Phase 15.1)
# Purpose: Initialize ytmusicapi and complete Browser authentication.

import os
import json
from pathlib import Path
from ytmusicapi import YTMusic
import ytmusicapi

# Configuration
MUSIC_ROOT = Path(r"t:\Music")
DATA_DIR = MUSIC_ROOT / ".data"
AUTH_FILE = DATA_DIR / "browser.json"

def setup_youtube_music_auth():
    """
    Sets up YouTube Music authentication using the Browser Header method.
    As of November 2024, OAuth requires a Google Cloud project, making the 
    Browser method significantly easier for personal scripts.
    """
    print("--- Phase 15.1: YouTube Music Authentication Setup ---")
    
    # Ensure data directory exists
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    if AUTH_FILE.exists():
        print(f"Auth file already exists at: {AUTH_FILE}")
        print("Testing authentication...")
        try:
            ytmusic = YTMusic(str(AUTH_FILE))
            # Test a simple call to verify authentication
            playlists = ytmusic.get_library_playlists()
            print(f"Authentication Successful! Found {len(playlists)} playlists in your library.")
            return
        except Exception as e:
            print(f"Authentication failed: {e}")
            print("To re-authenticate, please delete browser.json and run this script again.")
            return

    print("No existing Auth tokens found. Starting Browser setup...")
    print("\nFollow these EXACT instructions to get your browser headers:")
    print("1. Open Chrome/Edge or Firefox.")
    print("2. Go to https://music.youtube.com and log in.")
    print("3. Press F12 or Ctrl+Shift+I to open Developer Tools, and navigate to the 'Network' tab.")
    print("4. In the 'Filter' or 'Search' box for Network, type '/browse'.")
    print("5. Interact with the website (e.g., click 'Library' at the top) until a request appears in the list.")
    print("6. Right-click the request.")
    print("   - On Chrome/Edge: Select 'Copy' -> 'Copy as fetch' (or 'Copy as cURL').")
    print("   - On Firefox: Select 'Copy' -> 'Copy Request Headers'.")
    print("7. You will paste this below.")
    print("\nIMPORTANT: It might be a large block of text. Just paste everything here and press ENTER twice.")
    
    # Multi-line input collection
    print("PASTE HEADERS NOW (press Enter twice when done):")
    lines = []
    while True:
        line = input()
        if not line.strip() and lines:  # Break on empty line if we already have content
            break
        lines.append(line)
        
    raw_headers = "\n".join(lines)
    
    try:
        # Pass the raw copied fetch/curl to ytmusicapi to parse
        ytmusicapi.setup(filepath=str(AUTH_FILE), headers_raw=raw_headers)
        print(f"\nSuccessfully generated credentials and saved to: {AUTH_FILE}")
        print("You can now run the YT sync scripts!")
        
        # Test it immediately
        ytmusic = YTMusic(str(AUTH_FILE))
        playlists = ytmusic.get_library_playlists()
        print(f"Verification Successful! Found {len(playlists)} playlists.")
    except Exception as e:
        print(f"\nError during setup: {e}")
        print("Make sure you copied the correct request from the Network tab.")

if __name__ == "__main__":
    setup_youtube_music_auth()
