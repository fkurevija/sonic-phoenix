from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import pipeline_utils  # noqa: E402
from contextlib import ExitStack
from mutagen.easyid3 import EasyID3
spec = importlib.util.spec_from_file_location("eip", ROOT / "enrich_in_place.py")
eip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eip)

# seed_mp3 lives in the sibling hardening suite; import it rather than
# duplicating the seed logic here.
from tests.test_hardening import seed_mp3  # noqa: E402


class HelperTests(unittest.TestCase):
    def test_close_enough(self):
        self.assertTrue(eip.close_enough("The Beatles", "Beatles"))
        self.assertTrue(eip.close_enough("Guns N' Roses", "Guns N Roses"))
        self.assertFalse(eip.close_enough("Eagles", "Interpol"))

    def test_host_path(self):
        config.MUSIC_ROOT = Path("/mnt/Storage/Music")
        self.assertEqual(
            eip.host_path("/media/Music/Artist/Album/song.flac"),
            Path("/mnt/Storage/Music/Artist/Album/song.flac"),
        )
        self.assertIsNone(eip.host_path("/downloads/song.flac"))

    def test_embedded_art_detected(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "song.mp3"
            shutil.copy2(ROOT / "tests/fixtures/silence.mp3", target)
            self.assertFalse(eip.has_embedded_art(target))
            from mutagen.id3 import APIC, ID3
            tags = ID3(str(target))
            tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=b"fake-jpeg"))
            tags.save()
            self.assertTrue(eip.has_embedded_art(target))

    def test_flac_cover_embed_round_trip(self):
        from mutagen.flac import FLAC, Picture
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "song.flac"
            # Minimal valid FLAC: fLaC + STREAMINFO block (34 bytes), no audio
            # frames. Enough for mutagen to open it and edit tags/pictures.
            streaminfo = bytes([
                0x10, 0x00,  # min_blocksize 4096
                0x10, 0x00,  # max_blocksize 4096
                0x00, 0x00, 0x00,  # min_framesize 0
                0x00, 0x00, 0x00,  # max_framesize 0
                0x0A, 0xC4, 0x41, 0x3C,  # sample_rate 44100, 1 ch, 16-bit
                0x00, 0x00, 0x00, 0x00,  # total_samples 0 (high)
                0x00, 0x00, 0x00, 0x00,  # total_samples 0 (low)
                0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            ])  # MD5 (16 bytes)
            target.write_bytes(b"fLaC" + bytes([0x80, 0x00, 0x00, 0x22]) + streaminfo)
            audio = FLAC(target)
            audio["artist"] = ["A"]
            audio["title"] = ["T"]
            audio.save()
            self.assertFalse(eip.has_embedded_art(target))
            eip.embed_art(target, b"fake-jpeg")
            self.assertTrue(eip.has_embedded_art(target))
            audio = FLAC(target)
            self.assertEqual(len(audio.pictures), 1)
            self.assertEqual(audio.pictures[0].data, b"fake-jpeg")

    def test_redaction(self):
        redacted = pipeline_utils._redact({"api_key": "secret", "artist": "X"})
        self.assertEqual(redacted["api_key"], "[REDACTED]")
        self.assertEqual(redacted["artist"], "X")


class InPlaceTests(unittest.TestCase):
    def test_apply_verify_and_resume(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            music.mkdir()
            target = music / "song.mp3"
            shutil.copy2(ROOT / "tests/fixtures/silence.mp3", target)

            from mutagen.easyid3 import EasyID3
            tags = EasyID3(str(target))
            tags["artist"] = "Wrong Artist"
            tags["title"] = "Wrong Title"
            tags["album"] = "Wrong Album"
            tags.save()

            fixture = [{
                "path": str(target),
                "artist": "Electric Light Orchestra",
                "album": "Afterglow",
                "title": "Tightrope",
                "year": "1979",
                "track_number": "2",
                "source": "Lidarr",
            }]
            fixture_path = base / "fixture.json"
            fixture_path.write_text(json.dumps(fixture))

            with mock.patch.object(config, "MUSIC_ROOT", music), \
                 mock.patch.object(config, "DATA_DIR", base / ".data"), \
                 mock.patch.object(config, "IN_PLACE_STATE", base / ".state/in_place_state.json"), \
                 mock.patch.object(config, "IN_PLACE_REPORT", base / ".data/report.json"), \
                 mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/tag_backups"), \
                 mock.patch.object(sys, "argv", ["enrich_in_place.py", "--fixture", str(fixture_path),
                                                 "--apply", "--skip-art", "--skip-lyrics"]):
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
                report = json.loads((base / ".data/report.json").read_text())
                self.assertEqual(report["tagged"], 1)
                self.assertEqual(report["verified"], 1)
                self.assertEqual(report["backups"], 1)

            final = EasyID3(str(target))
            self.assertEqual(final["artist"], ["Electric Light Orchestra"])
            self.assertEqual(final["title"], ["Tightrope"])
            self.assertEqual(final["album"], ["Afterglow"])
            self.assertEqual(final["tracknumber"], ["2"])

            with mock.patch.object(config, "MUSIC_ROOT", music), \
                 mock.patch.object(config, "DATA_DIR", base / ".data"), \
                 mock.patch.object(config, "IN_PLACE_STATE", base / ".state/in_place_state.json"), \
                 mock.patch.object(config, "IN_PLACE_REPORT", base / ".data/report.json"), \
                 mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/tag_backups"), \
                 mock.patch.object(sys, "argv", ["enrich_in_place.py", "--fixture", str(fixture_path),
                                                 "--apply", "--skip-art", "--skip-lyrics"]):
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
                report2 = json.loads((base / ".data/report.json").read_text())
                self.assertEqual(report2["resumed"], 1)
                self.assertEqual(report2["tagged"], 0)


    def test_lyrics_are_opt_in(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            music.mkdir()
            target = music / "song.mp3"
            shutil.copy2(ROOT / "tests/fixtures/silence.mp3", target)
            fixture = [{"path": str(target), "artist": "Artist", "album": "Album",
                        "title": "Title", "year": "2020", "track_number": "1",
                        "source": "Lidarr"}]
            fp = base / "fixture.json"
            fp.write_text(json.dumps(fixture))

            def patch_env(argv):
                return [
                    mock.patch.object(config, "MUSIC_ROOT", music),
                    mock.patch.object(config, "DATA_DIR", base / ".data"),
                    mock.patch.object(config, "IN_PLACE_STATE", base / ".state/state.json"),
                    mock.patch.object(config, "IN_PLACE_REPORT", base / ".data/report.json"),
                    mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/backups"),
                    mock.patch.object(sys, "argv", argv),
                ]

            from contextlib import ExitStack
            argv_default = ["enrich_in_place.py", "--fixture", str(fp), "--apply", "--skip-art"]
            with ExitStack() as stack:
                for cm in patch_env(argv_default):
                    stack.enter_context(cm)
                with mock.patch.object(eip, "fetch_lyrics", return_value="lyrics") as fetch:
                    with contextlib.redirect_stdout(io.StringIO()):
                        eip.main()
                    self.assertEqual(fetch.call_count, 0)
                report = json.loads((base / ".data/report.json").read_text())
                self.assertFalse(report["lyrics_enabled"])

            argv_lyrics = ["enrich_in_place.py", "--fixture", str(fp), "--apply",
                           "--skip-art", "--lyrics", "--force"]
            with ExitStack() as stack:
                for cm in patch_env(argv_lyrics):
                    stack.enter_context(cm)
                with mock.patch.object(eip, "fetch_lyrics", return_value="lyrics") as fetch:
                    with contextlib.redirect_stdout(io.StringIO()):
                        eip.main()
                    self.assertEqual(fetch.call_count, 1)
                report = json.loads((base / ".data/report.json").read_text())
                self.assertTrue(report["lyrics_enabled"])
                self.assertEqual(report["lyrics_written"], 1)
            self.assertTrue(target.with_suffix(".txt").exists())


    def test_dry_run_reports_art_and_lyrics(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            music.mkdir()
            target = music / "song.mp3"
            shutil.copy2(ROOT / "tests/fixtures/silence.mp3", target)
            fixture = [{"path": str(target), "artist": "Artist", "album": "Album",
                        "title": "Title", "year": "2020", "track_number": "1",
                        "cover_url": "https://example.invalid/cover.jpg", "source": "Lidarr"}]
            fp = base / "fixture.json"
            fp.write_text(json.dumps(fixture))
            with ExitStack() as stack:
                for cm in self._env_patches(base, music, ["enrich_in_place.py", "--fixture",
                        str(fp), "--dry", "--lyrics"]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
                report = json.loads((base / ".data/in_place_enrichment_report.json").read_text())
            self.assertEqual(len(report["art_changes"]), 1)
            self.assertEqual(len(report["lyric_changes"]), 1)
            self.assertEqual(len(report["changes"]), 1)
            self.assertFalse(report["apply"])

    def test_from_report_applies_only_selected_files(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            music.mkdir()
            a = music / "a.mp3"
            b = music / "b.mp3"
            for p in (a, b):
                shutil.copy2(ROOT / "tests/fixtures/silence.mp3", p)
                tags = EasyID3(str(p))
                tags["artist"] = "Wrong"
                tags.save()
            fixture = [
                {"path": str(a), "artist": "Correct A", "album": "Album", "title": "A",
                 "year": "2020", "track_number": "1", "source": "Lidarr"},
                {"path": str(b), "artist": "Correct B", "album": "Album", "title": "B",
                 "year": "2020", "track_number": "2", "source": "Lidarr"},
            ]
            fp = base / "fixture.json"
            fp.write_text(json.dumps(fixture))
            with ExitStack() as stack:
                for cm in self._env_patches(base, music, ["enrich_in_place.py", "--fixture",
                        str(fp), "--dry"]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
                report = json.loads((base / ".data/in_place_enrichment_report.json").read_text())
            self.assertEqual(len(report["changes"]), 2)
            reviewed = dict(report)
            reviewed["changes"] = [e for e in report["changes"] if e["path"] == str(a)]
            reviewed["art_changes"] = []
            reviewed["lyric_changes"] = []
            rp = base / "reviewed.json"
            rp.write_text(json.dumps(reviewed))
            with ExitStack() as stack:
                for cm in self._env_patches(base, music, ["enrich_in_place.py", "--fixture",
                        str(fp), "--apply", "--from-report", str(rp)]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
            self.assertEqual(EasyID3(str(a))["artist"], ["Correct A"])
            self.assertEqual(EasyID3(str(b))["artist"], ["Wrong"])

    @staticmethod
    def _env_patches(base, music, argv):
        return [
            mock.patch.object(config, "MUSIC_ROOT", music),
            mock.patch.object(config, "DATA_DIR", base / ".data"),
            mock.patch.object(config, "IN_PLACE_STATE", base / ".state/state.json"),
            mock.patch.object(config, "IN_PLACE_REPORT", base / ".data/in_place_enrichment_report.json"),
            mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/tag_backups"),
            mock.patch.object(sys, "argv", argv),
        ]

    def test_scoped_album_id_only_walks_selected_paths(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            target = music / "Artist" / "Album" / "song.mp3"
            target.parent.mkdir(parents=True)
            shutil.copy2(ROOT / "tests" / "fixtures" / "silence.mp3", target)
            seed_mp3(target, artist="Artist", title="Song")
            fp = base / "fixture.json"
            fp.write_text(json.dumps([{"path": str(target), "artist": "Artist",
                                       "album": "Album", "title": "Song",
                                       "year": "2020", "track_number": "1",
                                       "source": "Lidarr"}]))

            with mock.patch.object(config, "MUSIC_ROOT", music), \
                 mock.patch.object(config, "DATA_DIR", base / ".data"), \
                 mock.patch.object(config, "IN_PLACE_STATE", base / ".state/state.json"), \
                 mock.patch.object(config, "IN_PLACE_REPORT",
                                   base / ".data/in_place_enrichment_report.json"), \
                 mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/tag_backups"), \
                 mock.patch.object(sys, "argv",
                                   ["enrich_in_place.py", "--fixture", str(fp),
                                    "--apply", "--skip-art", "--skip-lyrics",
                                    "--album-id", "99"]):
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
            report = json.loads((base / ".data/in_place_enrichment_report.json").read_text())
            self.assertEqual(report["scanned"], 1)
            self.assertEqual(report["resumed"], 0)
            self.assertEqual(report["skipped"], 0)

    def test_lyrics_detects_existing_lrc_sidecar(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            target = music / "song.mp3"
            target.parent.mkdir(parents=True)
            shutil.copy2(ROOT / "tests" / "fixtures" / "silence.mp3", target)
            target.with_suffix(".lrc").write_text("[00:00] test\n", encoding="utf-8")
            fp = base / "fixture.json"
            fp.write_text(json.dumps([{"path": str(target), "artist": "Artist",
                                       "album": "Album", "title": "Song",
                                       "year": "2020", "track_number": "1",
                                       "source": "Lidarr"}]))

            with ExitStack() as stack:
                for cm in self._env_patches(base, music, ["enrich_in_place.py",
                                    "--fixture", str(fp), "--apply",
                                    "--skip-art", "--lyrics", "--force"]):
                    stack.enter_context(cm)
                with mock.patch.object(eip, "fetch_lyrics", return_value="lyrics") as fetch:
                    with contextlib.redirect_stdout(io.StringIO()):
                        eip.main()
                self.assertEqual(fetch.call_count, 0)
            report = json.loads((base / ".data/in_place_enrichment_report.json").read_text())
            self.assertEqual(report["lyric_changes"], [])
            self.assertFalse(target.with_suffix(".txt").exists())


if __name__ == "__main__":
    unittest.main()
