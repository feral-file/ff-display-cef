# Bounded alpha experiment

This is an opt-in lab build of ANGLE inside CEF 158. It leaves ordinary shader sources and the release SDK build alone. Use only on a trusted fixture under controlled render state.

## Mechanism

For nonnegative x, positive divisor q and an audited bound |f| ≤ B, both x + f·x/q and x − f·x/q are at most x·(1+B/q) in real arithmetic. When this upper bound is strictly below the alpha threshold the shader can discard before calling f, provided zero alpha is a no-op. The caller must provide enough numerical slack for the actual floating-point implementation and exclude invalid inputs.

- optimize.mjs is an offline recognizer for a restricted straight-line GLSL pattern. It takes the function bound, valid input domain, purity, precision and blending contract from the caller. It does not prove them, inspect dynamic GL state or parse general GLSL. Keep it away from arbitrary input. Unrecognized patterns pass through unchanged.
- pass.inc runs on the typed ANGLE AST before simplification. It checks declaration and use identity, types, qualifiers, arithmetic, the zero-alpha alternative and the fragment output. A stock engine evaluates the identity function ffPureBound. The lab compiler inserts a conditional discard and updates HasDiscard. This supports the reviewed ESSL 100 three-statement form only. The benchmark checks stderr for native activation.
- build.mjs adapts a pinned test fixture. This is the only place with its source hash, shader semantics and benchmark entry point. The test fixes the random seed, controls the playhead and renders the same Three.js scene and camera for both shaders. The paced arm is a benchmark scheduler, separate from the renderer optimization.
- Do not enable this for shaders with side effects, derivative-dependent control flow, observable coverage, nontrivial depth or stencil writes, blending that changes the destination at alpha zero, or unbounded arithmetic. The current prototype relies on explicit review. A release-quality pass needs verified function ranges and draw-state checks or a publisher opt-in with equivalent guarantees.

## Incremental build

Use a clean, already compiled Linux x64 Chromium 158.0.8127.108 tree matching the pinned CEF SDK. Keep the same absolute checkout path, sysroot, build arguments and toolchain. Verify the builder is idle first. Mount this directory read-only as /lab in the build container. In the existing out/Release_GN_x64 directory run

```sh
python3 /lab/link.py
sha256sum ff_shader_lab/libcef.so
```

link.py uses the generated Ninja compile and link commands with the existing object files, a staged Compiler.cpp and a private build directory. It does not refresh stale dependencies or package an SDK. It must never be used for release builds. A changed toolchain or updated source tree needs a normal full build first.

## Benchmark

Run the following from this directory on the build Mac. SOURCE is the pinned unmodified HTML. The repository does not distribute the artwork.

```sh
node --test optimize.test.mjs
node build.mjs "$SOURCE" /tmp/candidate.html
```

Stage the DSO in a private directory on the device with links to the matching CEF resources and verify its digest. Use the dedicated lab player with no competing artwork. Keep the kiosk compositor running. run.py starts a temporary CEF window from the installed player, serves the test over a temporary loopback URL and collects WebGL results, Wayland feedback and hwmon samples. The hwmon indices in this harness are specific to the bench setup. Verify PPT, Tctl and card numbering before use. With run.py and candidate.html on that bench, run

```sh
LAB_DIR="$PRIVATE_RUNTIME" python3 run.py 40 < candidate.html > run.jsonl
python3 report.py run.jsonl
```

A duration of zero runs pixel checks only. A timed run alternates original, optimized, paced, paced, optimized, original. Each arm has five seconds of warm-up. The 12.5 fps target uses an 80 ms deadline on the original 60 Hz display. Pixel comparison reads all four channels of the resolved WebGL drawing buffer before timing. Wayland timestamps count distinct presentations and do not establish that every scanout has different content. Power is sampled APU PPT, temperature is Tctl, and joules per presentation is mean PPT divided by presentation rate. Do not interpret short runs as a thermal soak.

### Builder wrapper and second fixture

On macOS from the repository root, set CEF_DOCKER_CONTEXT to the context containing the existing build, CEF_LAB_IMAGE to the local amd64 image with Python 3, and CEF_LAB_WORK to the exact absolute GN output path inside the container. Run scripts/build-shader-lab. It uses ff-display-cef-work unless CEF_LAB_VOLUME is set, builds with two jobs and writes the DSO plus SHA256SUMS under a digest-specific directory in the lab cache. It does not publish an SDK.

For a second fixture, run `node shader-lab/smoke.mjs smoke.html` and pass that file to run.py with zero duration. It compares a small additive sine shader on both sides of the positive-divisor condition. The test rejects blank color buffers. Its diff field counts changed channels. The full-scene fixture counts changed pixels.

For a matched-throughput comparison use `python3 run.py --matched 20` with the same LAB_DIR and stdin. This runs optimized, original, original at 10 FPS, optimized at 10 FPS twice, original at 10 FPS, original, optimized. Inspect the measured presentation rate in each arm before treating throughput as equal. GPU clock samples come from the AMD hwmon frequency sensor. All summary percentiles are per-window values averaged across repetitions.

## CPU and learned prefetch experiment

Pass `--cpu` after the seed in build.mjs to compare the reference, AST guard, AST plus cached geometry filtering and the same cache with speculative prefetch. Time windows run in both orders. Every timed arm uses real view matrices and includes dynamic vertex index uploads. Counters in the end events include the five-second warm-up. Predictions are never used to choose the indices drawn.

The fixture adapter in cpu.js requires immutable, shared, indexed geometry and an orthographic projection. Its UV and power law assumptions belong to the fixture. cache.mjs stores up to 128 candidate interval lists keyed by inward-rounded bounds. It projects triangles again for every draw and keeps thin or uncertain triangles. This is an experimental numerical heuristic under MSAA. Do not infer exactness beyond verified samples. Invalidate the cache if the mesh or index order changes.

predict.mjs implements an online CPU network with three inputs, six tanh hidden units and a scalar delta estimate. It updates from the last observation and prefetches candidate lists for the next uniform estimate. The renderer always uses the real uniform for lookup, computes misses synchronously and never interpolates pixels. Compare the hold, linear and network counters to forecasts. Prefetched entries may never be needed. The neural arm is off by default.

For unannotated regression checks run portfolio.mjs with the burn-in load root and an output directory. It packages Evolved and Uneasy Dream separately with fixed randomness, advances Evolved past its title and controls the p5 animation clock. Run these with zero duration against the stock and lab libraries, and compare the eight resolved RGBA hashes within each fixture. These are fallback checks, not examples of automatic acceleration.

For the CPU build, `run.py --matched 40` compares the original and the CPU plus AST path at 12 FPS, five display periods on 60 Hz. The order is original, combined, combined, original. It uses the same 4K targets and absolute frame deadlines. As with the shader-only comparison, check actual presentation feedback for misses.

### Dense pixel checks against stock

Generate two pages per seed on the builder.

```sh
node shader-lab/build.mjs "$SOURCE" reference.html "$SEED" --sweep --reference
node shader-lab/build.mjs "$SOURCE" sweep.html "$SEED" --sweep --cpu
```

Use run.py with duration 0 for both, first with LAB_DIR pointing at the installed CEF directory for reference.html, then the lab directory for sweep.html. Save stdout as stock.jsonl and lab.jsonl respectively. Run `python3 shader-lab/report.py lab.jsonl stock.jsonl`. The sweep checks 48 evenly spaced poses offset by half a step. It requires 48 distinct SHA-256 hashes of stock RGBA readbacks matching the unmodified shader in the lab engine. Each lab variant is then checked directly against those original bytes at each pose. This isolates any change introduced by relinking CEF from the effect of the individual optimizations.

## Blink preserved MSAA export experiment

With the same builder inputs, use `CEF_LAB_MODE=preserved-msaa scripts/build-shader-lab` from the repository root. This builds a separate Blink experiment with stock ANGLE. The default mode still builds the ANGLE experiment. Neither changes SDK packaging.

A preserved WebGL canvas normally keeps its resolved color buffer and copies it for the compositor. For explicit multisample resolve with no staging texture, the multisample framebuffer can preserve the contents. The experiment transfers the resolved image through the existing mailbox path and marks the new texture unresolved for future reads. It keeps depth, stencil, alpha and preservation settings. Other paths use the original code. This is for isolated testing. Before deployment verify resizing, context loss, hidden canvases, cross-context snapshots, color management, memory pressure and final composited output.

1. Run `run.py 0` twice with preserve.html on stdin, using stock and experimental LAB_DIR respectively. It compares every channel before and after two animation callbacks on eight partial updates. Run `python3 compare.py --preserved-msaa stock.jsonl lab.jsonl`. It checks activation, a zero byte difference and eight distinct matching 4K hashes.
2. Use `node portfolio.mjs "$ROOT" "$OUT" --time-p5` on the builder. Repeat the same procedure with uneasy.html. The seeded p5 test measures 600 draw intervals after frame 90 and reads back frames 690–697 separately. Alternate library order. Compare distinct Wayland presentation timestamps and hwmon samples within the start/end events. A capped 60 Hz work should be judged on power at matched cadence.

## Canvas experiments and visual checks

Set the builder variables described above, then run `CEF_LAB_MODE=canvas scripts/build-shader-lab` on the build Mac. This stages three translation units and relinks a separate DSO. It leaves the release configuration, PDF support, and the older angle and preserved-msaa experiments alone. Use only in a private worker with trusted fixtures.

- ANGLE simplifies two same-direction highp comparisons on the same scalar in ESSL 100 fragment conditions. It retains an original comparison. Both bounds must be the same highp symbol or small exactly representable constants. No artwork name, shader annotation or alpha discard is involved.
- Blink skips redundant WebGL1 ARRAY_BUFFER binds after validation. The optional JS fixture also caches a subset of vertexAttribPointer layouts on the default VAO. It assumes valid calls and no context restoration. It never reuses pixels, uniforms or draw results.
- Only `run.py --quad` should set FF_LAB_QUAD. Any value enables a lab command on a specially marked canvas. A fixture pairs one upload with one six-index draw using a disposable unit-zero texture, linear sampling and clamp-to-edge. A compatible producer image can be read within its access fence. A flip or alpha conversion keeps the GPU copy. This command changes WebGL semantics and requires one consumer, stable sampler and draw state, and no intervening mutation. Never enable it for general content. A marker records command submission, not successful completion. Check output and GL errors.
- The final composition experiment lives in the player. See [opaque-pass.md](opaque-pass.md) for the separate build and its coverage counter.

Generate test pages from the repository root on the builder.

```sh
mkdir -p cases timed
node shader-lab/auto-smoke.mjs cases/positive.html
node shader-lab/auto-smoke.mjs cases/negative.html negative
node shader-lab/portfolio.mjs "$LOAD_ROOT" timed --time-p5
node shader-lab/canvas-fixture.mjs timed/uneasy.html cases
python3 shader-lab/pdf-fixture.py > cases/FF1.pdf
node shader-lab/build.mjs "$SOURCE" cases/reference.html "$SEED" --sweep --reference
node shader-lab/build.mjs "$SOURCE" cases/timing.html "$SEED" --original-only
```

On the isolated 4K bench, use the matching resources and verify the library digests separately. Run from the directory containing run.py, scope.html, check-canvas.py and cases. STOCK points to the installed runtime and LAB to the private canvas runtime. Capture requires grim and a stationary pointer.

```sh
set -e
for mode in positive negative; do
  LAB_DIR="$LAB" python3 run.py 0 < "cases/$mode.html" > "$mode.jsonl"
  python3 check-canvas.py "$mode" "$mode.jsonl"
done
LAB_DIR="$LAB" python3 run.py 0 --quad < scope.html > scope.jsonl
python3 check-canvas.py scope scope.jsonl
LAB_DIR="$STOCK" python3 run.py 0 --capture < cases/p5-normal.html > stock.jsonl
for mode in normal cache share share-cache; do
  flag=
  case "$mode" in share*) flag=--quad ;; esac
  LAB_DIR="$LAB" python3 run.py 0 --capture $flag < "cases/p5-$mode.html" > "$mode.jsonl"
  python3 check-canvas.py "$mode" "$mode.jsonl" --stock stock.jsonl
done
LAB_DIR="$STOCK" python3 run.py 0 --pdf < cases/FF1.pdf > stock-pdf.jsonl
LAB_DIR="$LAB" python3 run.py 0 --pdf < cases/FF1.pdf > pdf.jsonl
python3 check-canvas.py pdf pdf.jsonl --stock stock-pdf.jsonl
LAB_DIR="$STOCK" python3 run.py 0 < cases/reference.html > stock-sweep.jsonl
LAB_DIR="$LAB" python3 run.py 0 < cases/reference.html > sweep.jsonl
python3 check-canvas.py sweep sweep.jsonl --stock stock-sweep.jsonl
```

For original-shader timing, run `LAB_DIR="$LAB" python3 run.py 20 < cases/timing.html > timing.jsonl` and `python3 report.py timing.jsonl --original-only`. Alternate stock, lab, lab, stock with separate logs. Keep readbacks outside timing. A missing optimization marker means the run cannot establish that optimization's benefit.

The p5 check compares eight resolved RGBA frames and one stable compositor RGB image with stock. This fixture requires a Y conversion. Forcing the opposite orientation and compensating with shader arithmetic changed every sampled frame, so leave the copy in place. Only scope.html must exercise both direct and converted draws. The PDF check compares a stable page render with colored shapes and text. These checks cover sampled output only. They cannot certify every artwork, document, frame or physical panel.

## Slow frames after an idle gap on Rembrandt

AMDGPU can power down the graphics engine between bursts of work. On the tested FF1, an idle interval followed by a graphics wake can leave sustained rendering slower. The workaround in gfxoff.py temporarily inhibits GFXOFF during heavy GPU use. The [kernel interface](https://docs.kernel.org/gpu/amdgpu/thermal.html#gfxoff) is device-wide. CEF runs unprivileged and needs no shader, resolution, clock, MSAA or pacing changes. No SDK build is required.

This is an opt-in bench tool for the tested PCI ID. It samples overall GPU busy every 200 ms. Five consecutive samples at or above 90% acquire one inhibit. Ten below 60% release it. These thresholds are provisional and unrelated GPU workloads also count. Start before playback. The guard is preventive and may not recover a GPU already in the slow state. Disabling idle power saving can raise watts and temperature. Monitor both and keep hardware protections enabled.

Start the helper separately from the player using an audited copy. Keep root privileges confined to this helper. Do not expose debugfs to the browser or give it sudo access.

```sh
sudo -n python3 -I -u - --card 1 --seconds 120 < gfxoff.py > run.guard
```

This command runs in the foreground. Use a second terminal for the unprivileged bench. The controller requires debugfs and exits if the device does not match or the feature is already inhibited at startup. It handles interruption, termination and hangup. Check for a matching release and final 1 after the helper exits. A hard kill or process crash can leave a driver reference held. Closing the descriptor does not release it. Never blindly write another enable request as another client could own that reference. A production rollout needs a supervisor that can handle that failure mode.

### Reproduce the fault and check the guard

On the builder, generate two deterministic workloads from the same source and seed.

```sh
node shader-lab/build.mjs "$SOURCE" gaps.html "$SEED" --gaps
node shader-lab/build.mjs "$SOURCE" idle.html "$SEED" --idle-gaps
```

Use the installed runtime. Each probe keeps a single context alive through 16 intervals. The first includes short and zero gaps. The second skips four to eight animation callbacks between intervals to stress wake-up. Only the fixture injects delays. The sequence is fixed but actual gap durations depend on callback timing. Use separate logs and repeat with guard off, on, on, off. In each guarded run start the helper before launching CEF. Wait for release before comparing.

```sh
LAB_DIR="$STOCK" python3 run.py 2 < idle.html > idle.jsonl
python3 gaps.py --idle-gaps idle.jsonl
python3 gaps.py --idle-gaps --guard-log run.guard idle.jsonl
```

Use the last command only on a guarded run with a completed log. For short gaps use gaps.html and omit --idle-gaps from gaps.py. The first 350 ms and last 100 ms of active rendering in each interval are excluded from the presentation rate. The end record includes the deliberate gaps. Confirm the baseline reproduces the slow state before interpreting a negative result.

### Verify the pixels independently

Use the same installed CEF for both arms. Run the reference sweep pages, p5 normal page with --capture and PDF check described above. Capture each once with default power management. Repeat while running the helper with --verify-awake --seconds 120 so the inhibit stays active through low-load readbacks. Compare after the controller exits. The guard log and captures must come from the same device and boot.

```sh
python3 check-canvas.py sweep held.jsonl --stock reference.jsonl --guard-log verify.guard
python3 check-canvas.py power held-p5.jsonl --stock reference-p5.jsonl --guard-log verify.guard
python3 check-canvas.py pdf held-pdf.jsonl --stock reference-pdf.jsonl --guard-log verify.guard
```

Repeat the sweep with independent seeds. Timing alone cannot verify output. The sweep checks resolved RGBA. The p5 and PDF checks also cover a frozen compositor frame. None of these checks measure the physical panel.

## Combined shader, CPU and GFXOFF soak

Use the previously built **angle** lab DSO, the reviewed mesh and the original shader fixture. The canvas and preserved-msaa DSOs are separate experiments. This fixture tests the bounded-alpha shader with demand-cached CPU filtering. Neural prefetch stays off. The guard runs separately from the player, with the device-wide effects and cleanup requirements above.

Generate the stock and optimized inputs on the build Mac. Repeat the two sweep commands with separate output names for every seed.

```sh
node shader-lab/build.mjs "$SOURCE" base.html "$SEED" --soak
node shader-lab/build.mjs "$SOURCE" cpu.html "$SEED" --soak --cpu
node shader-lab/build.mjs "$SOURCE" ref.html "$SEED" --soak --sweep
node shader-lab/build.mjs "$SOURCE" pixels.html "$SEED" --soak --cpu --sweep
```

On the isolated bench, run the reference with normal GPU power management. Run pixels.html after starting the bounded --verify-awake helper in another terminal. Wait for its final release before validation.

```sh
LAB_DIR="$STOCK" python3 run.py 0 < ref.html > ref.jsonl
# In another terminal, run the helper with --verify-awake --seconds 90.
LAB_DIR="$LAB" python3 run.py 0 < pixels.html > pixels.jsonl
python3 soak.py pixels.jsonl sweep --stock ref.jsonl --guard-log verify.guard
```

The sweep compares stock SHA-256 hashes against the original shader in the optimized engine. It compares each optimized frame directly to those original RGBA bytes, with zero tolerance. Each timed worker also renders eight diagnostic poses before warm-up. Only the optimized workers perform a direct comparison at those poses. No readbacks run in the timing interval.

Run each condition in a fresh worker. Use --yellow-carp only on the tested APU with gpu_metrics v2.1. It logs the raw throttle bitmask for each sample. This example shows the uncapped arms.

```sh
LAB_DIR="$STOCK" python3 run.py --yellow-carp 180 < base.html > stock.jsonl
LAB_DIR="$LAB" python3 run.py --yellow-carp 180 < cpu.html > cpu.jsonl
# Start gfxoff.py in a second terminal with --seconds 202 and stdout in combined.guard.
LAB_DIR="$LAB" python3 run.py --yellow-carp 180 < cpu.html > combined.jsonl
# Wait for the helper to exit.
python3 soak.py stock.jsonl stock
python3 soak.py cpu.jsonl cpu
python3 soak.py combined.jsonl combined --guard-log combined.guard
```

For 12 FPS, pass --matched to run.py and --target 12 to soak.py. Use separate log names and keep display refresh unchanged. Repeat the six conditions in reverse order. Each arm first renders continuously for eight seconds to warm up and give the adaptive guard time to engage. A single start notification runs asynchronously, with no inserted idle callback. Pacing uses absolute application deadlines. The reported presentation rate can fall below target. Reject comparisons at matched throughput if the measured rates diverge.

The analyzer checks the CPU path and native marker, completion, guard coverage, sensor timing and agreement between application and Wayland counts. It reports ten-second intervals, the last 30 seconds and overall values. PPT and Tctl use midpoint time weighting. Report APU energy per presentation separately from power. Thermal samples count asserted core, graphics or SoC temperature flags. PROCHOT is counted separately. The fppt field counts samples with the fast power limit bit set. The sppt field counts samples with either slow power limit bit set. These flags can overlap. See the Yellow Carp SMU13 throttler status definitions in the Linux kernel source. Sampled flags cannot exclude briefer events or prove performance under different ambient conditions.

### Recheck cache reuse and final composition

To compare a warm cache with the same stock poses, build a second accelerated sweep with --warm-cache. This retains only the view-independent plans when switching between the original and optimized draws. The original still draws the whole mesh. On each later pose the check requires at least one key hit from a previous pose. Pass --capture to both workers to verify the final frozen frame. The runner checks two stable 4K RGB captures per worker, and the analyzer requires matching nonuniform output.

```sh
# Build Mac
node shader-lab/build.mjs "$SOURCE" warm.html "$SEED" --soak --sweep --cpu --warm-cache
# FF1
LAB_DIR="$STOCK" python3 run.py --capture 0 < ref.html > cold.jsonl
# Start the helper with --verify-awake --seconds 60 and log to hot.guard.
LAB_DIR="$LAB" python3 run.py --capture 0 < warm.html > hot.jsonl
# Wait for the helper to release the guard.
python3 soak.py hot.jsonl sweep --warm-cache --stock cold.jsonl --guard-log hot.guard
```

### Stress the optimized path after idle callbacks

Keep the interruptions separate from the continuous timing runs. Use the same optimized fixture with and without the adaptive guard. To repeat at 12 FPS, add --matched to run.py and --target 12 to gaps.py. Use a new log for each worker and add --guard-log to gaps.py only for a guarded worker, after release.

```sh
# Build Mac
node shader-lab/build.mjs "$SOURCE" stress.html "$SEED" --cpu --idle-gaps
# FF1
LAB_DIR="$LAB" python3 run.py 2 < stress.html > stress.jsonl
python3 gaps.py --cpu --idle-gaps stress.jsonl
```

## Joint noise bound (opt-in)

Pass `--joint-bound` to build.mjs on the optimized side of a soak or sweep.
Use the same flags without it as the control. This changes only the bound
supplied by the fixture adapter. The typed ANGLE pass and CPU candidate
filter share the same value. Neither path identifies artwork by name.
Use the stock sweep as the independent reference, including --warm-cache
and stable --capture checks for all seeds.

The reviewed four-corner simplex kernel evaluates a weighted gradient dot
product at each corner. If r is the distance to one corner, the padded
envelope here is 42.1 r max(0, 0.60001 − r²)⁴. Summing independent peaks
is pessimistic. Moving towards one peak changes the distances to the other
corners. The four displacement vectors share a single origin.

test_kernel_bounds.py enumerates all eight corner orderings, including
ties, and covers the common origin by recursive subdivision. Within each
box, each squared radius lies in an interval. The radial term peaks at
0.60001 / 9 in squared-radius coordinates. Clamping that value to the
interval bounds the term. Rational arithmetic and an upward-rounded
square root put the sum below 1.9 in every box. The fixture supplies 2
instead of 4, leaving extra margin. It retains the 1/128 lower cutoff.

This proves a geometric envelope conditional on the assumed kernel,
finite values, coordinate errors within 0.0001 per component, and
gradient normalization and arithmetic errors within the padding above.
It does not certify every floating-point evaluation, producer contract,
rasterization or blend state. Keep it disabled for unreviewed shaders.

## Bounded GPU clock experiment

Only for an isolated FF1 lab session on card1 (Rembrandt 1002:1681) with
a stock 200–2200 MHz graphics range and automatic power management. This
changes the device-wide performance profile. Never install it as a service
or use it with a custom clock profile or another tuning tool. There are
no voltage, thermal protection, display mode or memory clock changes.

In a separate terminal, review the script and run the following for
a 60-second timing window with room for startup and teardown. Keep the
browser unprivileged. Start the GFXOFF helper separately as above, and
keep the same guard setting for the control run.

```sh
sudo -n python3 -I -u - --seconds 100 --mhz 1800 < clock_limit.py > clock.log
```

Pass --clock-log clock.log to soak.py after the helper exits. Its log
must bracket the entire worker capture on the same monotonic clock. With
--yellow-carp the worker also logs the hottest spd5118 DIMM if present.
The analyzer reports mean and peak DIMM readings separately from Tctl.
The six_or_more_pct field counts the percentage of presentation gaps
that round to at least six refreshes on this 60 Hz bench. The fraction
can change significantly while the average stays at 12 FPS. Check
the measured MHz, application and presentation rates, frame intervals,
PPT, Tctl and DIMM temperature. Compare with automatic operation using
the same workload and target. Repeat pixel and compositor comparisons at
the chosen ceiling. A ceiling that misses deadlines is a failed test even
if it saves power. Acquiring manual mode can itself affect clock policy.

The helper rejects unknown clock tables and modes. It attempts a reset on
exit, including TERM, INT and HUP, then checks automatic mode and both
limits. Hard termination or a driver error can prevent recovery. With
the bench idle, confirm the stock state independently after each trial.

```sh
cat /sys/class/drm/card1/device/power_dpm_force_performance_level
tr -d '\000' < /sys/class/drm/card1/device/pp_od_clk_voltage
```

## Can one queued frame absorb the observed jitter?

Use a separate native player launch with `--diagnostic-presentation-timing`
and a fixed-refresh display. Pick a steady window in advance. Record its
start in nanoseconds on the FF1 monotonic clock, then close the player
normally to flush its metrics. Use the application's actual target rate.

```sh
python3 replay.py player.json --start-ns "$START_NS" --seconds 30 --fps 12
```

The model treats each observed change of frame serial as one delivery
opportunity. At 60 Hz and 12 FPS it assigns each successive frame a slot
five refreshes later. It tries zero, one and two refreshes of initial
delay. A negative wait means the frame arrived late. A wait longer than
one period means another frame is still queued. Either fails the trial.
The model never invents, skips or reorders an observed frame.

All times in the output are in refresh periods. Drift is the difference
between the last observed slot and the original schedule. Failed restarts
count how many starting frames with at least ten seconds remaining would
encounter any late frame or overflow before the trace ends. These are
overlapping suffixes of one trace, not independent runs.

This offline screen cannot see frames coalesced before presentation.
Changing submission timing may change buffer reuse, browser feedback,
animation timestamps and input latency. A promising trace still needs an
isolated native test with render-ready timestamps, unchanged animation
timing and full output comparisons. No live scheduling changes are made.

### Native demand mode

For the opt-in feral-display launcher, --follow reads a private stream on
standard input. The native host sends one ASCII 1 for each eligible swap
or 0 on cancellation. Only a local operator chooses the integer MHz and
runtime limits. The helper never parses paths or commands from the host.
It requires at least a second of activity and mean GPU utilization below
90% before limiting the clock. It releases on loss of demand, 300 ms of
silence, saturation (97% mean), malformed input, EOF or helper timeout.
After release it waits ten seconds before sampling for another attempt.

This is a bounded device-wide lab experiment. Use the same restoration
checks as for fixed ceilings. The operator must provision the reviewed
helper separately. Do not grant the player elevated privileges.
