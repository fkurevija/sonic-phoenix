"""Regression tests for the 2026-11 fragility hardening findings.

These tests are deliberately RED against the pre-fix tree: they assert the
behaviour that each surgical fix is supposed to restore.
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
import pipeline_utils
from mutagen.easyid3 import EasyID3


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def source(filename: str) -> str:
    return (ROOT / filename).read_text(encoding="utf-8").replace("\r\n", "\n")


# shazamio is optional in the offline test environment.
if "shazamio" not in sys.modules:
    _fake_shazamio = types.ModuleType("shazamio")
    _fake_shazamio.Shazam = type("Shazam", (), {})
    sys.modules["shazamio"] = _fake_shazamio

shazam01d = load_module("sp_shazam01d", "01D_shazam_all_files.py")
consolidate3a = load_module("sp_consolidate3a", "03A_consolidate_by_artist.py")
publish5j = load_module("sp_publish5j", "05J_publish_to_home.py")
repair5a = load_module("sp_repair5a", "05A_repair_json.py")
polish4i = load_module("sp_polish4i", "04I_polish_and_enrich_v6.py")
eip = load_module("sp_eip", "enrich_in_place.py")
sync6d = load_module("sp_sync6d", "06D_spotify_sync_engine.py")
sync6e = load_module("sp_sync6e", "06E_spotify_discovery_sync.py")

FIXTURE_MP3 = ROOT / "tests" / "fixtures" / "silence.mp3"


def seed_mp3(path: Path, **tags: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FIXTURE_MP3, path)
    if tags:
        audio = EasyID3(str(path))
        for key, value in tags.items():
            audio[key] = value
        audio.save()


def enrich_env(base: Path, music: Path, argv: list[str]):
    return [
        mock.patch.object(config, "MUSIC_ROOT", music),
        mock.patch.object(config, "DATA_DIR", base / ".data"),
        mock.patch.object(config, "STATE_DIR", base / ".state"),
        mock.patch.object(config, "IN_PLACE_STATE", base / ".data/in_place_state.json"),
        mock.patch.object(config, "IN_PLACE_REPORT", base / ".data/report.json"),
        mock.patch.object(config, "TAG_BACKUP_DIR", base / ".data/tag_backups"),
        mock.patch.object(sys, "argv", argv),
    ]


class Finding01Shazam(unittest.TestCase):
    def test_wrapper_calls_recognizer_not_itself(self):
        tree = ast.parse(source("01D_shazam_all_files.py"))
        func = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                    and n.name == "_shazam_recognize")
        calls = [n for n in ast.walk(func) if isinstance(n, ast.Call)]
        self.assertFalse(
            any(isinstance(n.func, ast.Name) and n.func.id == "_shazam_recognize"
                for n in calls),
            "_shazam_recognize must not call itself",
        )
        self.assertTrue(
            any(getattr(n.func, "attr", None) == "recognize"
                and getattr(getattr(n.func, "value", None), "id", None) == "shazam"
                for n in calls),
            "_shazam_recognize must call shazam.recognize(key)",
        )

    def test_identify_file_routes_through_wrapper(self):
        class FakeRecognizer:
            async def recognize(self, key):
                return {"track": {"title": "T"}}

        wrapper_result = {"track": {"subtitle": "A", "title": "T",
                                   "genres": {"primary": "Pop"}}}
        with mock.patch.object(shazam01d, "_shazam_recognize",
                               new=mock.AsyncMock(return_value=wrapper_result)) as wrapper:
            results = {}
            with contextlib.redirect_stdout(io.StringIO()):
                asyncio.run(shazam01d.identify_file(
                    FakeRecognizer(), asyncio.Semaphore(2), Path("song.mp3"), results))
        wrapper.assert_awaited_once()
        self.assertTrue(results["song.mp3"]["success"])


class Finding02Consolidation(unittest.TestCase):
    def test_consolidate_derives_current_folder(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            sorted_root = base / "Sorted"
            seed_mp3(sorted_root / "Artist" / "Album" / "song.mp3", artist="Artist",
                     title="Song")
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(config, "MUSIC_ROOT", base))
                stack.enter_context(mock.patch.object(config, "SORTED_ROOT",
                                                      sorted_root))
                stack.enter_context(mock.patch.object(config, "DATA_DIR",
                                                      base / ".data"))
                stack.enter_context(mock.patch.object(consolidate3a, "LOG_FILE",
                                                      base / "log.json"))
                stack.enter_context(mock.patch.object(consolidate3a,
                                                      "MISMATCH_FILE",
                                                      base / "mismatch.json"))
                stack.enter_context(mock.patch.object(consolidate3a, "DRY_RUN",
                                                      True))
                with contextlib.redirect_stdout(io.StringIO()):
                    consolidate3a.consolidate()


class Finding03Publish(unittest.TestCase):
    def _run(self, base: Path, argv: list[str]):
        origin = base / "origin.json"
        report = base / "publish_report.json"
        origin.write_text(json.dumps({"h" * 16: {
            "sorted_path": str(base / "src.mp3"),
            "original_path": str(base / "home.mp3"),
        }}), encoding="utf-8")
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(config, "ORIGIN_MAP", origin))
            stack.enter_context(mock.patch.object(config, "PUBLISH_REPORT",
                                                  base / ".data" / "publish_report.json"))
            stack.enter_context(mock.patch.object(config, "DATA_DIR", base / ".data"))
            stack.enter_context(mock.patch.object(config, "STATE_DIR", base / ".state"))
            with mock.patch.dict(os.environ, {"SONIC_PHOENIX_CONFIRM": "1"}), \
                 mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(io.StringIO()):
                    publish5j.main()
        return json.loads((base / ".data" / "publish_report.json").read_text(
            encoding="utf-8"))

    def test_existing_home_skipped_without_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            seed_mp3(base / "src.mp3", artist="S")
            home = base / "home.mp3"
            home.write_bytes(b"x" * 100)
            before = home.read_bytes()
            report = self._run(base, ["05J_publish_to_home.py"])
            self.assertEqual(home.read_bytes(), before)
            self.assertEqual(len(report["skipped"]), 1)
            self.assertEqual(report["copied"], [])

    def test_overwrite_creates_versioned_atomic_backup(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            seed_mp3(base / "src.mp3", artist="S")
            (base / "home.mp3").write_bytes(b"x" * 100)
            for _ in range(2):
                report = self._run(base, ["05J_publish_to_home.py", "--overwrite"])
                self.assertEqual(report["failed"], [])
            backups = list((base / ".state" / "publish_backups").glob("home*"))
            self.assertEqual(len(backups), 2)

    def test_dry_run_never_backs_up(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            seed_mp3(base / "src.mp3", artist="S")
            (base / "home.mp3").write_bytes(b"x" * 100)
            self._run(base, ["05J_publish_to_home.py", "--dry", "--overwrite"])
            self.assertFalse((base / ".state" / "publish_backups").exists())


class Finding04Confirm(unittest.TestCase):
    SCRIPTS = ("02D_organize_music.py", "03A_consolidate_by_artist.py",
               "05J_publish_to_home.py", "05A_repair_json.py")

    def test_destructive_scripts_call_require_confirm(self):
        for filename in self.SCRIPTS:
            tree = ast.parse(source(filename))
            calls = [n for n in ast.walk(tree)
                     if isinstance(n, ast.Call) and getattr(n.func, "attr",
                                                            None) == "require_confirm"]
            self.assertTrue(calls,
                            f"{filename} never calls pipeline_utils.require_confirm")

    def test_main_without_confirm_refuses(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "broken.json"
            path.write_text("{oops", encoding="utf-8")
            with mock.patch.object(sys, "argv", ["05A_repair_json.py", str(path)]), \
                 mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("SONIC_PHOENIX_CONFIRM", None)
                with self.assertRaises(SystemExit):
                    repair5a.main()


class Finding05Lock(unittest.TestCase):
    def test_lock_works_without_fcntl(self):
        class FakeMsvcrt:
            LK_NBLCK = 1
            LK_UNLCK = 2

            @staticmethod
            def locking(fd, mode, nbytes):
                return None

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(config, "DATA_DIR", Path(td)), \
                 mock.patch.object(pipeline_utils, "fcntl", None), \
                 mock.patch.object(pipeline_utils, "msvcrt", FakeMsvcrt):
                with pipeline_utils.file_lock("probe"):
                    pass


class Finding06FromReportPinning(unittest.TestCase):
    def test_divergent_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            target = music / "song.mp3"
            seed_mp3(target, artist="Wrong", title="Wrong")
            fixture = [{"path": str(target), "artist": "Correct Artist", "album":
                        "Album", "title": "Correct Title", "year": "2020",
                        "track_number": "1", "cover_url":
                        "https://example.invalid/live.jpg", "source": "Lidarr"}]
            fp = base / "fixture.json"
            fp.write_text(json.dumps(fixture), encoding="utf-8")

            with ExitStack() as stack:
                for cm in enrich_env(base, music, ["enrich_in_place.py", "--fixture",
                                                   str(fp), "--dry"]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
            report = json.loads((base / ".data/report.json").read_text(encoding="utf-8"))
            reviewed = dict(report)
            reviewed["changes"] = [e for e in report["changes"] if e["path"] ==
                                   str(target)]
            reviewed["changes"][0]["artist"] = "Stale Reviewed Artist"
            reviewed["art_changes"] = []
            reviewed["lyric_changes"] = []
            rp = base / "reviewed.json"
            rp.write_text(json.dumps(reviewed), encoding="utf-8")

            with ExitStack() as stack:
                for cm in enrich_env(base, music, ["enrich_in_place.py", "--fixture",
                                                   str(fp), "--apply",
                                                   "--from-report", str(rp),
                                                   "--skip-art"]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as exc:
                        eip.main()
                self.assertEqual(exc.exception.code, 1)
            applied = json.loads((base / ".data/report.json").read_text(encoding="utf-8"))
            self.assertEqual(EasyID3(str(target))["artist"], ["Wrong"])
            self.assertEqual(applied["tagged"], 0)
            self.assertTrue(applied["failed"])


class Finding07RenameOriginMap(unittest.TestCase):
    def test_rename_updates_origin_map(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            seed_mp3(base / "old.mp3", artist="A")
            origin = base / "origin_map.json"
            origin.write_text(json.dumps({"h": {"sorted_path": str(base /
                                          "old.mp3")}}), encoding="utf-8")
            with mock.patch.object(config, "DATA_DIR", base / ".data"), \
                 mock.patch.object(config, "ORIGIN_MAP", origin):
                new = polish4i.rename_file(base / "old.mp3", "New Title")
            self.assertNotEqual(new.name, "old.mp3")
            updated = json.loads(origin.read_text(encoding="utf-8"))
            self.assertEqual(updated["h"]["sorted_path"], str(new))


class Finding08LyricsPolicy(unittest.TestCase):
    def test_policy_defaults_off(self):
        self.assertFalse(config.lyrics_enabled())
        self.assertTrue(config.lyrics_enabled(True))

    def test_04i_does_not_fetch_lyrics_by_default(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            seed_mp3(music / "Artist" / "Album" / "song.mp3", artist="Artist",
                     title="Song")
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(config, "MUSIC_ROOT", base))
                stack.enter_context(mock.patch.object(config, "SORTED_ROOT", music))
                stack.enter_context(mock.patch.object(config, "DATA_DIR",
                                                      base / ".data"))
                stack.enter_context(mock.patch.object(config, "ORIGIN_MAP",
                                                      base / "origin.json"))
                stack.enter_context(mock.patch.object(config, "ENRICHMENT_REPORT",
                                                      base / "report.json"))
                stack.enter_context(mock.patch.object(polish4i, "fetch_official",
                                                   return_value={"artist": "Artist",
                                                                 "title": "Song",
                                                                 "album": "Album",
                                                                 "art_url": ""}))
                stack.enter_context(mock.patch.object(polish4i, "write_tags"))
                stack.enter_context(mock.patch.object(polish4i, "download_art",
                                                      return_value=None))
                stack.enter_context(mock.patch.object(polish4i.time, "sleep"))
                fetch = stack.enter_context(mock.patch.object(polish4i, "fetch_lyrics",
                                                              return_value="words"))
                with contextlib.redirect_stdout(io.StringIO()):
                    polish4i.polish_and_enrich()
                self.assertEqual(fetch.call_count, 0)


class Finding09VersionedBackups(unittest.TestCase):
    def test_backup_tags_never_overwrites(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            with mock.patch.object(config, "TAG_BACKUP_DIR", base):
                first = eip.backup_tags(base / "song.mp3", {"artist": "A"})
                second = eip.backup_tags(base / "song.mp3", {"artist": "B"})
            self.assertIsNotNone(first)
            self.assertNotEqual(first, second)
            self.assertTrue(first.exists() and second.exists())


class Finding10TaggableExtensions(unittest.TestCase):
    def test_taggable_set_is_narrower_than_discoverable(self):
        self.assertIn(".mp3", config.TAGGABLE_EXTENSIONS)
        for ext in (".wma", ".ogg", ".opus", ".aac"):
            self.assertNotIn(ext, config.TAGGABLE_EXTENSIONS)

    def test_untaggable_file_is_skipped_explicitly(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            music.mkdir()
            (music / "song.wma").write_bytes(b"not audio")
            fp = base / "fixture.json"
            fp.write_text("[]", encoding="utf-8")
            with ExitStack() as stack:
                for cm in enrich_env(base, music, ["enrich_in_place.py", "--dry",
                                                   "--fixture", str(fp)]):
                    stack.enter_context(cm)
                with contextlib.redirect_stdout(io.StringIO()):
                    eip.main()
            report = json.loads((base / ".data/report.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(report.get("untaggable_skipped", 0), 1)


class Finding11FailureExit(unittest.TestCase):
    def test_failed_file_exits_nonzero_with_stage_status(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            music = base / "Music"
            target = music / "song.mp3"
            seed_mp3(target, artist="Wrong")
            fp = base / "fixture.json"
            fp.write_text(json.dumps([{"path": str(target), "artist": "Right",
                                       "album": "A", "title": "T", "year": "2020",
                                       "track_number": "1", "source": "Lidarr"}]),
                          encoding="utf-8")
            with ExitStack() as stack:
                for cm in enrich_env(base, music, ["enrich_in_place.py", "--apply",
                                                   "--fixture", str(fp),
                                                   "--skip-art"]):
                    stack.enter_context(cm)
                stack.enter_context(mock.patch.object(eip, "write_text_tags",
                                                      side_effect=RuntimeError("boom")))
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as caught:
                        eip.main()
            self.assertEqual(caught.exception.code, 1)
            report = json.loads((base / ".data/report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["stage_status"], "completed_with_failures")
            ledger = json.loads((base / ".state/pipeline_state.json").read_text(
                encoding="utf-8"))
            self.assertEqual(ledger["steps"]["enrich_in_place.py"]["status"],
                             "completed_with_failures")


class Finding12SpotifyState(unittest.TestCase):
    def test_state_write_is_locked_and_atomic(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            state_path = base / "state.json"
            engine = object.__new__(sync6d.SyncEngine)
            engine.state = {"processed_files": {}, "playlists": {}}
            with mock.patch.object(config, "DATA_DIR", base), \
                 mock.patch.object(config, "SPOTIFY_SYNC_STATE", state_path), \
                 mock.patch.object(sync6d.pipeline_utils, "atomic_write_json",
                                   wraps=sync6d.pipeline_utils.atomic_write_json) \
                as atomic, \
                 mock.patch.object(sync6d.pipeline_utils, "file_lock",
                                   wraps=sync6d.pipeline_utils.file_lock) as lock:
                engine._save_state()
            atomic.assert_called_once()
            lock.assert_called_once_with("spotify_sync_state")
            self.assertTrue(json.loads(state_path.read_text(encoding="utf-8")) ==
                            engine.state)

    def test_track_identity_is_stable(self):
        ident = sync6d.track_identity({"artist": "Artist", "title": "Title"})
        self.assertEqual(ident, sync6d.track_identity({"artist": "artist ",
                                                       "title": " TITLE"}))
        self.assertNotEqual(ident, sync6d.track_identity({"artist": "Other",
                                                          "title": "Title"}))


class Finding13DiscoveryLayout(unittest.TestCase):
    def test_flat_and_two_level_layouts(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            seed_mp3(base / "Artist" / "Album" / "song.mp3", artist="Artist",
                     title="Song")
            seed_mp3(base / "English" / "Artist2" / "Album" / "song2.mp3",
                     artist="Artist2", title="Song2")
            engine = object.__new__(sync6e.DiscoveryEngine)
            with mock.patch.object(config, "SORTED_ROOT", base):
                found = engine.get_local_artists()
            self.assertIn("artist", found)
            self.assertIn("artist2", found)

    def test_terminal_state_persisted_without_next_artist(self):
        class FakeSp:
            def search(self, **kwargs):
                return {"artists": {"items": []}}

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            state_path = base / "state.json"
            engine = object.__new__(sync6e.DiscoveryEngine)
            engine.sp = FakeSp()
            engine.playlist_cache = {}
            engine.state = {"processed_artists": {}, "playlists": {}}
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(config, "MUSIC_ROOT", base))
                stack.enter_context(mock.patch.object(config, "DATA_DIR", base))
                stack.enter_context(mock.patch.object(config,
                                                      "SPOTIFY_DISCOVERY_STATE",
                                                      state_path))
                stack.enter_context(mock.patch.object(engine, "get_local_artists",
                                                   return_value={"artist": "English"}))
                stack.enter_context(mock.patch.object(engine, "get_spotify_listen_list",
                                                      return_value={"artist"}))
                stack.enter_context(mock.patch.object(sync6e.time, "sleep"))
                engine.run_sync()
            persisted = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["processed_artists"]["artist"], "not_found")


class Finding14DurableState(unittest.TestCase):
    def test_durable_dir_is_separate_from_caches(self):
        self.assertTrue(hasattr(config, "STATE_DIR"))
        self.assertTrue(config.STATE_DIR in config.TAG_BACKUP_DIR.parents)

    def test_delete_guard_refuses_durable_state(self):
        self.assertTrue(hasattr(config, "guard_data_dir_deletion"))
        with self.assertRaises(SystemExit):
            config.guard_data_dir_deletion(config.STATE_DIR)


class Finding15SingleSource(unittest.TestCase):
    def test_no_duplicate_path_assignments(self):
        tree = ast.parse(source("config.py"))
        assigned = [n.targets[0].id for n in tree.body
                    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                    and n.targets[0].id in ("ORIGIN_MAP", "PUBLISH_REPORT")]
        self.assertEqual(assigned.count("ORIGIN_MAP"), 1)
        self.assertEqual(assigned.count("PUBLISH_REPORT"), 1)

    def test_mismatch_report_uses_config_constant(self):
        self.assertIn("config.MISMATCH_REPORT",
                      source("03A_consolidate_by_artist.py"))

    def test_retry_helper_reads_configured_attempts(self):
        calls = []

        def flaky():
            calls.append(1)
            raise RuntimeError("nope")

        with mock.patch.object(config, "NETWORK_RETRY_ATTEMPTS", 2), \
             mock.patch.object(pipeline_utils.time, "sleep"):
            with self.assertRaises(RuntimeError):
                pipeline_utils.retry_with_backoff(flaky)
        self.assertEqual(len(calls), 2)


class Finding16RepairBackup(unittest.TestCase):
    def test_repair_keeps_timestamped_backup(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            broken = base / "broken.json"
            original = '{"a": 1,\n    "b": 2,\n'
            broken.write_text('{"a": 1,\n    "b": {"c": ', encoding="utf-8")
            original = broken.read_text(encoding="utf-8")
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(config, "DATA_DIR", base /
                                                      ".data"))
                stack.enter_context(mock.patch.object(config, "STATE_DIR",
                                                      base / ".state"))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertTrue(repair5a.repair_json(broken))
            backups = list((base / ".state" / "json_repair_backups").glob("broken*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"),
                             '{"a": 1,\n    "b": {"c": ')
            self.assertEqual(json.loads(broken.read_text(encoding="utf-8")),
                             {"a": 1})


class Finding17Preflight(unittest.TestCase):
    def test_two_step_repo_root_fallback(self):
        text = source("ultimate-music-manager/scripts/preflight.sh")
        self.assertIn('REPO_ROOT="$(dirname "$REPO_ROOT")"', text)


class Finding18CI(unittest.TestCase):
    def test_workflow_runs_pytest_and_smoke(self):
        text = source(".github/workflows/tests.yml")
        self.assertIn("pytest", text)
        self.assertIn("smoke_all_phases.py", text)

    def test_agents_doc_points_at_tests_dir(self):
        text = source("AGENTS.md")
        self.assertIn("`tests/`", text)
        self.assertNotIn("`test/`", text)

    def test_smoke_script_exists(self):
        self.assertTrue((ROOT / "tests" / "smoke_all_phases.py").exists())


if __name__ == "__main__":
    unittest.main()
