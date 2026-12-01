"""Track local-buffer playback, show download progress and clean up on stop."""

import sys
from pathlib import Path

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon("plugin.video.cda.client")
sys.path.insert(0, xbmcvfs.translatePath(ADDON.getAddonInfo("path")))
from resources.lib import storage, streaming
from resources.lib.progress import size
from resources.lib.i18n import tr

JOBS = Path(xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))) / "hls-jobs"


class CleanupPlayer(xbmc.Player):
    def __init__(self):
        super().__init__()
        self.temporary = None
        self.job = None

    def onAVStarted(self):
        self.cleanup()
        filename = self.getPlayingFile()
        for state_file in JOBS.glob("*/state.json"):
            state = streaming.read_state(state_file.parent)
            if state.get("url") == filename and not state.get("closed"):
                self.job = state_file.parent
                (self.job / "stop").unlink(missing_ok=True)
                (self.job / "playing").touch()
                return
        root = xbmcvfs.translatePath(ADDON.getSetting("download_dir"))
        if not root:
            return
        if "://" not in filename and Path(filename).resolve().is_relative_to(Path(root).resolve() / ".temporary"):
            self.temporary = root, filename

    def cleanup(self):
        if self.job:
            streaming.stop(self.job)
            self.job = None
        temporary = self.temporary
        self.temporary = None
        if temporary:
            try:
                storage.remove_temporary(*temporary)
            except OSError:
                xbmc.log("CDA Client: temporary video cleanup failed", xbmc.LOGWARNING)

    def onPlayBackStopped(self):
        self.cleanup()

    def onPlayBackEnded(self):
        self.cleanup()

    def onPlayBackError(self):
        self.cleanup()


if __name__ == "__main__":
    player = CleanupPlayer()
    monitor = xbmc.Monitor()
    # Release relays left behind by a Kodi restart, without interrupting an
    # already playing matching relay when only this service was restarted.
    current = player.getPlayingFile() if player.isPlaying() else ""
    for path in JOBS.glob("*/state.json"):
        state = streaming.read_state(path.parent)
        if not state.get("closed") and state.get("url") != current:
            streaming.stop(path.parent)
    if current:
        player.onAVStarted()
    background = None
    try:
        while not monitor.waitForAbort(1):
            active = []
            for path in JOBS.glob("*/state.json"):
                state = streaming.read_state(path.parent)
                if not state.get("closed") and (path.parent / "pid").exists() and not streaming.alive(path.parent):
                    state = streaming.read_state(path.parent)
                    if not state.get("closed"):
                        state.update(phase="error", closed=True, error="The video downloader stopped unexpectedly.")
                        streaming.write_state(path.parent, state)
                if state.get("ready") and state.get("phase") == "error" and not (path.parent / "notified").exists():
                    xbmcgui.Dialog().notification("CDA Client", tr("Download failed. Play the video again to retry."), xbmcgui.NOTIFICATION_ERROR)
                    (path.parent / "notified").touch()
                if state.get("closed"):
                    streaming.reap(path.parent)
                    continue
                if state.get("ready") and state.get("phase") in ("downloading", "merging"):
                    active.append(state)
            if active:
                state = active[-1]
                if background is None:
                    background = xbmcgui.DialogProgressBG()
                    background.create("CDA Client", tr("Downloading local copy..."))
                eta = state.get("eta")
                remaining = tr("~{minutes:02d}:{seconds:02d} remaining").format(minutes=int(eta) // 60, seconds=int(eta) % 60) if eta is not None else tr("Estimating time remaining...")
                message = tr("Finishing the saved MP4...") if state["phase"] == "merging" else (
                    f"{size(state.get('downloaded_bytes', 0))} | {remaining}"
                )
                background.update(state.get("percent", 0), "CDA: " + state.get("title", tr("CDA video")), message)
            elif background is not None:
                background.close()
                background = None
    finally:
        if background is not None:
            background.close()
        player.cleanup()
        for path in JOBS.glob("*/state.json"):
            if not streaming.read_state(path.parent).get("closed"):
                streaming.stop(path.parent)
