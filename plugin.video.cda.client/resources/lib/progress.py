"""Download progress across separate audio/video files, independent of Kodi."""

import math

from .i18n import tr


class DownloadProgress:
    def __init__(self, formats):
        self.formats = formats
        self.totals = [item.get("filesize") or item.get("filesize_approx") or 0 for item in formats]
        self.downloaded = [0] * len(formats)

    def update(self, status):
        format_id = status.get("info_dict", {}).get("format_id")
        index = next((i for i, item in enumerate(self.formats) if item.get("format_id") == format_id), 0)
        total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
        if total:
            self.totals[index] = total
        self.downloaded[index] = status.get("downloaded_bytes") or 0
        if status["status"] == "finished":
            self.downloaded[index] = self.totals[index] or self.downloaded[index]
        known = all(self.totals)
        total = sum(self.totals) if known else 0
        downloaded = sum(self.downloaded)
        speed = status.get("speed") or 0
        percent = int(100 * downloaded / total) if total else int(100 * sum(
            min(1, amount / size) if size else 0 for amount, size in zip(self.downloaded, self.totals)
        ) / len(self.formats))
        return {"stage": "downloading", "percent": min(99, percent),
                "downloaded_bytes": downloaded, "total_bytes": total,
                "speed": speed, "eta": math.ceil(max(0, total - downloaded) / speed) if total and speed else None,
                "track": index + 1, "tracks": len(self.formats)}


def size(value):
    unit = "MiB"
    value = value / (1024 * 1024)
    if value >= 1024:
        value /= 1024
        unit = "GiB"
    return f"{value:.1f} {unit}"


def display(status):
    stage = status.get("stage", "preparing")
    if stage == "merging":
        return 99, tr("Combining video and audio...\nDownload complete. Preparing the local file; time remaining unknown.")
    if stage == "finalizing":
        return 99, tr("Finalizing the local file...\nTime remaining unknown.")
    if stage == "ready":
        return 100, tr("Local copy ready.")
    if stage != "downloading":
        return 0, tr("Preparing download...\nReading video information. Estimating time remaining...")
    total = status.get("total_bytes") or 0
    downloaded = size(status.get("downloaded_bytes") or 0)
    amount = downloaded + (" / ~" + size(total) if total else tr(" / size unknown"))
    speed = status.get("speed") or 0
    rate = size(speed) + "/s" if speed else tr("calculating speed...")
    eta = status.get("eta")
    remaining = tr("~{minutes:02d}:{seconds:02d} remaining").format(minutes=int(eta) // 60, seconds=int(eta) % 60) if eta is not None else tr("Estimating time remaining...")
    return status["percent"], tr("Downloading — track {track}/{tracks}\n{amount} | {rate}\n{remaining}").format(
        track=status["track"], tracks=status["tracks"], amount=amount, rate=rate, remaining=remaining)
