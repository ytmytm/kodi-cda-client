import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin.video.cda.client'))
from resources.lib import media, storage, streaming


@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is needed for local HLS integration tests')
class StreamingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = tempfile.TemporaryDirectory()
        cls.source = Path(cls.fixture.name) / 'source.mp4'
        cls.ffmpeg = shutil.which('ffmpeg')
        subprocess.run([cls.ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=160x90:rate=25',
                        '-f', 'lavfi', '-i', 'sine=frequency=440', '-t', '8', '-c:v', 'libx264',
                        '-threads', '1', '-pix_fmt', 'yuv420p', '-g', '25', '-c:a', 'aac', str(cls.source)], check=True)
        cls.slow = Path(cls.fixture.name) / 'ffmpeg-slow'
        cls.slow.write_text('#!/usr/bin/env python3\nimport os,sys\nargs=sys.argv[1:]\n'
                            'if "-hls_time" in args:\n'
                            ' args=[part for arg in args for part in (["-re",arg] if arg=="-i" else [arg])]\n'
                            f'os.execv({cls.ffmpeg!r}, [{cls.ffmpeg!r}]+args)\n')
        cls.slow.chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'media'
        self.root.mkdir()
        self.job = Path(self.temp.name) / 'job'
        self.job.mkdir()
        self.thread = None
        self.mock = patch.object(media, 'extract', return_value={
            'id': '123abc', 'title': 'Fixture', 'duration': 8, 'url': str(self.source)})
        self.mock.start()

    def tearDown(self):
        streaming.stop(self.job)
        if self.thread:
            self.thread.join(timeout=10)
            self.assertFalse(self.thread.is_alive(), 'Streaming worker failed to shut down')
        self.mock.stop()
        self.temp.cleanup()

    def start(self, keep=True, slow=False):
        (self.job / 'request.json').write_text(json.dumps(dict(
            url='https://www.cda.pl/video/123abc', root=str(self.root), keep=keep,
            require_mount=False, ffmpeg=str(self.slow) if slow else self.ffmpeg)))
        self.thread = threading.Thread(target=streaming.run, args=(self.job,), daemon=True)
        self.thread.start()

    def wait(self, predicate, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = streaming.read_state(self.job)
            if predicate(state):
                return state
            time.sleep(.05)
        self.fail('Streaming state timeout: ' + repr(streaming.read_state(self.job)))

    def test_completed_download_is_cached_but_relay_survives_until_stop(self):
        self.start()
        state = self.wait(lambda s: s.get('phase') == 'complete')
        self.assertTrue(state['ready'])
        self.assertTrue(self.thread.is_alive())
        with urlopen(state['url']) as response:
            playlist = response.read().decode()
        self.assertIn('#EXT-X-ENDLIST', playlist)
        segment = next(line for line in playlist.splitlines() if line.endswith('.ts'))
        with urlopen(state['url'].replace('stream.m3u8', segment)) as response:
            self.assertGreater(len(response.read()), 0)
        for name in ('archive.mp4', '../request.json'):
            with self.assertRaises(HTTPError):
                urlopen(state['url'].replace('stream.m3u8', name))
        cached = storage.find_saved(self.root, '123abc')
        self.assertIsNotNone(cached)
        streaming.stop(self.job)
        self.wait(lambda s: s.get('closed'))
        self.assertTrue(cached[0].exists())
        self.assertFalse((self.root / '.buffer' / 'job').exists())
        self.assertFalse((self.root / '.buffer' / '123abc.lock').exists())

    def test_stopping_disposable_stream_before_completion_cancels_and_cleans(self):
        self.start(keep=False, slow=True)
        self.wait(lambda s: s.get('ready'))
        self.assertIsNone(storage.find_saved(self.root, '123abc', include_temporary=True))
        streaming.stop(self.job)
        self.wait(lambda s: s.get('closed'))
        self.assertFalse((self.root / '.buffer' / 'job').exists())
        self.assertFalse(list(self.root.rglob('*.nfo')))
        self.assertFalse(list(self.root.rglob('*.mp4')))

    def test_stopped_retained_stream_finishes_saving(self):
        self.start(keep=True, slow=True)
        self.wait(lambda s: s.get('ready'))
        streaming.stop(self.job)
        state = self.wait(lambda s: s.get('closed'))
        self.assertNotEqual(state['phase'], 'error')
        self.assertIsNotNone(storage.find_saved(self.root, '123abc'))

    def test_completed_disposable_archive_is_removed_on_stop(self):
        self.start(keep=False)
        state = self.wait(lambda s: s.get('phase') == 'complete')
        self.assertTrue(Path(state['archive']).exists())
        streaming.stop(self.job)
        self.wait(lambda s: s.get('closed'))
        self.assertFalse(Path(state['archive']).exists())
        self.assertFalse(Path(state['archive']).with_suffix('.nfo').exists())

    def test_explicit_cancellation_does_not_finish_a_retained_download(self):
        self.start(keep=True, slow=True)
        self.wait(lambda s: s.get('ready'))
        (self.job / 'cancel').touch()
        self.wait(lambda s: s.get('closed'))
        self.assertFalse(list(self.root.rglob('*.nfo')))
        self.assertFalse(list(self.root.rglob('*.mp4')))

    def test_new_launch_recovers_a_dead_workers_lock(self):
        jobs = Path(self.temp.name) / 'jobs'
        old = jobs / 'old-job'
        old.mkdir(parents=True)
        request = dict(url='https://www.cda.pl/video/123abc', root=str(self.root), keep=True)
        (old / 'request.json').write_text(json.dumps(request))
        (old / 'pid').write_text('999999999')
        buffers = self.root / '.buffer'
        (buffers / 'old-job').mkdir(parents=True)
        (buffers / '123abc.lock').write_text(old.name)
        with patch.object(subprocess, 'Popen') as process:
            process.return_value.pid = 999999998
            job = streaming.launch(jobs, request['url'], str(self.root), True, self.ffmpeg)
        self.assertTrue((job / 'request.json').exists())
        self.assertFalse((buffers / '123abc.lock').exists())
        self.assertFalse((buffers / 'old-job').exists())

    def test_finished_worker_is_reaped_without_waiting_for_running_processes(self):
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(.2)'])
        (self.job / 'pid').write_text(str(process.pid))
        streaming.reap(self.job)
        self.assertFalse((self.job / 'reaped').exists())
        time.sleep(.4)
        streaming.reap(self.job)
        self.assertTrue((self.job / 'reaped').exists())
        self.assertFalse(Path('/proc', str(process.pid)).exists())
        process.wait()

    def test_existing_unindexed_file_is_not_overwritten(self):
        stem = storage.destination(self.root, 'other', 'Fixture', video_id='123abc')
        stem.parent.mkdir(parents=True)
        video = Path(str(stem) + '.mp4')
        video.write_bytes(b'existing')
        self.start()
        self.wait(lambda s: s.get('phase') == 'error' and s.get('closed'))
        self.assertEqual(video.read_bytes(), b'existing')

    def test_metadata_failure_does_not_leave_locks_or_partial_archives(self):
        self.mock.stop()
        self.mock = patch.object(media, 'extract', side_effect=RuntimeError('Source unavailable'))
        self.mock.start()
        self.start()
        state = self.wait(lambda s: s.get('closed'))
        self.assertEqual(state['phase'], 'error')
        self.assertFalse((self.root / '.buffer' / '123abc.lock').exists())
        self.assertFalse(list(self.root.rglob('*.nfo')))

    def test_a_file_created_during_download_is_not_replaced_at_publication(self):
        import os
        original_link = os.link

        def raced_link(source, destination):
            Path(destination).write_bytes(b'another download')
            return original_link(source, destination)

        streaming.stop(self.job)
        with patch.object(os, 'link', side_effect=raced_link):
            self.start()
            state = self.wait(lambda s: s.get('closed'))
        self.assertEqual(state['phase'], 'error')
        videos = list(self.root.rglob('*.mp4'))
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0].read_bytes(), b'another download')

    def test_shortened_download_is_not_published_as_a_complete_video(self):
        media.extract.return_value = {'id': '123abc', 'title': 'Fixture', 'duration': 50, 'url': str(self.source)}
        streaming.stop(self.job)
        self.start()
        state = self.wait(lambda s: s.get('closed'))
        self.assertEqual(state['phase'], 'error')
        self.assertIn('before the video finished', state['error'])
        self.assertIsNone(storage.find_saved(self.root, '123abc'))
