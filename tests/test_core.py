import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin.video.cda.client"))
from resources.lib import cda, media, storage


class SearchTests(unittest.TestCase):
    def test_video_cards_exclude_collections_and_decode_metadata(self):
        html = '''<div class="video-clip-wrapper"><label title="A &amp; B&lt;br /&gt;Plot">
        <div class="video-clip"><a href="/video/123abc"><img class="video-clip-image"
        src="//images.example/thumb.jpg"><span class="timeElem">01:02:03</span></a>
        <div><a class="link-title-visit" href="/video/123abc/vfilm">Example &amp; title</a>
        <span class="flag-video-premium">premium</span></div></div></label></div>
        <div class="video-clip-wrapper"><a class="link-title-visit" href="/user/folder/12">Folder</a></div>
        <a class="btnRed sbmNext" href="/video/show/example/p2">Next</a>'''
        items, more = cda.parse_search(html)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0], dict(title="Example & title", url="https://www.cda.pl/video/123abc",
                                      thumbnail="https://images.example/thumb.jpg", duration=3723,
                                      description="A & B\nPlot", premium=True))
        self.assertTrue(more)

    def test_unrelated_links_do_not_become_results(self):
        self.assertEqual(cda.parse_search('<a href="/video/123abc">Advert</a>'), ([], False))

    def test_safe_urls_and_query_encoding(self):
        self.assertEqual(cda.video_url("https://m.cda.pl/video/123abc/vfilm?x=1"),
                         "https://www.cda.pl/video/123abc")
        for url in ("https://cda.pl.evil.example/video/1", "file:///video/1", "https://www.cda.pl/user"):
            with self.assertRaises(ValueError):
                cda.video_url(url)
        self.assertEqual(cda.search_url("a/b ż"), "https://www.cda.pl/video/show/a%2Fb%20%C5%BC")
        self.assertTrue(cda.search_url("example", 2).endswith("/p2"))


class StorageTests(unittest.TestCase):
    def test_confirmed_library_paths(self):
        self.assertEqual(str(storage.destination("/media", "movie", "Example", year="2024")),
                         "/media/Movies/Example (2024)/Example (2024)")
        self.assertEqual(str(storage.destination("/media", "episode", "Example", season="1", episode="3")),
                         "/media/TV Shows/Example/Season 01/Example - S01E03")

    def test_missing_metadata_is_not_guessed(self):
        for params in (dict(kind="movie", title="Film 2024"),
                       dict(kind="episode", title="Show S01E01", season="1")):
            with self.assertRaises(ValueError):
                storage.destination("/media", **params)

    def test_titles_cannot_escape_storage(self):
        path = storage.destination("/media", "other", "../../bad:name", video_id="123abc")
        self.assertTrue(path.is_relative_to(Path("/media")))
        self.assertNotIn("..", path.parts)
        with self.assertRaises(ValueError):
            storage.component("...")

    def test_unmounted_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                storage.check_storage(root, require_mount=True)
            self.assertEqual(storage.check_storage(root), root)
        with self.assertRaises(ValueError):
            storage.check_storage("nfs://example/media")

    def test_nfo_contains_only_explicit_release_fields(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "video.nfo"
            media.write_nfo(path, "episode", "Example & Co", "https://www.cda.pl/video/123abc",
                            season="0", episode="2")
            nfo = ET.parse(path).getroot()
            self.assertEqual(nfo.tag, "episodedetails")
            self.assertEqual(nfo.findtext("showtitle"), "Example & Co")
            self.assertEqual(nfo.findtext("season"), "0")
            self.assertIsNone(nfo.find("year"))

    def test_download_rejects_existing_video_and_releases_lock(self):
        with tempfile.TemporaryDirectory() as root:
            stem = Path(root) / "Example"
            Path(str(stem) + ".mp4").write_bytes(b"existing video")
            with self.assertRaisesRegex(ValueError, "already contains"):
                media.download("https://www.cda.pl/video/123abc", stem, root,
                               dict(kind="other", title="Example"))
            self.assertFalse(Path(str(stem) + ".download.lock").exists())
            self.assertEqual(Path(str(stem) + ".mp4").read_bytes(), b"existing video")

    def test_download_failure_keeps_partial_file_and_releases_lock(self):
        with tempfile.TemporaryDirectory() as root:
            stem = Path(root) / "Example"
            partial = Path(str(stem) + ".mp4.part")
            partial.write_bytes(b"partial")
            with patch.object(media, "run_worker", side_effect=RuntimeError("cancelled")):
                with self.assertRaisesRegex(RuntimeError, "cancelled"):
                    media.download("https://www.cda.pl/video/123abc", stem, root,
                                   dict(kind="other", title="Example"))
            self.assertEqual(partial.read_bytes(), b"partial")
            self.assertFalse(Path(str(stem) + ".download.lock").exists())
            self.assertFalse(Path(str(stem) + ".nfo").exists())

    def test_mount_check_prevents_creating_destination(self):
        with tempfile.TemporaryDirectory() as root:
            stem = Path(root) / "Movies" / "Example"
            with self.assertRaisesRegex(ValueError, "not mounted"):
                media.download("https://www.cda.pl/video/123abc", stem, root,
                               dict(kind="other", title="Example"), require_mount=True)
            self.assertFalse(stem.parent.exists())


class LocalPlaybackTests(unittest.TestCase):
    url = "https://www.cda.pl/video/123abc"

    def saved(self, root, stem="Renamed movie", temporary=False):
        path = Path(root) / (".temporary" if temporary else "Movies") / stem
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(".mp4").write_bytes(b"complete video")
        media.write_nfo(path.with_suffix(".nfo"), "other", "Original title", self.url)
        return path.with_suffix(".mp4")

    def play_saved(self, root, keep=True):
        import importlib.util
        from types import ModuleType
        from unittest.mock import MagicMock
        addon_root = Path(__file__).resolve().parents[1] / 'plugin.video.cda.client'
        addon = MagicMock()
        addon.getAddonInfo.side_effect = lambda key: str(addon_root) if key == 'path' else str(Path(root) / 'profile')
        addon.getSetting.return_value = root
        addon.getSettingBool.side_effect = lambda key: keep if key == 'keep_downloads' else False
        modules = {name: ModuleType(name) for name in ('xbmc', 'xbmcaddon', 'xbmcgui', 'xbmcplugin', 'xbmcvfs')}
        modules['xbmcaddon'].Addon = lambda: addon
        modules['xbmcvfs'].translatePath = lambda path: path
        modules['xbmcgui'].Dialog = MagicMock()
        modules['xbmcgui'].ListItem = MagicMock()
        modules['xbmcplugin'].setResolvedUrl = MagicMock()
        with patch.dict(sys.modules, modules), patch.object(sys, 'argv', ['plugin://plugin.video.cda.client/', '1', '']):
            spec = importlib.util.spec_from_file_location('cda_test_addon', addon_root / 'addon.py')
            ui = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ui)
            with patch.object(ui.streaming, 'launch', side_effect=AssertionError('Unexpected downloader launch')):
                ui.play_video(self.url)
        modules['xbmcplugin'].setResolvedUrl.assert_called_once()
        self.assertTrue(modules['xbmcplugin'].setResolvedUrl.call_args.args[1])
        path = Path(modules['xbmcgui'].ListItem.call_args.kwargs['path'])
        title = modules['xbmcgui'].ListItem.return_value.getVideoInfoTag.return_value.setTitle.call_args.args[0]
        return path, title, '.temporary' in path.parts

    def test_existing_renamed_copy_plays_without_any_cda_request(self):
        with tempfile.TemporaryDirectory() as root:
            path = self.saved(root)
            with patch.object(media, "extract", side_effect=AssertionError("Unexpected CDA request")):
                with patch.object(media, "run_worker", side_effect=AssertionError("Unexpected download")):
                    self.assertEqual(self.play_saved(root), (path, "Original title", False))

    def test_temporary_download_is_removed_after_playback(self):
        with tempfile.TemporaryDirectory() as root:
            path = self.saved(root, temporary=True)
            with patch.object(media, "extract", side_effect=AssertionError("Unexpected CDA request")):
                self.assertEqual(self.play_saved(root, keep=False), (path, "Original title", True))
            storage.remove_temporary(root, path)
            self.assertFalse(path.exists())
            self.assertFalse(path.with_suffix(".nfo").exists())

    def test_disabling_retention_does_not_remove_existing_saved_video(self):
        with tempfile.TemporaryDirectory() as root:
            path = self.saved(root)
            with patch.object(media, "extract", side_effect=AssertionError("Unexpected CDA request")):
                self.assertEqual(self.play_saved(root, keep=False)[0], path)
            storage.remove_temporary(root, path)
            self.assertTrue(path.exists())

    def test_incomplete_video_is_not_reused(self):
        with tempfile.TemporaryDirectory() as root:
            path = self.saved(root)
            path.write_bytes(b"")
            self.assertIsNone(storage.find_saved(root, "123abc"))

    def test_temporary_cleanup_requires_source_nfo(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".temporary" / "unrelated.mp4"
            path.parent.mkdir()
            path.write_bytes(b"unrelated")
            storage.remove_temporary(root, path)
            self.assertTrue(path.exists())


class WorkerTests(unittest.TestCase):
    def test_worker_failure_is_reported_without_network(self):
        with self.assertRaisesRegex(RuntimeError, "Unknown worker action"):
            media.run_worker({"action": "invalid"})

    def test_worker_transports_results_and_progress(self):
        with tempfile.TemporaryDirectory() as root:
            worker = Path(root) / "worker.py"
            worker.write_text('import json, sys\njson.loads(sys.stdin.readline())\n'
                              'print(json.dumps({"event": "progress", "data": {"downloaded_bytes": 12}}))\n'
                              'print(json.dumps({"event": "result", "data": "complete"}))\n')
            statuses = []
            with patch.object(Path, "with_name", return_value=worker):
                result = media.run_worker({}, statuses.append)
            self.assertEqual(result, "complete")
            self.assertEqual(statuses, [{"downloaded_bytes": 12}])

    def test_cancellation_stops_worker(self):
        with tempfile.TemporaryDirectory() as root:
            worker = Path(root) / "worker.py"
            worker.write_text('import json, sys, time\njson.loads(sys.stdin.readline())\n'
                              'print(json.dumps({"event": "progress", "data": {}}), flush=True)\n'
                              'time.sleep(30)\n')

            def cancel(status):
                raise RuntimeError("cancelled")

            with patch.object(Path, "with_name", return_value=worker):
                with self.assertRaisesRegex(RuntimeError, "cancelled"):
                    media.run_worker({}, cancel)


if __name__ == "__main__":
    unittest.main()
