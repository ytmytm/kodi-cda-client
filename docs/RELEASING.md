# Publishing and releasing

## Publish the repository for the first time

The source tree contains the add-on, tests and build tooling. Private notes,
local Kodi data, cookies, SSH material, the virtual environment and build outputs
are excluded by `.gitignore`. Translation `.mo` files are generated from `.po`
sources during the build.

Create an empty GitHub repository, without an additional README or license.
From the local repository, review the staged files, commit and add your remote:

```sh
git diff --cached --stat
git commit -m "Prepare CDA Client for its first public release"
git remote add origin https://github.com/OWNER/REPOSITORY.git
git push -u origin main
```

Replace `OWNER/REPOSITORY` with the intended GitHub destination. If files are not
yet staged, add the public source files first and review `git status` before
committing. Do not force-add ignored local data.

GitHub Actions uses the repository's built-in `GITHUB_TOKEN`; no personal access
token or additional repository secret is required. Repository/organization
policy must allow Actions and release creation with `contents: write`.

## CI behavior

- Branch pushes and pull requests run offline tests on Python 3.10, 3.11 and 3.13
  with FFmpeg on Ubuntu. They then build and validate the installable ZIP.
- The workflow's **installable-addon** artifact contains the ZIP and its checksum.
  It is a CI download, not a published GitHub Release.
- **Run workflow** creates a tested build artifact without publishing a release.
- A pushed `v*` tag also publishes a GitHub Release, but only if it matches the
  version in `plugin.video.cda.client/addon.xml` and all tests/build checks pass.

Workflow actions are pinned to full commit SHAs. Dependabot proposes weekly
updates for Actions and the pinned yt-dlp Python dependency.

## Create a release

1. Update `addon.xml` to the intended `MAJOR.MINOR.PATCH` version.
2. Add the user-visible changes to `CHANGELOG.md` and update relevant docs.
3. Run the tests and package checks locally:

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements-dev.txt
   .venv/bin/python -m unittest discover -s tests -v
   .venv/bin/python scripts/build.py --tag v0.4.0
   .venv/bin/python scripts/check_package.py dist/plugin.video.cda.client-0.4.0.zip --tag v0.4.0
   ```

   Substitute the new version in the last two commands. Local HLS integration
   tests need FFmpeg with the `libx264` and AAC encoders.
4. Commit the release changes, push them and confirm the branch workflow passes.
5. Create and push a matching annotated tag:

   ```sh
   git tag -a v0.4.0 -m "CDA Client 0.4.0"
   git push origin v0.4.0
   ```

The tag workflow tests the tagged commit, checks the tag/manifest version match,
builds the ZIP with bundled yt-dlp and licenses, verifies package contents, and
publishes the ZIP with a `.zip.sha256` checksum. It creates a draft internally
and publishes it only after the assets have uploaded successfully. Release notes
include installation instructions and GitHub-generated change notes.

Pushing a release tag authorizes automatic publication; no subsequent manual
approval is configured. Do not move published tags or replace published assets.
For a correction, increment the version and create a new tag.

If asset upload fails, an unpublished draft can remain. Inspect and remove that
incomplete draft before rerunning the failed workflow. Existing releases are
never silently overwritten. A tag that does not match `addon.xml` fails before
publication.

## Updating yt-dlp

Change the exact version in `requirements-dev.txt`, reinstall it in a clean
environment and run the complete test/build/package checks. Retain the upstream
license and notices. Validate representative live CDA listings and playback
separately: offline CI deliberately does not contact CDA or a Kodi device.

The ZIP uses stable timestamps and file modes; rebuilding with the same source,
Python build and dependency contents produces the same package bytes. Runtime
behavior still requires device verification, especially for new codecs or Kodi
versions.
