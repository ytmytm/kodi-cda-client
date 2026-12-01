"""System-Python worker. JSON lines on stdin/stdout are private IPC, not logs."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "resources/lib/vendor"))
sys.path.insert(0, str(ROOT))

from resources.lib.media import options
from resources.lib.progress import DownloadProgress


def emit(event, data):
    print(json.dumps({"event": event, "data": data}), flush=True)


class SilentLogger:
    def debug(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass


def main():
    try:
        from yt_dlp import YoutubeDL

        request = json.loads(sys.stdin.readline())
        opts = options()
        opts["logger"] = SilentLogger()
        emit("progress", {"stage": "preparing"})
        if request["action"] == "download":
            tracker = None

            def progress(status):
                emit("progress", tracker.update(status))

            def postprocess(status):
                if status["status"] == "started":
                    stage = "merging" if status.get("postprocessor") == "Merger" else "finalizing"
                    emit("progress", {"stage": stage})

            opts.update({"outtmpl": request["stem"].replace("%", "%%") + ".%(ext)s",
                         "overwrites": False, "continuedl": True,
                         "merge_output_format": "mp4", "progress_hooks": [progress],
                         "postprocessor_hooks": [postprocess]})
            if request.get("ffmpeg"):
                opts["ffmpeg_location"] = request["ffmpeg"]
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(request["url"], download=False)
                tracker = DownloadProgress(info.get("requested_formats") or [info])
                ydl.process_info(info)
                emit("progress", {"stage": "ready"})
                emit("result", ydl.prepare_filename(info))
        elif request["action"] == "extract":
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(request["url"], download=False)
                emit("result", ydl.sanitize_info(info))
        else:
            raise ValueError("Unknown worker action.")
    except Exception as error:
        emit("error", str(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
