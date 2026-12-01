"""Validate an installable release ZIP and its checksum without running Kodi."""

import argparse
import hashlib
import re
import stat
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ADDON_ID = "plugin.video.cda.client"
TOP_LEVEL = {"addon.xml", "addon.py", "service.py", "icon.png", "LICENSE", "THIRD_PARTY_NOTICES.md"}


def allowed(name):
    if name in TOP_LEVEL or name == "resources/settings.xml":
        return True
    if re.fullmatch(r"resources/lib/[^/]+\.py", name):
        return True
    if re.fullmatch(r"resources/language/resource\.language\.[a-z_]+/strings\.(po|mo)", name):
        return True
    return name == "resources/lib/vendor/yt-dlp-LICENSE" or name.startswith("resources/lib/vendor/yt_dlp/")


def check_package(path, tag=None):
    path = Path(path)
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate ZIP entries.")
        for info in archive.infolist():
            parts = PurePosixPath(info.filename).parts
            if not parts or parts[0] != ADDON_ID or ".." in parts or "\\" in info.filename:
                raise ValueError("Invalid archive path: " + info.filename)
            if "__pycache__" in parts or info.filename.endswith((".pyc", ".pyo")):
                raise ValueError("Bytecode must not be included.")
            if stat.S_ISLNK(info.external_attr >> 16) or not allowed("/".join(parts[1:])):
                raise ValueError("Unexpected archive entry: " + info.filename)
        required = TOP_LEVEL | {"resources/settings.xml", "resources/lib/worker.py",
                               "resources/lib/streaming_worker.py", "resources/lib/i18n.py",
                               "resources/lib/vendor/yt_dlp/__init__.py", "resources/lib/vendor/yt_dlp/version.py",
                               "resources/lib/vendor/yt-dlp-LICENSE"}
        required |= {f"resources/language/resource.language.{lang}/strings.{suffix}"
                     for lang in ("en_gb", "pl_pl") for suffix in ("po", "mo")}
        missing = {ADDON_ID + "/" + name for name in required} - set(names)
        if missing:
            raise ValueError("Missing package files: " + ", ".join(sorted(missing)))
        manifest = ET.fromstring(archive.read(ADDON_ID + "/addon.xml"))
        version = manifest.get("version")
        if manifest.get("id") != ADDON_ID or not version or path.name != f"{ADDON_ID}-{version}.zip":
            raise ValueError("ZIP filename, add-on ID and manifest version must agree.")
        if tag is not None and tag != "v" + version:
            raise ValueError("Release tag does not match the packaged version.")
        video = manifest.find("extension[@point='xbmc.python.pluginsource']")
        if video is None or video.findtext("provides") != "video":
            raise ValueError("Missing video plugin registration.")
        for extension in manifest.findall("extension"):
            if extension.get("library") and ADDON_ID + "/" + extension.get("library") not in names:
                raise ValueError("Missing registered entry point.")
        icon = manifest.findtext("extension[@point='xbmc.addon.metadata']/assets/icon")
        if not icon or not archive.read(ADDON_ID + "/" + icon).startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Missing PNG icon.")
        ET.fromstring(archive.read(ADDON_ID + "/resources/settings.xml"))
        for name in names:
            if name.endswith(".py") and "/vendor/" not in name:
                compile(archive.read(name), name, "exec")
    checksum = path.with_suffix(".zip.sha256").read_text(encoding="utf-8")
    expected = hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name + "\n"
    if checksum != expected:
        raise ValueError("Release checksum does not match the archive.")
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--tag")
    args = parser.parse_args()
    print("Validated version " + check_package(args.archive, args.tag))
