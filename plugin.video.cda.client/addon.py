"""Kodi video plugin entry point."""

import os
import shutil
import sys
import traceback
import time
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
ROOT = xbmcvfs.translatePath(ADDON.getAddonInfo("path"))
sys.path.insert(0, os.path.join(ROOT, "resources", "lib", "vendor"))
sys.path.insert(0, ROOT)

from resources.lib import cda, history, media, storage, streaming
from resources.lib.progress import display as display_progress
from resources.lib.i18n import tr

BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
DIALOG = xbmcgui.Dialog()


def route(action, **params):
    return BASE + "?" + urlencode(dict(params, action=action))


def add_folder(title, action, **params):
    xbmcplugin.addDirectoryItem(HANDLE, route(action, **params), xbmcgui.ListItem(label=title), True)


def finish():
    xbmcplugin.endOfDirectory(HANDLE)


def profile():
    return xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))


def show_search(query="", page="1"):
    if not query:
        query = DIALOG.input(tr("Search CDA"))
    if not query.strip():
        finish()
        return
    items, has_next = cda.search(query, int(page))
    if int(page) == 1:
        try:
            history.record(profile(), query)
        except OSError:
            DIALOG.notification("CDA Client", tr("Could not save search history."))
    show_videos(items)
    if has_next:
        add_folder(tr("Next page"), "search", query=query, page=str(int(page) + 1))
    xbmcplugin.setPluginCategory(HANDLE, "CDA: " + query)
    finish()


def show_videos(items):
    xbmcplugin.setContent(HANDLE, "videos")
    for video in items:
        label = video["title"] + (" [Premium]" if video["premium"] else "")
        item = xbmcgui.ListItem(label=label)
        tag = item.getVideoInfoTag()
        tag.setTitle(video["title"])
        tag.setPlot(video["description"])
        tag.setDuration(video["duration"])
        item.setArt({"thumb": video["thumbnail"]})
        item.setProperty("IsPlayable", "true")
        params = {"url": video["url"]}
        item.addContextMenuItems([
            (tr("Video details"), "RunPlugin(" + route("details", **params) + ")"),
            (tr("Download and keep..."), "RunPlugin(" + route("download", **params) + ")"),
        ])
        xbmcplugin.addDirectoryItem(HANDLE, route("play", **params), item, False)
    if not items:
        DIALOG.notification("CDA Client", tr("No videos found."))


FEEDS = {"featured": "Featured videos", "latest": "Latest videos", "top": "Top rated this month"}


def show_browse(feed="", page="1"):
    if not feed:
        for key, title in FEEDS.items():
            add_folder(tr(title), "browse", feed=key)
    else:
        items, more = cda.browse(feed, int(page))
        show_videos(items)
        xbmcplugin.setPluginCategory(HANDLE, tr(FEEDS[feed]))
        if more:
            add_folder(tr("Next page"), "browse", feed=feed, page=str(int(page) + 1))
    finish()


def show_history():
    xbmcplugin.setPluginCategory(HANDLE, tr("Search history"))
    entries = history.load(profile())
    for query in entries:
        add_folder(query, "search", query=query)
    if entries:
        add_folder(tr("Clear search history"), "clear_history")
    else:
        DIALOG.notification("CDA Client", tr("No search history yet."))
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def show_details(url):
    info = media.extract(url)
    lines = [info.get("title", ""), "", info.get("description") or "",
             "", tr("Uploader: {value}").format(value=info.get("uploader") or tr("Unknown")),
             tr("Duration: {value} seconds").format(value=info.get("duration") or tr("Unknown")),
             tr("Upload date: {value}").format(value=info.get("upload_date") or tr("Unknown")),
             "", tr("Upload dates are not release dates.")]
    DIALOG.textviewer(tr("CDA video details"), "\n".join(lines))


def ffmpeg_path():
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        candidate = xbmcvfs.translatePath("special://home/addons/tools.ffmpeg-tools/bin/ffmpeg")
        if os.path.isfile(candidate):
            ffmpeg = candidate
    if not ffmpeg:
        raise ValueError(tr("Install FFmpeg Tools from your system's add-on repository before downloading."))
    return ffmpeg


def play_video(url):
    root = xbmcvfs.translatePath(ADDON.getSetting("download_dir"))
    if not root:
        ADDON.openSettings()
        root = xbmcvfs.translatePath(ADDON.getSetting("download_dir"))
    require_mount = ADDON.getSettingBool("require_mount")
    keep = ADDON.getSettingBool("keep_downloads")
    storage.check_storage(root, require_mount)
    existing = storage.find_saved(root, cda.video_url(url).rsplit("/", 1)[-1], include_temporary=not keep)
    if existing:
        path, title, _ = existing
    else:
        ffmpeg = ffmpeg_path()
        jobs = os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo("profile")), "hls-jobs")
        job = streaming.launch(jobs, cda.video_url(url), root, keep, ffmpeg, require_mount)
        progress = xbmcgui.DialogProgress()
        progress.create("CDA Client", tr("Preparing local playback buffer..."))
        monitor = xbmc.Monitor()
        started = time.monotonic()
        try:
            while True:
                if progress.iscanceled() or monitor.abortRequested():
                    (job / "cancel").touch()
                    raise RuntimeError(tr("Playback preparation cancelled."))
                state = streaming.read_state(job)
                if state.get("phase") == "error":
                    raise RuntimeError(state.get("error", tr("Could not download the video.")))
                if state.get("ready") and not state.get("closed"):
                    break
                elapsed = time.monotonic() - started
                if elapsed > 180 or (elapsed > 5 and not streaming.alive(job)):
                    (job / "cancel").touch()
                    raise RuntimeError(tr("The video downloader did not prepare a playback buffer."))
                buffered = state.get("buffer_seconds", 0)
                message = tr("Reading video information...") if state.get("phase", "preparing") == "preparing" else (
                    tr("Buffering: {seconds:.1f} / 6 seconds ready\nPlayback will start automatically; downloading continues in the background.").format(seconds=buffered)
                )
                progress.update(min(99, int(100 * buffered / 6)), message)
                monitor.waitForAbort(.25)
        finally:
            progress.close()
        item = xbmcgui.ListItem(path=state["url"])
        item.setMimeType("application/vnd.apple.mpegurl")
        item.setContentLookup(False)
        item.setProperty("inputstream", "inputstream.adaptive")
        if int(xbmc.getInfoLabel("System.BuildVersion").split(".")[0]) <= 20:
            item.setProperty("inputstream.adaptive.manifest_type", "hls")
        item.setProperty("inputstream.adaptive.play_timeshift_buffer", "true")
        item.setProperty("inputstream.adaptive.live_delay", "2")
        item.getVideoInfoTag().setTitle(state.get("title", tr("CDA video")))
        xbmcplugin.setResolvedUrl(HANDLE, True, item)
        return
    item = xbmcgui.ListItem(path=str(path))
    item.getVideoInfoTag().setTitle(title)
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


def download_video(url):
    root = xbmcvfs.translatePath(ADDON.getSetting("download_dir"))
    if not root:
        ADDON.openSettings()
        return
    require_mount = ADDON.getSettingBool("require_mount")
    storage.check_storage(root, require_mount)
    ffmpeg = ffmpeg_path()
    info = media.extract(url)
    choice = DIALOG.select(tr("Save as"), [tr("Movie (confirmed title and year)"),
                                      tr("TV episode (confirmed series, season and episode)"),
                                      tr("Other video (original title)")])
    if choice < 0:
        return
    kind = ("movie", "episode", "other")[choice]
    title = DIALOG.input(tr("Series title") if kind == "episode" else tr("Video title"),
                         defaultt=info.get("title", ""))
    if not title:
        return
    metadata = {"kind": kind, "title": title}
    if kind == "movie":
        year = DIALOG.input(tr("Confirmed release year"), type=xbmcgui.INPUT_NUMERIC)
        if not year:
            return
        metadata["year"] = year
    if kind == "episode":
        season = DIALOG.input(tr("Confirmed season number (0 for specials)"), type=xbmcgui.INPUT_NUMERIC)
        if not season:
            return
        episode = DIALOG.input(tr("Confirmed episode number"), type=xbmcgui.INPUT_NUMERIC)
        if not episode:
            return
        metadata.update(season=season, episode=episode)
    stem = storage.destination(root, video_id=str(info["id"]), **metadata)
    if not DIALOG.yesno(tr("Download and keep"), str(stem) + ".mp4"):
        return
    progress = xbmcgui.DialogProgress()
    progress.create("CDA Client", tr("Preparing download..."))

    def update(status):
        if progress.iscanceled():
            raise RuntimeError(tr("Download cancelled. Partial files are kept for resuming."))
        percent, message = display_progress(status)
        progress.update(percent, message)

    try:
        media.download(url, stem, root, metadata, update, require_mount, ffmpeg)
    finally:
        progress.close()
    DIALOG.notification("CDA Client", tr("Download complete: {title}").format(title=title))


def main():
    params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    action = params.pop("action", "home")
    try:
        if action == "home":
            add_folder(tr("Search CDA"), "search")
            add_folder(tr("Browse CDA"), "browse")
            add_folder(tr("Search history"), "history")
            add_folder(tr("Open CDA video URL"), "open")
            add_folder(tr("Saved videos"), "saved")
            add_folder(tr("Settings"), "settings")
            finish()
        elif action == "search":
            show_search(**params)
        elif action == "browse":
            show_browse(**params)
        elif action == "history":
            show_history()
        elif action == "clear_history":
            history.clear(profile())
            show_history()
        elif action == "play":
            play_video(params["url"])
        elif action == "open":
            url = DIALOG.input(tr("CDA video URL"))
            if url:
                url = cda.video_url(url)
                item = xbmcgui.ListItem(label=url)
                item.setProperty("IsPlayable", "true")
                item.addContextMenuItems([(tr("Download and keep..."), "RunPlugin(" + route("download", url=url) + ")")])
                xbmcplugin.addDirectoryItem(HANDLE, route("play", url=url), item, False)
            finish()
        elif action == "details":
            show_details(params["url"])
        elif action == "download":
            download_video(params["url"])
        elif action == "saved":
            root = xbmcvfs.translatePath(ADDON.getSetting("download_dir"))
            storage.check_storage(root, ADDON.getSettingBool("require_mount"))
            for entry in sorted(os.scandir(root), key=lambda entry: entry.name.casefold()):
                if entry.is_dir() and not entry.name.startswith("."):
                    xbmcplugin.addDirectoryItem(HANDLE, entry.path + "/", xbmcgui.ListItem(label=tr(entry.name)), True)
            finish()
        elif action == "settings":
            ADDON.openSettings()
            finish()
        else:
            raise ValueError(tr("Unknown plugin action."))
    except Exception as error:
        # Do not log stream URLs, cookies, credentials or local storage paths.
        frames = ", ".join(os.path.basename(frame.filename) + ":" + str(frame.lineno)
                           for frame in traceback.extract_tb(error.__traceback__))
        xbmc.log("CDA Client: " + type(error).__name__ + " at " + frames, xbmc.LOGERROR)
        DIALOG.ok("CDA Client", tr("Details: {error}").format(error=tr(str(error))))
        if action == "play":
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        elif action in ("home", "search", "browse", "history", "clear_history", "open", "saved", "settings"):
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


if __name__ == "__main__":
    main()
