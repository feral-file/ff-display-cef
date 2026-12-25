# ff-display-cef

Build the Chromium Embedded Framework (CEF) SDK used by **feral-display on FF1, Arch Linux x86-64**. The builder is an Apple Silicon Mac running an amd64 Ubuntu container through Colima and Rosetta. The deliverable is a minimal Linux SDK with headers, wrapper sources, runtime resources and `libcef.so`. The OS build can reuse the archive without compiling Chromium.

## FF1 configuration

[config/cef.env](config/cef.env) pins upstream CEF. The initial revision is branch 8127, commit `89004482`, paired with Chromium `158.0.8127.108`. For an update, select the release branch matching the current Chrome stable series, then read that commit’s [compatibility file](https://github.com/chromiumembedded/cef/blob/89004482e7003e635a6178275ac8c294c1512103/CHROMIUM_BUILD_COMPATIBILITY.txt). Update the three version fields together. The upstream builder selects the matching depot_tools revision.

| Setting | Why FF1 uses it |
| --- | --- |
| Linux x64 Release, official build, Chromium sysroot | Targets the FF1 userspace ABI from the Mac. The finished SDK still needs a link and launch check on the target OS. |
| `proprietary_codecs=true ffmpeg_branding=Chrome` | Supports H.264/AAC embedded in web artwork. Standalone media on FF1 follows the existing libmpv path. |
| `use_vaapi=true` | Builds Linux hardware video decode support for the FF1 GPU. Verify decoder selection on-device with 4K30 H.264 and the 4096×4096 fallback fixture. ANGLE/Vulkan selection belongs to the player's runtime configuration. |
| `symbol_level=0 chrome_pgo_phase=0` | Reduces debug data and skips profile-guided optimization. |
| `use_thin_lto=false is_cfi=false` | Reduces link-time memory demand. This trades away cross-module optimization and control-flow integrity hardening for the experiment. |

### Chromium backports

Each `patches/chromium/*.patch` is a Chromium fix that the pinned `CHROMIUM_VERSION` lacks, applied in name order to `chromium/src` after checkout and before the build (`git apply`; a patch that is already applied is skipped). The patches are part of the cache key, and every SDK lists the ones it contains, with digests, in `chromium-patches.txt`, both inside the archive and next to it. Use a backport only when CEF has not released a branch update that contains the fix. Take the upstream commit as Chromium merged it to the same milestone branch, and confirm that no CEF patch touches its files. Delete the patch once `CHROMIUM_VERSION` contains the fix. Patches are never un-applied from the source volume, so removing or editing one without changing `CEF_COMMIT` needs a fresh `ff-display-cef-work` volume.

A patched SDK keeps the upstream archive name, which still says `+chromium-<version>`. Publish it under a new release tag (for example `cef-158.0.7-p1`) so that the ffos pin's URL and SHA-256 tell it apart from the unpatched build.

## Start an overnight build on demand

Use a Mac on AC power with Docker CLI, Colima and Rosetta available. Budget four virtual CPUs, 12 GiB RAM and a 320 GiB Linux data disk. The recipe checks for 220 GiB free on a fresh source volume. Also check the Mac has room for the sparse VM disk to grow and for the final archive. An 8 GiB guest swap area provides headroom during linking. The Docker swap limit only permits using existing guest swap.

For a dedicated builder profile, run the following on the Mac. Check `colima list` first. A 16 GiB Mac can only accommodate one build VM of this size at a time.

```sh
colima start --profile cef --vm-type vz --vz-rosetta --arch aarch64 --cpu 4 --memory 12 --disk 320
colima ssh --profile cef -- free -h
df -h "$HOME"
nohup ./scripts/build > "$HOME/ff-display-cef.log" 2>&1 </dev/null &
tail -f "$HOME/ff-display-cef.log"
```

Set `CEF_DOCKER_CONTEXT` to use an existing suitably sized Colima context. Its Docker data disk must have room for the named volume. The launcher holds a macOS sleep assertion for the build, and limits Ninja to two compiler jobs. Budget the whole night or longer under emulation. Rerun the command after an interruption to reuse the checkout and compiler outputs.

## Reuse the binary in an OS build

The default binary cache is `~/Library/Caches/ff-display-cef` on the Mac. Set `CEF_CACHE` to a persistent, Colima-writable directory to retain SDKs across macOS cache cleanup. Each entry is keyed by the CEF commit and a digest of the configuration, build scripts and Chromium backports. A cache hit verifies SHA-256 and skips compilation. Successful builds place these files together:

- `cef_binary_*_linux64_minimal.tar.xz` contains the SDK.
- `args.gn` records the effective compiler settings.
- `chromium-patches.txt` lists the Chromium backports applied, with their SHA-256.
- `SHA256SUMS` covers the other three files.

For a local OS build, verify the entry with `shasum -a 256 -c SHA256SUMS` from its directory and consume the archive by its recorded digest. For shared OS builds, validate the SDK with feral-display and the FF1 playback fixtures, confirm codec redistribution coverage and notices, then attach the archive, `args.gn`, `chromium-patches.txt` and `SHA256SUMS` to a versioned GitHub Release. Pin the exact asset URL and SHA-256 in [ffos’s FF1 manifest](https://github.com/feral-file/ffos/blob/develop/components/feral-display/maintenance/cef-ff1.json). That build fetches the SDK, verifies the digest and compiles the player against it. Publication and OS adoption are separate from running the overnight job.

## Licensing

Feral File licenses its build scripts and configuration under the [Mozilla Public License 2.0](LICENSE). CEF, Chromium and their dependencies retain their upstream licenses. Keep the SDK’s `LICENSE.txt` and `CREDITS.html` with the distribution.

### Codec patent notice

This SDK enables H.264 and AAC and supports HEVC playback on compatible hardware. Feral File grants no codec patent license with this download. Depending on where and how you use or distribute the SDK, you may need separate licenses from the relevant patent holders. See [Google’s CEF build guidance](https://support.google.com/webdesigner/answer/10043691?hl=en).

## Native WebGL trial

This branch builds a test SDK from the security-patched CEF 158.0.7 source.
It enables the experimental Chromium feature `FF1BoundedWebGL` by default.
To run the unchanged WebGL path in this build, pass
`--disable-features=FF1BoundedWebGL` at Chromium startup and verify the
renderer receives the switch. Use a separate, clean source volume for builds
of this branch. The recipe does not reverse prior patches.

The patch lives in Blink's WebGL 1 implementation. It uses no injected
JavaScript, page identifiers or shader annotations. At link time it recognizes
a limited class of high-precision threshold masks and prepares a private
program. It keeps the public shader and program intact. At draw time it
checks blend, depth, stencil and framebuffer state, mirrors supported
uniforms and restores the original program and index binding after use.
Eligible indexed meshes use cached UV ranges and a fresh projection test.
Buffer writes invalidate dependent plans.

This is deliberately narrower than arbitrary WebGL. There are four cache
slots per thread, a 16 MiB static buffer budget per context, and at most
eight cached meshes per context. Unsupported shader forms, layouts or
uniforms fall back to the original draw. These limits do not cap the
artwork's own allocations. The bound and rasterization margins are
experimental. Verify visual equivalence on each target GPU before adoption.

Run `tests/run-native-webgl` on Linux with Git, pkg-config, a C++20 compiler
and libre2-dev. These tests exercise eligibility, rejection and projected
geometry. They do not validate browser state or GPU output. Compare against
the p1 library using the same host and resources, review separate pixel
captures from matched frames and check unaffected works for regressions.

### Comparing pages with an independent video clock

A held animation callback does not freeze a playing HTML video. In diagnostic
runs, take a burst of full RGB P6 captures during each held animation step.
Record the step and build for each capture. Run this comparison separately
from the performance benchmark.

```sh
python3 tests/test_video_frames.py
c++ -std=c++20 -O3 tests/compare_video_frames.cc -o /tmp/compare-video
ffmpeg -i "$VIDEO" -t 18 -vf scale=108:108 -pix_fmt rgb24 -f rawvideo clip.rgb
/tmp/compare-video clip.rgb "$LEFT" "$TOP" "$SIDE" < manifest.txt
```

Each manifest line contains an integer step, A or B, and a whitespace-free
capture path. The region is the visible square video in physical pixels.
Its side must be a multiple of 108. Supply a clip covering the capture
window, starting at the first source frame. The tool estimates a zero-based
video frame number independently for each capture using RGB RMS error.
It rejects errors above 6 channel levels and ambiguous nearest neighbors.
This identifies visual content, not a decoder timestamp.

The comparator groups by both animation step and source frame. It compares
every RGB byte at original resolution, including the video. An unmatched
capture is never counted as a passing comparison. Duplicate captures cannot
hide a mismatch. Exit 1 means a matched group differed, 2 indicates invalid
input or a step with no usable pair, and 0 indicates exact matches in every
compared group with at least one pair per supplied step. Check coverage and
unpaired counts before interpreting a sparse sample.

For pages that sample video into a persistent canvas, matching the current
video frame does not establish that earlier draws saw the same inputs.
Repeat the capture on each build and compare same-build runs as controls.
Keep all mismatches in the report. If controls also differ, a conclusive
rendering comparison requires replaying identical media samples at every
canvas read, including the first draw.
