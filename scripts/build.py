"""Build an installable add-on ZIP using the pinned development environment."""

import argparse
import hashlib
import importlib.metadata
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from xml.etree import ElementTree as ET
from localization import compile_po

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "plugin.video.cda.client"


def check_source(path):
    relative = path.relative_to(ADDON)
    if any(ADDON.joinpath(*relative.parts[:index]).is_symlink()
           for index in range(1, len(relative.parts) + 1)):
        raise ValueError("Add-on sources must not contain symlinks: " + str(relative))


def write_file(archive, name, data):
    info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = ZIP_DEFLATED
    archive.writestr(info, data, compresslevel=9)


def build(tag=None):
    check_source(ADDON / "addon.xml")
    manifest = ET.parse(ADDON / "addon.xml").getroot()
    version = manifest.get("version", "")
    if manifest.get("id") != ADDON.name or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected the add-on ID and a MAJOR.MINOR.PATCH version in addon.xml.")
    if tag is not None and tag != "v" + version:
        raise ValueError("Release tag must match addon.xml: v" + version)
    for path in sorted((ADDON / "resources/language").glob("*/strings.po")):
        check_source(path)
        check_source(path.with_suffix(".mo"))
        compile_po(path)
    distribution = importlib.metadata.distribution("yt-dlp")
    pin = next(line.split("==", 1)[1] for line in (ROOT / "requirements-dev.txt").read_text().splitlines()
               if line.startswith("yt-dlp=="))
    if distribution.version != pin:
        raise ValueError("Install requirements-dev.txt before building.")
    target = ROOT / "dist" / (ADDON.name + "-" + version + ".zip")
    target.parent.mkdir(exist_ok=True)
    # Explicit public source list: local cookies, profiles and experiment files
    # must not enter the installable ZIP even if placed inside the add-on tree.
    sources = [ADDON / name for name in ("addon.xml", "addon.py", "service.py", "icon.png", "resources/settings.xml")]
    sources += list((ADDON / "resources/lib").glob("*.py"))
    sources += list((ADDON / "resources/language").glob("*/strings.po"))
    sources += list((ADDON / "resources/language").glob("*/strings.mo"))
    licenses = [entry for entry in distribution.files if entry.name == "LICENSE" and "licenses" in entry.parts]
    if len(licenses) != 1:
        raise ValueError("Could not identify the yt-dlp distribution license.")
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for path in sorted(sources):
            check_source(path)
            write_file(archive, path.relative_to(ROOT).as_posix(), path.read_bytes())
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            if (ROOT / name).is_symlink():
                raise ValueError("Release notices must not be symlinks.")
            write_file(archive, ADDON.name + "/" + name, (ROOT / name).read_bytes())
        for entry in sorted(distribution.files):
            if "__pycache__" in entry.parts or entry.suffix in (".pyc", ".pyo"):
                continue
            if entry.parts[0] == "yt_dlp":
                write_file(archive, ADDON.name + "/resources/lib/vendor/" + entry.as_posix(),
                           distribution.locate_file(entry).read_bytes())
        write_file(archive, ADDON.name + "/resources/lib/vendor/yt-dlp-LICENSE",
                   distribution.locate_file(licenses[0]).read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(digest + "  " + target.name + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require this release tag to match addon.xml (e.g. v0.4.0).")
    args = parser.parse_args()
    print(build(args.tag))
