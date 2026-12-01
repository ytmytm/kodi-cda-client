"""Explicit, user-confirmed library naming; upload dates are not release years."""

import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET


def component(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    if not value or value in (".", ".."):
        raise ValueError("A non-empty title is required.")
    # Leave room for an extension and temporary download suffixes.
    return value[:160].rstrip(" .")


def destination(root, kind, title, year="", season="", episode="", video_id=""):
    root = Path(root)
    title = component(title)
    if kind == "movie":
        if not re.fullmatch(r"\d{4}", str(year)) or not 1888 <= int(year) <= 2100:
            raise ValueError("Enter the confirmed four-digit release year.")
        name = f"{title} ({year})"
        return root / "Movies" / name / name
    if kind == "episode":
        if not str(season).isdigit() or not str(episode).isdigit() or int(episode) < 1:
            raise ValueError("Enter a season (0 or higher) and an episode (1 or higher).")
        return root / "TV Shows" / title / f"Season {int(season):02d}" / (
            f"{title} - S{int(season):02d}E{int(episode):02d}"
        )
    if kind != "other" or not re.fullmatch(r"[0-9a-z]+", video_id):
        raise ValueError("Invalid video type or CDA video ID.")
    return root / "Other" / f"{title} [cda-{video_id}]"


def check_storage(root, require_mount=False):
    if not root or "://" in root or not os.path.isabs(root):
        raise ValueError("Select an absolute local path or a mounted network share in Settings.")
    if not os.path.isdir(root):
        raise ValueError("The download directory is unavailable.")
    if require_mount and not os.path.ismount(root):
        raise ValueError("The network filesystem is not mounted. Download stopped.")
    return root


def find_saved(root, video_id, include_temporary=False):
    root = Path(root)
    # NFO source IDs survive user-facing renames and do not require a database.
    nfos = sorted(root.rglob("*.nfo"), key=lambda path: path.relative_to(root).parts[0] == ".temporary")
    for path in nfos:
        temporary = path.relative_to(root).parts[0] == ".temporary"
        if temporary and not include_temporary:
            continue
        try:
            nfo = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            continue
        if not any(node.text == video_id for node in nfo.findall("uniqueid[@type='cda']")):
            continue
        for extension in (".mp4", ".mkv", ".webm"):
            video = path.with_suffix(extension)
            if video.is_file() and video.stat().st_size > 0 and not path.with_suffix(".download.lock").exists():
                return video, nfo.findtext("title") or video.stem, temporary
    return None


def remove_temporary(root, filename):
    """Remove only a plugin-created temporary video and its matching NFO."""
    base = Path(root).resolve() / ".temporary"
    video = Path(filename).resolve()
    if not video.is_relative_to(base) or video.suffix not in (".mp4", ".mkv", ".webm"):
        return
    if video.with_suffix(".download.lock").exists():
        return
    # Only files with our source identifier are eligible for automatic deletion.
    nfo = video.with_suffix(".nfo")
    try:
        if ET.parse(nfo).getroot().find("uniqueid[@type='cda']") is None:
            return
    except (ET.ParseError, OSError):
        return
    video.unlink(missing_ok=True)
    nfo.unlink(missing_ok=True)
