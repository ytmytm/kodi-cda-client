# Installation

## Requirements

- Kodi 20 Nexus or later on Linux. CoreELEC 20.5 Nexus has been tested.
- System Python 3.11 or later, available as `python3` on PATH.
- InputStream Adaptive 20.3.18 or later, installed and enabled in Kodi.
- An FFmpeg executable. On CoreELEC, install **FFmpeg Tools** from the CoreELEC
  add-on repository; CDA Client detects its standard add-on location.
- A writable download directory and enough space for both the playback buffer
  and the final MP4 while the archive is being assembled.

Windows, Android and other non-Linux platforms are not currently supported.
Account login and CDA Premium authentication are intentionally unsupported.

## Install a release ZIP

1. Open this GitHub repository's **Releases** tab and select the latest release.
2. Under **Assets**, download `plugin.video.cda.client-VERSION.zip`.
   Do not select **Source code (zip)** or **Source code (tar.gz)**: those do not
   include the bundled runtime dependency or generated translation catalogs.
3. Copy the ZIP to a location Kodi can access, such as a USB drive or a share.
4. In Kodi, open **Settings → System → Add-ons** and enable **Unknown sources**
   if it is not already enabled.
5. Open **Add-ons → Install from zip file**, navigate to the downloaded ZIP,
   and select it. Allow Kodi to install the declared dependency if prompted.
6. Install **FFmpeg Tools** separately if using CoreELEC, or ensure `ffmpeg`
   is on PATH on another Linux system.
7. Open **Video add-ons → CDA Client → Settings** and select a **Download
   directory**. **Keep downloaded videos** is enabled by default.

yt-dlp is included in the add-on ZIP. Do not install pip packages into CoreELEC's
system Python to use this add-on.

Optionally verify the release checksum on Linux before installation. Download
the matching `.zip.sha256` file into the same directory, then run:

```sh
sha256sum --check plugin.video.cda.client-VERSION.zip.sha256
```

Replace `VERSION` with the release's version number.

## Network storage

Mount an NFS or SMB share in the operating system first, then select its local
mountpoint in the add-on settings. A source configured only inside Kodi as
`nfs://...` or `smb://...` is not a writable destination for the downloader.

When selecting the mountpoint itself, enable **Require download directory to
be a mounted filesystem** in the add-on's **Advanced** settings. This prevents
an unavailable mount from silently falling back to the device's system disk.
The add-on does not configure network mounts or store network credentials.

## First use

- **Search CDA** searches by title or phrase.
- **Browse CDA** opens featured videos, latest uploads or monthly top-rated
  videos, with pagination.
- **Search history** repeats or clears recent searches in the current Kodi profile.
- **Play** buffers locally before starting and continues downloading in the
  background. Seeking is limited to the currently available buffer.
- **Keep downloaded videos** allows saving to finish even after **Stop**.
  Turning it off cancels the disposable download on stop. Previously retained
  copies are preserved.
- **Download and keep...** in a result's context menu supports confirmed movie
  and episode filenames without prompting during ordinary playback.

Kodi's Polish language setting selects the Polish interface automatically.
The fallback language is English. Uploaded titles and descriptions are not
translated. See the [README](../README.md) for storage layout and limitations.

## Updating

Download a newer installable ZIP from **Releases** and install it using the same
menu. Use an idle Kodi instance, with playback and downloads finished. Restart
Kodi after the update to reload its background service and cached settings
translations. The update preserves the add-on profile and downloaded videos.

GitHub releases are manual ZIP updates, not a Kodi add-on repository; Kodi does
not automatically discover these updates.

## Troubleshooting

- **Add-on not visible:** confirm you installed the release asset rather than
  GitHub's source archive, and look under **Video add-ons**.
- **Missing Python or FFmpeg:** check the requirements above. Installing the
  ZIP does not install system executables.
- **Empty settings or old translations after updating:** restart Kodi when it
  is idle, then reopen the add-on settings.
- **Storage unavailable:** verify the chosen directory exists, is writable and
  that any required network filesystem is mounted.
- **CDA results or playback fail:** CDA's public HTML and media URLs can change.
  Include your add-on and Kodi versions when reporting a reproducible problem.
