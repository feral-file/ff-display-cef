# Agent goal

Produce a reusable Linux x86-64 CEF SDK for the FF1 feral-display player. Run expensive builds only on request, on the Apple Silicon build Mac. Read README.md and config/cef.env before changing the recipe.

- Resolve a CEF release branch compatible with current stable Chromium when asked to update. Record the exact CEF commit and its Chromium compatibility tag. Keep depot_tools and Chromium dependencies at the revisions selected by upstream.
- Check the binary cache first. Preserve the source volume across retries. Budget an overnight run with two compiler jobs, four guest CPUs and 12 GiB guest RAM. Check free disk, swap and competing workloads before starting the VM.
- Keep hostnames, LAN addresses, credentials, logs and local machine setup out of Git. All commands run locally on the build Mac.
- Report what was verified. A completed SDK still needs a feral-display integration build and playback checks on FF1. Keep public artifact publication and OS pin changes explicit operator actions.
