# Agent goal

Produce a reusable Linux x86-64 CEF SDK for the FF1 feral-display player. Run expensive builds only on request, on the Apple Silicon build Mac. Read README.md and config/cef.env before changing the recipe.

- Resolve a CEF release branch compatible with current stable Chromium when asked to update. Record the exact CEF commit and its Chromium compatibility tag. Keep depot_tools and Chromium dependencies at the revisions selected by upstream.
- Check the binary cache first. Preserve the source volume across retries. Budget an overnight run with two compiler jobs, four guest CPUs and 12 GiB guest RAM. Check free disk, swap and competing workloads before starting the VM.
- Keep hostnames, LAN addresses, credentials, logs and local machine setup out of Git. All commands run locally on the build Mac.
- Report what was verified. A completed SDK still needs a feral-display integration build and playback checks on FF1. Keep public artifact publication and OS pin changes explicit operator actions.

## FF1 CEF versions

- Name each FF1 update `<base CEF version>-<YYYYMMDD>`. Use the calendar date the FF1 code change was applied, in the project maintainer's time zone. A later rebuild or upload keeps that date. For example, the December 22, 2026 update to CEF 158.0.7 is `158.0.7-20261222`.
- Tag the source `cef-<FF1 version>` and publish the Linux SDK as `cef_binary_<FF1 version>_linux64_minimal.tar.xz`. Keep the upstream CEF commit, Chromium version and embedded version strings intact. Record the FF1 version separately in the consuming manifest.
- Verify the packaged library and patch manifest against the build inputs. Publish test builds as prereleases marked "Under testing". Do not replace a published asset or move an existing tag. A development pin must reference the exact asset and its SHA-256.
