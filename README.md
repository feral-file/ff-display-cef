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

The default binary cache is `~/Library/Caches/ff-display-cef` on the Mac. Set `CEF_CACHE` to a persistent, Colima-writable directory to retain SDKs across macOS cache cleanup. Each entry is keyed by the CEF commit and a digest of the configuration and build scripts. A cache hit verifies SHA-256 and skips compilation. Successful builds place these files together:

- `cef_binary_*_linux64_minimal.tar.xz` contains the SDK.
- `args.gn` records the effective compiler settings.
- `SHA256SUMS` covers both files.

For a local OS build, verify the entry with `shasum -a 256 -c SHA256SUMS` from its directory and consume the archive by its recorded digest. For shared OS builds, validate the SDK with feral-display and the FF1 playback fixtures, confirm codec redistribution coverage and notices, then attach the archive, args and checksums to a versioned GitHub Release. Pin the exact asset URL and SHA-256 in [ffos-user’s FF1 manifest](https://github.com/feral-file/ffos-user/blob/develop/components/feral-display/maintenance/cef-ff1.json). That build fetches the SDK, verifies the digest and compiles the player against it. Publication and OS adoption are separate from running the overnight job.

## Licensing

Feral File licenses its build scripts and configuration under the [Mozilla Public License 2.0](LICENSE). CEF, Chromium and their dependencies retain their upstream licenses. Keep the SDK’s `LICENSE.txt` and `CREDITS.html` with the distribution.

### Codec patent notice

This SDK enables H.264 and AAC and supports HEVC playback on compatible hardware. Feral File grants no codec patent license with this download. Depending on where and how you use or distribute the SDK, you may need separate licenses from the relevant patent holders. See [Google’s CEF build guidance](https://support.google.com/webdesigner/answer/10043691?hl=en).

## Experimental fragment shader build

[The bounded alpha lab](shader-lab/README.md) tests a generic, opt-in ANGLE specialization using an existing, fully built Chromium tree. It produces an isolated Linux shared library. The normal SDK recipe and package cache entries remain unchanged.
