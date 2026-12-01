"""yt-dlp adapter. Network and Kodi UI concerns stay outside library naming."""

import os
import json
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from .cda import video_url
from .storage import check_storage


def options():
    return {"format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best", "noplaylist": True, "quiet": True,
            "noprogress": True,
            "no_warnings": True, "socket_timeout": 30, "retries": 3,
            "cachedir": False}


def extract(url, hook=None):
    return run_worker({"action": "extract", "url": video_url(url)}, hook)


def run_worker(request, hook=None):
    # Kodi uses Python subinterpreters; yt-dlp and its dependencies run outside
    # that shared process to avoid native extension/interpreter lifetime bugs.
    executable = sys.executable if Path(sys.executable).name.startswith("python") else shutil.which("python3")
    if not executable:
        raise ValueError("A system Python 3.11+ executable is required.")
    worker = Path(__file__).with_name("worker.py")
    process = subprocess.Popen([executable, str(worker)], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, start_new_session=True)
    result = None
    error = None
    try:
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.close()
        for line in process.stdout:
            message = json.loads(line)
            if message["event"] == "progress" and hook:
                hook(message["data"])
            elif message["event"] == "result":
                result = message["data"]
            elif message["event"] == "error":
                error = message["data"]
        if process.wait() or error:
            raise RuntimeError(error or "The yt-dlp worker exited unexpectedly.")
        if result is None:
            raise RuntimeError("The yt-dlp worker returned no result.")
        return result
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        process.stdout.close()


def write_nfo(path, kind, title, source, year="", season="", episode=""):
    root = ET.Element("episodedetails" if kind == "episode" else "movie")
    ET.SubElement(root, "title").text = title
    if kind == "movie":
        ET.SubElement(root, "year").text = str(year)
    if kind == "episode":
        ET.SubElement(root, "showtitle").text = title
        ET.SubElement(root, "season").text = str(int(season))
        ET.SubElement(root, "episode").text = str(int(episode))
    ET.SubElement(root, "uniqueid", type="cda").text = source.rsplit("/", 1)[-1]
    ET.SubElement(root, "plot").text = "Source: " + source
    temp = str(path) + ".tmp"
    ET.ElementTree(root).write(temp, encoding="utf-8", xml_declaration=True)
    os.replace(temp, path)


def download(url, stem, storage_root, metadata, hook=None, require_mount=False, ffmpeg_location=None):
    check_storage(storage_root, require_mount)
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    # A lock also prevents two Kodi invocations writing the same partial file.
    lock = Path(str(stem) + ".download.lock")
    lock.touch(exist_ok=False)
    try:
        if any(Path(str(stem) + ext).exists() for ext in (".mp4", ".mkv", ".webm")):
            raise ValueError("This destination already contains a video. Choose another name.")
        filename = run_worker({"action": "download", "url": video_url(url),
                               "stem": str(stem), "ffmpeg": ffmpeg_location}, hook)
        write_nfo(str(stem) + ".nfo", source=video_url(url), **metadata)
        return filename
    finally:
        lock.unlink()

