#!/usr/bin/env python3
"""Add studio album matches to Lidarr from MusicBrainz lookup results."""
import json
import time
import urllib.request
import urllib.parse
import ssl
from urllib.error import HTTPError

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

KEY = "62db651bc4b141e5ab3cd1440920c98f"
LID = "http://localhost:8686/api/v1"

QUALITY_PROFILE_ID = 1   # Any
METADATA_PROFILE_ID = 1  # Standard
ROOT_FOLDER_PATH = "/media/Music"

def lid_get(path):
    req = urllib.request.Request(f"{LID}{path}?apikey={KEY}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def lid_post(path, data):
    req = urllib.request.Request(
        f"{LID}{path}?apikey={KEY}",
        data=json.dumps(data).encode(),
        headers={'Content-Type': 'application/json'}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode()
            return json.loads(body) if body else None, r.status
    except HTTPError as e:
        body = e.read().decode()
        try:
            return json.loads(body) if body else None, e.code
        except json.JSONDecodeError:
            return body, e.code

def main():
    studio = json.load(open('/tmp/studio_matches_to_add.json'))
    artist_mbids = json.load(open('/tmp/artist_mbids.json'))

    # Get existing Lidarr artists
    artists = lid_get("/artist")
    artists = artists.get('records', artists) if isinstance(artists, dict) else artists
    by_foreign = {a.get('foreignArtistId'): a for a in artists if a.get('foreignArtistId')}
    print(f"Existing Lidarr artists: {len(artists)}")

    added = []
    skipped = []
    errors = []

    for s in studio:
        mbid = s['mbid']
        artist_name = s['artist']
        album_title = s['album']
        artist_mbid = artist_mbids.get(artist_name)

        print(f"\nProcessing: {artist_name} - {album_title}")

        # Resolve artist in Lidarr
        if artist_mbid and artist_mbid in by_foreign:
            artist = by_foreign[artist_mbid]
            print(f"  Artist exists (id={artist['id']})")
        else:
            # Create artist
            print(f"  Creating artist: {artist_name} (MBID: {artist_mbid})")
            artist_data = {
                "artistName": artist_name,
                "foreignArtistId": artist_mbid,
                "qualityProfileId": QUALITY_PROFILE_ID,
                "metadataProfileId": METADATA_PROFILE_ID,
                "rootFolderPath": ROOT_FOLDER_PATH,
                "monitored": True,
                "artistType": 1,
            }
            result, status = lid_post("/artist", artist_data)
            if status in (200, 201):
                artist = result
                print(f"  Artist created (id={artist['id']})")
                by_foreign[artist_mbid] = artist
            elif status == 400:
                # Artist may already exist - refetch
                print(f"  Artist may already exist, refetching...")
                artists = lid_get("/artist")
                artists = artists.get('records', artists) if isinstance(artists, dict) else artists
                by_foreign = {a.get('foreignArtistId'): a for a in artists if a.get('foreignArtistId')}
                if artist_mbid in by_foreign:
                    artist = by_foreign[artist_mbid]
                    print(f"  Found existing artist (id={artist['id']})")
                else:
                    errors.append({**s, 'error': f'Artist create failed: {status}'})
                    continue
            else:
                errors.append({**s, 'error': f'Artist create failed: {status}'})
                continue

        # Add album
        artist_resource = by_foreign[artist_mbid]
        album_data = {
            "artist": artist_resource,
            "foreignAlbumId": mbid,
            "title": album_title,
            "monitored": True,
            "qualityProfileId": QUALITY_PROFILE_ID,
            "metadataProfileId": METADATA_PROFILE_ID,
            "rootFolderPath": ROOT_FOLDER_PATH,
            "addOptions": {"searchForAlbum": False}
        }
        result, status = lid_post("/album", album_data)
        if status in (200, 201):
            print(f"  Album added")
            added.append(s)
        elif status == 409:
            print(f"  Already in Lidarr")
            skipped.append(s)
        else:
            print(f"  ERROR: HTTP {status}")
            errors.append({**s, 'error': f'HTTP {status}'})

    json.dump(added, open('/tmp/lidarr_added.json', 'w'), indent=2, ensure_ascii=False)
    json.dump(skipped, open('/tmp/lidarr_skipped.json', 'w'), indent=2, ensure_ascii=False)
    json.dump(errors, open('/tmp/lidarr_errors.json', 'w'), indent=2, ensure_ascii=False)

    print(f"\n=== Results ===")
    print(f"Added: {len(added)}")
    print(f"Skipped (already existed): {len(skipped)}")
    print(f"Errors: {len(errors)}")

if __name__ == '__main__':
    main()