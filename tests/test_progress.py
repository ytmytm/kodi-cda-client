import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin.video.cda.client'))
from resources.lib.progress import DownloadProgress, display


class ProgressTests(unittest.TestCase):
    def test_total_and_eta_include_the_remaining_audio_track(self):
        tracker = DownloadProgress([{'format_id': 'video', 'filesize': 1000},
                                    {'format_id': 'audio', 'filesize': 200}])
        status = tracker.update({'status': 'downloading', 'info_dict': {'format_id': 'video'},
                                 'downloaded_bytes': 600, 'total_bytes': 1000, 'speed': 100})
        self.assertEqual(status['percent'], 50)
        self.assertEqual(status['eta'], 6)
        tracker.update({'status': 'finished', 'info_dict': {'format_id': 'video'},
                        'downloaded_bytes': 1000, 'total_bytes': 1000})
        status = tracker.update({'status': 'downloading', 'info_dict': {'format_id': 'audio'},
                                 'downloaded_bytes': 100, 'total_bytes': 200, 'speed': 100})
        self.assertEqual(status['downloaded_bytes'], 1100)
        self.assertEqual(status['eta'], 1)
        self.assertEqual(status['track'], 2)
        self.assertIn('~00:01 remaining', display(status)[1])

    def test_unknown_sizes_and_speed_do_not_invent_an_eta(self):
        tracker = DownloadProgress([{'format_id': 'video'}, {'format_id': 'audio'}])
        status = tracker.update({'status': 'downloading', 'downloaded_bytes': 100,
                                 'info_dict': {'format_id': 'video'}})
        self.assertIsNone(status['eta'])
        message = display(status)[1]
        self.assertIn('size unknown', message)
        self.assertIn('Estimating', message)

    def test_download_is_not_shown_as_complete_before_merging(self):
        tracker = DownloadProgress([{'format_id': 'file', 'filesize': 100}])
        status = tracker.update({'status': 'finished', 'downloaded_bytes': 100,
                                 'info_dict': {'format_id': 'file'}})
        self.assertEqual(display(status)[0], 99)
        self.assertIn('Combining video and audio', display({'stage': 'merging'})[1])
        self.assertEqual(display({'stage': 'ready'})[0], 100)
