# Third-party components

CDA Client's own source code and project assets are distributed under the MIT
license in `LICENSE`.

Release ZIPs also contain the yt-dlp Python package, pinned in
`requirements-dev.txt` and obtained from its PyPI distribution. yt-dlp is a
separate project distributed under the Unlicense. The distribution's license
is included at `resources/lib/vendor/yt-dlp-LICENSE` inside the add-on.

- Project: https://github.com/yt-dlp/yt-dlp
- Distribution: https://pypi.org/project/yt-dlp/

Kodi, InputStream Adaptive, FFmpeg and Python are runtime dependencies installed
separately. Their executables are not included in this project's release ZIPs.
