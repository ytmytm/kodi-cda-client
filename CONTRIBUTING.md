# Contributing

Use English for code comments, documentation and issue descriptions. The UI has
English and Polish translation catalogs. Keep changes focused on the reported
problem and avoid committing device-specific configuration.

## Development setup

Use Linux with Python 3.11 or later and FFmpeg with `libx264` and AAC encoders:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/build.py
.venv/bin/python scripts/check_package.py dist/plugin.video.cda.client-0.4.1.zip
```

Use the version from `addon.xml` in the last command. CI runs the same test and
package checks. Integration tests generate their own small media fixtures and
use temporary storage; they do not contact CDA or a Kodi installation. Run live
service checks separately from the offline suite.

## Changes and tests

- Add a regression test when fixing search parsing, file naming, history or
  download lifecycle behavior.
- Preserve source identifiers and existing saved files. Never infer a release
  year from an upload date.
- Keep Kodi modules out of the system-Python media workers. Kodi subinterpreters
  and third-party native modules have different lifetime constraints.
- Add UI text to both `.po` catalogs and preserve named format placeholders.
  The build compiles `.mo` files; do not edit or commit generated catalogs.
- Keep credentials, cookies, personal storage paths, search history and session
  logs outside the repository. `.private/` is for local notes and experiments.
- On a shared Kodi device, integration checks must control only their own jobs
  and playback. Do not temporarily override global settings or stop unrelated
  sessions to make a test pass.

See [installation](docs/INSTALL.md) for device setup and
[releasing](docs/RELEASING.md) for version/tag and publication rules.

## Bug reports

Include add-on version, Kodi version, Linux distribution, reproduction steps and
expected versus actual behavior. For parser failures, a small sanitized HTML
fixture is more useful than an entire page dump. Remove credentials, cookies,
signed media URLs, personal queries and private network/storage details from
shared diagnostics.
