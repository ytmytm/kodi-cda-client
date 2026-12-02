# CDA Client for Kodi

<img src="plugin.video.cda.client/icon.png" width="128" height="128" alt="CDA Client icon">

An independent video add-on for Kodi 20 Nexus or later on Linux, using a system
Python 3.11+ executable (`python3` on PATH).
Search CDA, inspect video metadata, play videos and keep downloaded files in
a readable library layout. This project is not affiliated with CDA.

**Install:** download `plugin.video.cda.client-VERSION.zip` from this repository's
**Releases → Assets**, then choose **Add-ons → Install from zip file** in Kodi.
GitHub's automatic **Source code** archives are not installable add-on packages.

See the [installation guide](docs/INSTALL.md) for requirements, CoreELEC setup,
network storage, updates and troubleshooting. See [CHANGELOG.md](CHANGELOG.md)
for release changes and [releasing](docs/RELEASING.md) for GitHub publication.

## Screenshots

Polish interface in Kodi's Estuary skin. Click an image to view it at full resolution.

| Main menu | Browse CDA |
| --- | --- |
| [<img src="docs/screenshots/home.png" width="420" alt="CDA Client main menu in Polish">](docs/screenshots/home.png) | [<img src="docs/screenshots/browse.png" width="420" alt="Featured, latest and monthly top-rated CDA categories">](docs/screenshots/browse.png) |
| **Video list and metadata** | **Storage settings** |
| [<img src="docs/screenshots/featured.png" width="420" alt="CDA video list with a thumbnail, description and durations">](docs/screenshots/featured.png) | [<img src="docs/screenshots/settings.png" width="420" alt="Download directory, retention and mounted filesystem settings">](docs/screenshots/settings.png) |

## Features

- Search with thumbnails, durations, descriptions, Premium labels and pagination.
- Browse CDA's public featured, latest and monthly top-rated video feeds.
- Local search history with up to 50 unique recent queries and a clear action.
- Polish and English UI, following Kodi's language setting.
- Start playback from a local HLS buffer while downloading continues.
- Replay saved copies without contacting CDA, even after a user-facing rename.
- Detailed metadata extraction through yt-dlp.
- Open a CDA video URL directly.
- Download to a local directory or an operating-system-mounted network share.
- User-confirmed movie and episode naming, with NFO sidecars.
- Browse saved videos from the add-on menu.

Account login and Premium authentication are intentionally unsupported.
Premium results are labelled, but their availability depends on what CDA exposes
without authentication. HTML search can change independently of this add-on.
Selecting **Play** starts one FFmpeg producer which saves audio/video as local
HLS segments. After about six seconds of media are buffered, Kodi's InputStream
Adaptive starts playback through a loopback-only HTTP relay. Downloading
continues in the background. The same segments are remuxed into a saved MP4
without downloading the media again or re-encoding it. Subsequent plays use
that MP4 directly, without contacting CDA.

A cancellable dialog shows preparation and initial buffer progress. While the
video plays, background progress shows downloaded size, percentage and estimated
download time remaining. Estimates can change with connection speed; metadata
lookup and final MP4 assembly do not have a predictable ETA. Seeking is limited
to the currently downloaded buffer, whose available duration grows during the
download. If downloading falls behind playback, the player waits for segments.
There is no background download queue, but a retained download can finish after
the user stops watching.

## Browsing, language and search history

**Browse CDA** offers the public video page, latest uploads and monthly top-rated
videos, with pagination. These are CDA's public feeds, not personalized account
recommendations. Results use the same playback and save actions as search.

The interface follows Kodi's language: Polish uses the Polish catalog and other
languages fall back to English. Video titles and descriptions remain as supplied
by CDA. Existing on-disk library folder names are preserved. When copying an
update into an already running Kodi, its cached settings labels and background
service translations may refresh only after Kodi's next restart; runtime menus
read the packaged gettext catalog directly.

**Search history** lists the 50 most recent unique successful search queries.
Choosing a query repeats it; repeating an existing query moves it to the top.
Empty input, cancelled searches and pagination do not add extra history entries.
Use **Clear search history** to remove the local history file. Queries live only
in the add-on profile's `search_history.json` and are excluded from release ZIPs.
The add-on does not explicitly log queries; Kodi's own diagnostic logs can
include plugin URLs. Search necessarily sends the selected query to CDA.

**Keep downloaded videos** is enabled by default. Stopping playback then allows
the download and saved MP4 to finish. When disabled, stopping playback cancels
the producer and removes its disposable buffer and any completed temporary MP4.
Previously saved videos are reused and are never deleted by this option. The
cleanup service must be running. Interrupted downloads are not treated as saved
copies; a failed HLS download is restarted on retry. **Download and keep...**
uses the original complete-file download path, including partial-file resuming
and user-confirmed library naming, regardless of this setting.

## Build from source

End users can install the release ZIP without building. Developers need Linux,
Python 3.11+ and FFmpeg with `libx264` and AAC encoders for the integration tests:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
addon_zip=$(.venv/bin/python scripts/build.py)
.venv/bin/python scripts/check_package.py "$addon_zip"
```

The build produces a ZIP and SHA-256 checksum in `dist/`. The ZIP contains only
the selected public add-on sources and runtime assets, including pinned yt-dlp
and its license. Kodi does
not need pip or a system yt-dlp installation. Optional yt-dlp dependencies are
not included. Progressive playback requires InputStream Adaptive 20.3.18 or later
and an `ffmpeg` executable
on PATH. On CoreELEC, install **FFmpeg Tools** from the CoreELEC add-on
repository; its standard add-on binary path is detected automatically.

In Kodi, allow installation from unknown sources, choose **Add-ons → Install
from zip file**, and select the generated ZIP. The add-on appears under
**Video add-ons → CDA Client**.

GitHub Actions runs tests on Python 3.11 and 3.13, validates the built ZIP,
and uploads a build artifact for branch pushes and pull requests. A pushed tag
matching `addon.xml` (for example `v0.4.1`) additionally publishes a GitHub Release
with the installable ZIP and checksum. See [the release guide](docs/RELEASING.md)
before pushing a version tag.

Set **Download directory** before playing or saving videos. For NFS or SMB, mount the share
in the operating system and choose its local path. Kodi-only `nfs://` and
`smb://` sources are not writable download destinations for yt-dlp.
In Advanced settings, enable **Require download directory to be a mounted filesystem** when choosing
the mountpoint itself. This prevents downloads falling back to the local disk
if the share is unmounted. It does not detect a disconnected server while the
filesystem remains mounted; NFS I/O can wait until the server returns.

## File naming and metadata

Automatic Play downloads use `Other/Original title [cda-ID].mp4` and an NFO
containing the source ID. This is a readable fallback without guessing a release
year or episode number. Existing copies are located through their NFO source
IDs, without an extra database or a request to CDA.

For confirmed movie and episode naming, use **Download and keep...** from the context menu.
Confirm the title and either the release year or season and episode numbers.
The add-on does not infer a release year from an upload date or silently treat
a filename as verified metadata.

```text
Movies/Example Film (2024)/Example Film (2024).mp4
TV Shows/Example Series/Season 01/Example Series - S01E03.mp4
Other/Example Clip [cda-123abc].mp4
```

NFO sidecars contain confirmed fields and the source identifier. They are
minimal local metadata, not a match against a movie database. Existing video
files are not overwritten. Progressive sessions use per-source locks and hidden
`.buffer/` directories; no NFO is published until the final MP4 is complete.
Segment files remain available until playback stops, then are removed. A stale
session lock is recovered on retry when its recorded worker is no longer running.
The explicit full-file download uses a `.download.lock`; if that process is
forcibly terminated, verify it has stopped before removing its stale lock.

## Development

`resources/lib/cda.py` parses search independently of Kodi. `storage.py` handles
library naming, copy lookup and storage checks; `media.py` adapts yt-dlp. `addon.py` contains
the Kodi UI; `streaming.py` implements the producer/relay and session state, and
`service.py` tracks playback, displays background progress and triggers cleanup.
Tests use synthetic HTML, temporary files and, when FFmpeg is installed, locally
generated video/audio fixtures, without network
access. Live CDA checks and Kodi integration tests are separate.

`scripts/build.py` also compiles PO translation sources into runtime GNU MO
catalogs. The same PO files provide Kodi's numeric settings labels. Tests check
Polish runtime labels, catalog coverage, format placeholders, history persistence
and the two CDA listing layouts.

yt-dlp runs in a separate system Python process with JSON-line IPC for results
and download progress. This avoids native module lifetime problems in Kodi's
embedded Python subinterpreters. Cancelling a download stops the worker and
its child processes. HLS session state and diagnostic logs are stored in the
add-on profile's `hls-jobs/` directory; signed source URLs are not written to
public documentation or normal Kodi logs. The worker implementation targets Linux.

Keep device addresses, SSH details, credentials and personal storage paths out
of public files. `.private/` is ignored and excluded from the add-on package.

For development and bug reports, see [CONTRIBUTING.md](CONTRIBUTING.md). Project
code is MIT licensed; bundled dependency attribution is documented in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

References: [Kodi plugin sources](https://kodi.wiki/view/Plugin_sources),
[Kodi Python API](https://xbmc.github.io/docs.kodi.tv/master/kodi-base/d1/d32/group__python__xbmcplugin.html),
[yt-dlp CDA extractor](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/cda.py).
