"""Local HLS producer and relay, running in a system Python process."""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from . import media, storage


def read_state(job):
    try:
        return json.loads((Path(job) / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def write_state(job, state):
    temp = Path(job) / "state.tmp"
    temp.write_text(json.dumps(state))
    os.replace(temp, Path(job) / "state.json")


def stop(job):
    (Path(job) / "stop").touch()


def alive(job):
    try:
        pid = int((Path(job) / "pid").read_text())
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        return str(Path(job)).encode() in command and any(b"streaming_worker.py" in arg for arg in command)
    except (OSError, ValueError):
        return False


def reap(job):
    """Kodi remains the OS parent even after the plugin invocation exits."""
    job = Path(job)
    if (job / "reaped").exists():
        return
    try:
        pid = int((job / "pid").read_text())
        finished, _ = os.waitpid(pid, os.WNOHANG)
        if not finished:
            return
    except (ChildProcessError, OSError, ValueError):
        pass
    (job / "reaped").touch()


def launch(jobs, url, root, keep, ffmpeg, require_mount=False):
    storage.check_storage(root, require_mount)
    jobs = Path(jobs)
    jobs.mkdir(parents=True, exist_ok=True)
    for job in jobs.iterdir():
        try:
            previous = json.loads((job / "request.json").read_text())
        except (OSError, ValueError):
            continue
        if previous["url"] != url or previous["root"] != root:
            continue
        state = read_state(job)
        if alive(job) and not state.get("closed") and state.get("phase") != "error":
            if previous["keep"] != keep:
                raise ValueError("A download of this video is already running with different storage settings.")
            (job / "stop").unlink(missing_ok=True)
            return job
        if not alive(job):
            lock = Path(root) / ".buffer" / (url.rsplit("/", 1)[-1] + ".lock")
            if lock.exists() and lock.read_text() == job.name:
                lock.unlink()
                shutil.rmtree(Path(root) / ".buffer" / job.name, ignore_errors=True)
    job = jobs / uuid4().hex
    job.mkdir()
    request = dict(url=url, root=root, keep=keep, ffmpeg=ffmpeg, require_mount=require_mount)
    (job / "request.json").write_text(json.dumps(request))
    executable = sys.executable if Path(sys.executable).name.startswith("python") else shutil.which("python3")
    if not executable:
        raise ValueError("A system Python 3.10+ executable is required.")
    with (job / "worker.log").open("wb") as log:
        process = subprocess.Popen([executable, str(Path(__file__).with_name("streaming_worker.py")), str(job)],
                                   stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
    (job / "pid").write_text(str(process.pid))
    return job


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0


def terminate(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def playlist_duration(path):
    try:
        text = path.read_text()
    except OSError:
        return 0
    return sum(float(value) for value in re.findall(r"#EXTINF:([\d.]+)", text))


def buffer_progress(path, sizes):
    try:
        text = path.read_text()
    except OSError:
        return 0, 0
    # Completed segments never change. Avoid re-statting thousands of files on
    # a network share every time the progress indicator refreshes.
    for name in re.findall(r"^(part-\d{6}\.ts)$", text, re.M):
        if name not in sizes:
            sizes[name] = (path.parent / name).stat().st_size
    seconds = sum(float(value) for value in re.findall(r"#EXTINF:([\d.]+)", text))
    return seconds, sum(sizes.values())


def handler(folder, token):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(folder), **kwargs)

        def log_message(self, *args):
            pass

        def do_GET(self):
            prefix = "/" + token + "/"
            name = self.path[len(prefix):] if self.path.startswith(prefix) else ""
            if not re.fullmatch(r"stream\.m3u8|part-\d{6}\.ts", name):
                self.send_error(404)
                return
            self.path = "/" + name
            super().do_GET()

        def do_HEAD(self):
            self.send_error(405)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    return Handler


def producer_args(ffmpeg, info, folder):
    headers = "".join(f"{key}: {value}\r\n" for key, value in info.get("http_headers", {}).items())
    formats = info.get("requested_formats") or [info]
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats", "-y"]
    for entry in formats:
        if entry["url"].startswith(("http://", "https://")):
            args += ["-rw_timeout", "30000000", "-headers", headers]
        args += ["-i", entry["url"]]
    if len(formats) == 2:
        args += ["-map", "0:v:0", "-map", "1:a:0"]
    else:
        args += ["-map", "0:v:0", "-map", "0:a:0?"]
    return args + ["-c", "copy", "-f", "hls", "-hls_time", "2", "-hls_list_size", "0",
                   "-hls_playlist_type", "event", "-hls_segment_filename",
                   str(folder / "part-%06d.ts"), "-progress", "pipe:1", str(folder / "stream.m3u8")]


def run(job):
    job = Path(job)
    request = json.loads((job / "request.json").read_text())
    root = storage.check_storage(request["root"], request["require_mount"])
    url = request["url"]
    video_id = url.rsplit("/", 1)[-1]
    buffer_root = Path(root) / ".buffer"
    buffer_root.mkdir(exist_ok=True)
    lock = buffer_root / (video_id + ".lock")
    folder = buffer_root / job.name
    state = {"phase": "preparing", "ready": False, "percent": 0, "pid": os.getpid(),
             "title": "CDA Client", "keep": request["keep"], "buffer_seconds": 0}
    server = None
    process = None
    archive = None
    complete = False
    published = False
    locked = False
    started = time.monotonic()
    metrics = {}
    try:
        with lock.open("x") as output:
            output.write(job.name)
        locked = True
        folder.mkdir()
        write_state(job, state)
        info = media.extract(url)
        if (job / "cancel").exists():
            return
        state["title"] = info.get("title") or video_id
        duration = info.get("duration") or 0
        target_root = Path(root) if request["keep"] else Path(root) / ".temporary"
        stem = storage.destination(target_root, "other", state["title"], video_id=video_id)
        archive = Path(str(stem) + ".mp4")
        if archive.exists():
            raise ValueError("An existing video without matching source metadata occupies this name.")
        playlist = folder / "stream.m3u8"
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(folder, job.name))
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        state["url"] = f"http://127.0.0.1:{server.server_port}/{job.name}/stream.m3u8"
        with (job / "ffmpeg.log").open("wb") as log:
            process = subprocess.Popen(producer_args(request["ffmpeg"], info, folder),
                                       stdout=subprocess.PIPE, stderr=log, text=True)

            def progress():
                for line in process.stdout:
                    key, _, value = line.strip().partition("=")
                    metrics[key] = value

            reader = threading.Thread(target=progress, daemon=True)
            reader.start()
            state["phase"] = "downloading"
            ready_since = None
            segment_sizes = {}
            while process.poll() is None:
                if (job / "cancel").exists() or ((job / "stop").exists() and not request["keep"]):
                    return
                if time.monotonic() - started > 120 and not state["ready"]:
                    raise TimeoutError("Could not prepare the initial video buffer within two minutes.")
                buffered, saved_bytes = buffer_progress(playlist, segment_sizes)
                state["buffer_seconds"] = buffered
                if buffered >= 6 and not state["ready"]:
                    state["ready"] = True
                    ready_since = time.monotonic()
                if ready_since and time.monotonic() - ready_since > 120 and not (job / "playing").exists():
                    stop(job)
                    if not request["keep"]:
                        return
                seconds = number(metrics.get("out_time_us")) / 1e6
                speed = number(metrics.get("speed", "").rstrip("x"))
                state.update(percent=max(0, min(99, int(100 * seconds / duration))) if duration else 0,
                             downloaded_bytes=saved_bytes,
                             eta=int(max(0, duration - seconds) / speed) if speed > 0 and duration else None)
                write_state(job, state)
                time.sleep(.25)
            reader.join(timeout=2)
            process.stdout.close()
            if process.returncode:
                raise RuntimeError("CDA download failed. Try playing the video again.")
            if playlist_duration(playlist) <= 0 or "#EXT-X-ENDLIST" not in playlist.read_text():
                raise RuntimeError("The local video buffer is incomplete.")
            if duration and playlist_duration(playlist) + 3 < duration:
                raise RuntimeError("CDA stopped sending data before the video finished. Play again to retry.")
            state.update(ready=True, phase="merging", buffer_seconds=playlist_duration(playlist))
            write_state(job, state)
            stem.parent.mkdir(parents=True, exist_ok=True)
            partial = folder / "archive.mp4"
            process = subprocess.Popen([request["ffmpeg"], "-v", "error", "-y", "-i", str(playlist),
                                        "-c", "copy", "-movflags", "+faststart", str(partial)],
                                       stdout=subprocess.DEVNULL, stderr=log)
            while process.poll() is None:
                if (job / "cancel").exists() or ((job / "stop").exists() and not request["keep"]):
                    return
                time.sleep(.25)
            if process.returncode or not partial.is_file() or partial.stat().st_size == 0:
                raise RuntimeError("Could not finish saving the local MP4.")
            # Atomic publication without replacing a file created by another
            # download while this session was still receiving its media.
            os.link(partial, archive)
            published = True
            partial.unlink()
            media.write_nfo(str(stem) + ".nfo", "other", state["title"], url)
            complete = True
            state.update(phase="complete", percent=100, archive=str(archive))
            write_state(job, state)
            # Keep the segment relay alive until this playback has actually stopped.
            deadline = time.monotonic() + 120
            while not (job / "stop").exists():
                if (job / "cancel").exists():
                    break
                if not (job / "playing").exists() and time.monotonic() > deadline:
                    break
                time.sleep(.5)
    except Exception as error:
        terminate(process)
        state.update(phase="error", error=str(error))
        write_state(job, state)
        # A failed producer must not leave the player waiting for segments forever.
        playlist = folder / "stream.m3u8"
        if playlist.exists() and "#EXT-X-ENDLIST" not in playlist.read_text():
            with playlist.open("a") as output:
                output.write("\n#EXT-X-ENDLIST\n")
        deadline = time.monotonic() + 120
        while state["ready"] and not (job / "stop").exists() and time.monotonic() < deadline:
            time.sleep(.5)
    finally:
        terminate(process)
        if process and process.stdout and not process.stdout.closed:
            process.stdout.close()
        if server:
            server.shutdown()
            server.server_close()
        if locked:
            lock.unlink(missing_ok=True)
            shutil.rmtree(folder, ignore_errors=True)
        if complete and not request["keep"]:
            storage.remove_temporary(root, archive)
        elif published and not request["keep"]:
            archive.unlink(missing_ok=True)
        state["closed"] = True
        if state["phase"] != "error":
            state["phase"] = "closed"
        write_state(job, state)
