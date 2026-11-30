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

import config
import pipeline_utils
spec = importlib.util.spec_from_file_location("eip", ROOT / "enrich_in_place.py")
eip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eip)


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
                 mock.patch.object(config, "IN_PLACE_STATE", base / ".data/in_place_state.json"), \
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
                 mock.patch.object(config, "IN_PLACE_STATE", base / ".data/in_place_state.json"), \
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
                    mock.patch.object(config, "IN_PLACE_STATE", base / ".data/state.json"),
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


if __name__ == "__main__":
    unittest.main()
