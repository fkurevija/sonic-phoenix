"""Enrich an existing music library in place, using Lidarr as metadata authority.

No Sorted tree, no copies, no moves, no publish-back. Files are retagged and
embedded artwork is written directly at their existing paths. Lyrics are
written as sidecar .txt files next to the audio when enabled.

By default this is a dry run. Pass --apply to write changes.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mutagen import File as MutagenFile
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp4 import MP4, MP4Cover

import config
import pipeline_utils

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"
USER_AGENT = "sonic-phoenix/in-place (https://github.com/fkurevija/sonic-phoenix)"
CONTAINER_PREFIX = "/media/Music/"


def _latin(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def close_enough(a: str, b: str, threshold: float = 0.78) -> bool:
    na, nb = _latin(a), _latin(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= threshold


def get_api_key() -> str:
    env_key = os.environ.get("LIDARR_API_KEY", "").strip()
    if env_key:
        return env_key
    cfg = Path(config.LIDARR_CONFIG_PATH)
    if not cfg.exists():
        raise SystemExit(
            f"[error] Lidarr API key not found. Set LIDARR_API_KEY or ensure {cfg} exists."
        )
    text = cfg.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"<ApiKey>(.*?)</ApiKey>", text)
    if not match:
        raise SystemExit(f"[error] No <ApiKey> in {cfg}")
    return match.group(1).strip()


def api_get(path: str, api_key: str) -> object:
    url = f"{config.LIDARR_API_URL.rstrip('/')}{path}"
    req = urllib.request.Request(url, headers={"X-Api-Key": api_key, "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
        return json.load(resp)


def host_path(lidarr_path: str) -> Path | None:
    p = str(lidarr_path or "")
    if p.startswith(CONTAINER_PREFIX):
        return config.MUSIC_ROOT / p[len(CONTAINER_PREFIX):]
    if p.startswith(str(config.MUSIC_ROOT)):
        return Path(p)
    return None


def build_lidarr_map(api_key: str, artist_id: int | None, album_id: int | None) -> dict[str, dict]:
    albums = api_get("/album", api_key)
    if not isinstance(albums, list):
        raise SystemExit("[error] unexpected /album response")
    if artist_id:
        albums = [a for a in albums if a.get("artistId") == artist_id]
    if album_id:
        albums = [a for a in albums if a.get("id") == album_id]
    albums = [a for a in albums if (a.get("statistics") or {}).get("trackFileCount", 0) > 0]
    album_by_id = {a["id"]: a for a in albums}
    if not albums:
        return {}

    path_map: dict[str, dict] = {}

    def work(album: dict) -> None:
        aid = album["id"]
        try:
            trackfiles = api_get(f"/trackfile?albumId={aid}", api_key)
            tracks = api_get(f"/track?albumId={aid}", api_key)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] album {aid} metadata fetch failed: {exc}")
            return
        track_by_file = {t.get("trackFileId"): t for t in tracks if t.get("trackFileId")}
        artist = (album.get("artist") or {}).get("artistName") or "Unknown Artist"
        release = album.get("releaseDate") or ""
        year = release[:4] if release else ""
        images = album.get("images") or []
        cover = next((i.get("remoteUrl") or i.get("url") for i in images if i.get("coverType") == "cover"), None)
        for tf in trackfiles:
            hp = host_path(tf.get("path", ""))
            if hp is None:
                continue
            track = track_by_file.get(tf.get("id"), {})
            path_map[str(hp)] = {
                "artist": artist,
                "album": album.get("title") or "Unknown Album",
                "title": track.get("title") or Path(tf.get("path", "")).stem,
                "track_number": str(track.get("trackNumber") or ""),
                "year": year,
                "cover_url": cover,
                "source": "Lidarr",
                "album_id": aid,
            }

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(work, albums))
    return path_map


def acoustid_lookup(path: Path) -> dict | None:
    if not config.ACOUSTID_API_KEY:
        return None
    try:
        import acoustid
    except ImportError:
        return None
    try:
        duration, fingerprint = acoustid.fingerprint_file(str(path))
        response = acoustid.lookup(
            config.ACOUSTID_API_KEY, fingerprint, duration,
            meta=["recordings", "releases", "artists"],
        )
        results = response.get("results") or []
        if not results:
            return None
        best = max(results, key=lambda r: r.get("score", 0) or 0)
        rec = (best.get("recordings") or [None])[0]
        if not rec:
            return None
        artists = rec.get("artists") or []
        artist = artists[0].get("name") if artists else None
        title = rec.get("title")
        if not artist or not title:
            return None
        releases = rec.get("releases") or []
        return {
            "artist": artist,
            "title": title,
            "album": (releases[0].get("title") if releases else None) or "Unknown Album",
            "track_number": "",
            "year": "",
            "cover_url": None,
            "source": "AcoustID",
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] AcoustID failed for {path.name}: {exc}")
        return None


def read_tags(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        audio = MutagenFile(str(path), easy=True)
        raw = audio.tags if audio is not None else None
        for key in ("artist", "title", "album", "date", "tracknumber"):
            value = raw.get(key) if raw else None
            if isinstance(value, list):
                value = value[0] if value else None
            if value:
                out[key] = str(value)
    except Exception:  # noqa: BLE001
        pass
    return out


def write_text_tags(path: Path, meta: dict) -> None:
    suffix = path.suffix.lower()
    artist = meta.get("artist") or "Unknown Artist"
    title = meta.get("title") or path.stem
    album = meta.get("album") or "Unknown Album"
    year = str(meta.get("year") or "")
    track = str(meta.get("track_number") or "")
    if suffix == ".mp3":
        audio = EasyID3(str(path))
        audio["artist"] = artist
        audio["title"] = title
        audio["album"] = album
        if year:
            audio["date"] = year
        if track:
            audio["tracknumber"] = track
        audio.save()
    elif suffix == ".flac":
        audio = FLAC(str(path))
        audio["artist"] = [artist]
        audio["title"] = [title]
        audio["album"] = [album]
        if year:
            audio["date"] = [year]
        if track:
            audio["tracknumber"] = [track]
        audio.save()
    elif suffix in (".m4a", ".mp4"):
        audio = MP4(str(path))
        audio["\xa9ART"] = [artist]
        audio["\xa9nam"] = [title]
        audio["\xa9alb"] = [album]
        if year:
            audio["\xa9day"] = [year]
        if track:
            audio["trkn"] = [(int(track), 0)]
        audio.save()


def embed_art(path: Path, data: bytes) -> None:
    suffix = path.suffix.lower()
    if suffix == ".mp3":
        tags = ID3(str(path))
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=data))
        tags.save()
    elif suffix == ".flac":
        pic = Picture()
        pic.mime = "image/jpeg"
        pic.type = 3
        pic.desc = "cover"
        pic.data = data
        audio = FLAC(str(path))
        audio.pictures = [pic]
        audio.save()
    elif suffix in (".m4a", ".mp4"):
        audio = MP4(str(path))
        audio["covr"] = [MP4Cover(data, imageformat=MP4Cover.FORMAT_JPEG)]
        audio.save()


def fetch_cover(meta: dict) -> bytes | None:
    url = meta.get("cover_url")
    if not url:
        return None
    if url.startswith("/") and config.LIDARR_API_URL:
        url = f"{config.LIDARR_API_URL.rstrip('/')}{url}"
    cache = config.DATA_DIR / "covers" / f"{meta.get('album_id', 'unknown')}.jpg"
    if cache.exists():
        return cache.read_bytes()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
            data = resp.read()
        if len(data) < 1024:
            return None
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
        return data
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] cover fetch failed: {exc}")
        return None


def fetch_lyrics(artist: str, title: str) -> str | None:
    params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
    req = urllib.request.Request(
        f"{LRCLIB_SEARCH_URL}?{params}", headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(req, timeout=config.NETWORK_TIMEOUT_SECONDS) as resp:
            results = json.load(resp)
        for item in results if isinstance(results, list) else []:
            if close_enough(item.get("artistName", ""), artist) and close_enough(item.get("trackName", ""), title):
                return item.get("syncedLyrics") or item.get("plainLyrics")
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] lyrics fetch failed: {exc}")
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write changes (default: dry run)")
    parser.add_argument("--dry", action="store_true", help="Explicit dry run")
    parser.add_argument("--album-id", type=int, action="append", default=[])
    parser.add_argument("--artist-id", type=int, action="append", default=[])
    parser.add_argument("--limit", type=int, default=0, help="Process at most N files")
    parser.add_argument("--skip-lyrics", action="store_true")
    parser.add_argument("--skip-art", action="store_true")
    parser.add_argument("--fixture", help="JSON fixture for offline testing")
    args = parser.parse_args()
    apply = args.apply and not args.dry

    config.require_music_root()
    config.ensure_dirs()

    if args.fixture:
        fixture = json.loads(Path(args.fixture).read_text())
        path_map = {
            str(host_path(item["path"]) or Path(item["path"])): item for item in fixture
        }
        print(f"Loaded {len(path_map)} fixture entries")
    else:
        api_key = get_api_key()
        print("Fetching Lidarr album index...")
        all_albums = api_get("/album", api_key)
        albums = [a for a in all_albums if a.get("id") in args.album_id] if args.album_id else all_albums
        if args.artist_id:
            albums = [a for a in albums if a.get("artistId") in args.artist_id]
        print(f"Scope: {len(albums)} album(s)")
        path_map = {}
        for album in albums:
            if (album.get("statistics") or {}).get("trackFileCount", 0) <= 0:
                continue
            aid = album["id"]
            trackfiles = api_get(f"/trackfile?albumId={aid}", api_key)
            tracks = api_get(f"/track?albumId={aid}", api_key)
            track_by_file = {t.get("trackFileId"): t for t in tracks if t.get("trackFileId")}
            artist = (album.get("artist") or {}).get("artistName") or "Unknown Artist"
            release = album.get("releaseDate") or ""
            cover = next(
                (i.get("remoteUrl") or i.get("url") for i in (album.get("images") or [])
                 if i.get("coverType") == "cover"),
                None,
            )
            for tf in trackfiles:
                hp = host_path(tf.get("path", ""))
                if hp is None:
                    continue
                track = track_by_file.get(tf.get("id"), {})
                path_map[str(hp)] = {
                    "artist": artist,
                    "album": album.get("title") or "Unknown Album",
                    "title": track.get("title") or Path(tf.get("path", "")).stem,
                    "track_number": str(track.get("trackNumber") or ""),
                    "year": release[:4] if release else "",
                    "cover_url": cover,
                    "source": "Lidarr",
                    "album_id": aid,
                }
        print(f"Lidarr track map: {len(path_map)} file(s)")

    audio_files: list[Path] = []
    for root, dirs, files in os.walk(config.MUSIC_ROOT):
        dirs[:] = [d for d in dirs if d not in config.SKIP_DIRNAMES]
        for name in files:
            path = Path(root) / name
            if path.suffix.lower() in config.AUDIO_EXTENSIONS:
                audio_files.append(path)
    audio_files.sort()
    if args.limit:
        audio_files = audio_files[: args.limit]

    report = {
        "timestamp": time.time(),
        "apply": apply,
        "scanned": len(audio_files),
        "tagged": 0,
        "art_embedded": 0,
        "lyrics_written": 0,
        "acoustid_recovered": 0,
        "skipped": 0,
        "failed": [],
        "changes": [],
    }

    for idx, path in enumerate(audio_files, 1):
        meta = path_map.get(str(path))
        if not meta:
            meta = acoustid_lookup(path)
            if meta:
                report["acoustid_recovered"] += 1
        if not meta:
            report["skipped"] += 1
            continue

        current = read_tags(path)
        desired = {
            "artist": meta.get("artist") or "Unknown Artist",
            "title": meta.get("title") or path.stem,
            "album": meta.get("album") or "Unknown Album",
            "date": str(meta.get("year") or ""),
            "tracknumber": str(meta.get("track_number") or ""),
        }
        tag_diff = {k: v for k, v in desired.items() if v and current.get(k) != v}
        entry = {"path": str(path), "source": meta.get("source"), "tag_changes": tag_diff}

        if apply:
            try:
                if tag_diff:
                    write_text_tags(path, meta)
                    report["tagged"] += 1
                if not args.skip_art:
                    cover = fetch_cover(meta)
                    if cover:
                        embed_art(path, cover)
                        report["art_embedded"] += 1
                if not args.skip_lyrics:
                    lyr_path = path.with_suffix(".txt")
                    if not lyr_path.exists():
                        lyrics = fetch_lyrics(desired["artist"], desired["title"])
                        if lyrics:
                            lyr_path.write_text(lyrics, encoding="utf-8")
                            report["lyrics_written"] += 1
            except Exception as exc:  # noqa: BLE001
                report["failed"].append({"path": str(path), "error": str(exc)})
                print(f"[FAIL] {path.name}: {exc}")
        elif tag_diff:
            print(f"[DRY] {path.name}: {tag_diff}")

        if tag_diff:
            report["changes"].append(entry)
        if idx % 100 == 0:
            print(f"progress: {idx}/{len(audio_files)}")

    pipeline_utils.atomic_write_json(config.IN_PLACE_REPORT, report)
    print(
        f"--- In-place enrichment {'APPLIED' if apply else 'DRY RUN'} ---\n"
        f"  scanned: {report['scanned']}\n"
        f"  tagged: {report['tagged']}\n"
        f"  art embedded: {report['art_embedded']}\n"
        f"  lyrics written: {report['lyrics_written']}\n"
        f"  AcoustID recovered: {report['acoustid_recovered']}\n"
        f"  failed: {len(report['failed'])}\n"
        f"  report: {config.IN_PLACE_REPORT}"
    )


if __name__ == "__main__":
    main()
