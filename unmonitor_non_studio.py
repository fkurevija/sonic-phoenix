#!/usr/bin/env python3
"""Unmonitor non-studio albums in Lidarr and delete their folders from disk."""
import json
import os
import shutil
import urllib.request
from urllib.error import HTTPError

KEY = "62db651bc4b141e5ab3cd1440920c98f"
LID = "http://localhost:8686/api/v1"
MUSIC_ROOT = "/mnt/Storage/Music"

def lid_get(path):
    req = urllib.request.Request(f"{LID}{path}?apikey={KEY}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def lid_put(path, data):
    req = urllib.request.Request(
        f"{LID}{path}?apikey={KEY}",
        data=json.dumps(data).encode(),
        headers={'Content-Type': 'application/json'},
        method='PUT'
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except HTTPError as e:
        return e.code

def find_album_folder(artist, album):
    """Find the album folder on disk by artist+album name match."""
    for dp, dn, fn in os.walk(MUSIC_ROOT):
        if any(part.startswith('.') for part in dp.split(os.sep)):
            continue
        if artist.lower() in dp.lower() and album.lower() in dp.lower():
            audio_files = [f for f in fn if f.lower().endswith(('.mp3', '.flac', '.m4a', '.ogg'))]
            if audio_files:
                return dp
    return None

def main():
    non_studio = json.load(open('/tmp/non_studio_matches.json'))

    # Get existing Lidarr albums
    albums = lid_get("/album")
    albums = albums.get('records', albums) if isinstance(albums, dict) else albums
    by_fid = {a.get('foreignAlbumId'): a for a in albums if a.get('foreignAlbumId')}

    # Also add Klaus Adamaschek & Shiregreen
    klaus_entries = [
        {'artist': 'Klaus Adamaschek & Shiregreen', 'album': 'The Stories I Could Tell', 'mbid': None}
    ]

    all_entries = non_studio + klaus_entries

    unmonitored = []
    deleted = []
    not_in_lidarr = []
    not_on_disk = []
    errors = []

    for entry in all_entries:
        mbid = entry.get('mbid')
        artist = entry['artist']
        album = entry['album']

        print(f"\nProcessing: {artist} - {album}")

        # 1. Unmonitor in Lidarr if present
        lidarr_album = by_fid.get(mbid) if mbid else None
        if lidarr_album:
            if lidarr_album.get('monitored'):
                lidarr_album['monitored'] = False
                status = lid_put(f"/album/{lidarr_album['id']}", lidarr_album)
                if status in (200, 202):
                    print(f"  Unmonitored in Lidarr (id={lidarr_album['id']})")
                    unmonitored.append(entry)
                else:
                    print(f"  ERROR unmonitoring: HTTP {status}")
                    errors.append({**entry, 'error': f'PUT {status}'})
            else:
                print(f"  Already unmonitored in Lidarr")
                unmonitored.append(entry)
        else:
            print(f"  Not in Lidarr (MBID: {mbid})")
            not_in_lidarr.append(entry)

        # 2. Delete from disk if found
        folder = find_album_folder(artist, album)
        if folder:
            try:
                shutil.rmtree(folder)
                print(f"  Deleted from disk: {folder}")
                deleted.append(entry)
            except Exception as e:
                print(f"  ERROR deleting: {e}")
                errors.append({**entry, 'error': f'delete: {e}'})
        else:
            print(f"  Not found on disk")
            not_on_disk.append(entry)

    json.dump(unmonitored, open('/tmp/unmonitored_non_studio.json', 'w'), indent=2, ensure_ascii=False)
    json.dump(deleted, open('/tmp/deleted_non_studio.json', 'w'), indent=2, ensure_ascii=False)
    json.dump(errors, open('/tmp/unmonitor_errors.json', 'w'), indent=2, ensure_ascii=False)

    print(f"\n=== Results ===")
    print(f"Unmonitored in Lidarr: {len(unmonitored)}")
    print(f"Deleted from disk: {len(deleted)}")
    print(f"Not in Lidarr: {len(not_in_lidarr)}")
    print(f"Not on disk: {len(not_on_disk)}")
    print(f"Errors: {len(errors)}")

if __name__ == '__main__':
    main()