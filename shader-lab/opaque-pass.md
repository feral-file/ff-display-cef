# FF1 host opaque draw experiment

The patch targets ffos-user develop 6adfc426. Use a clean feature worktree from develop on the build Mac, with ff-display-cef alongside it. The existing Colima cef profile must be running with amd64 emulation. Check free disk, swap and competing jobs first. This builds the Linux player against its pinned SDK. No Chromium rebuild is needed.

```sh
set -e
git apply --check ../ff-display-cef/shader-lab/opaque-pass.patch
git apply ../ff-display-cef/shader-lab/opaque-pass.patch
docker --context colima-cef build --platform linux/amd64 -t ff-native-build components/feral-display
docker --context colima-cef run --platform linux/amd64 --rm -v "$PWD/components:/workspace/components" -w /workspace/components/feral-display ff-native-build sh tools/build-ff1.sh
```

The build script runs CTest including display policy checks. To test only core logic on macOS, after applying the patch, run from the ffos-user root with Python, CMake and Xcode command line tools installed.

```sh
cd components/feral-display
python3 tools/fetch-dependencies.py --without-cef
cmake -S . -B build-core
cmake --build build-core --parallel
ctest --test-dir build-core --output-on-failure
```

Use the same binary first without and then with FF_LAB_OPAQUE_PASS=1 in the host environment. Only direct imports of XRGB8888 or XBGR8888 at output size, full coverage and opacity one without outgoing art or backdrop qualify. Check opaqueOverwriteDraws in presentation diagnostics before timing. A zero delta means no fast-path coverage. Do not widen the test to ARGB or ABGR based on screenshots. The normal draw shader, sampling, fence and presentation feedback stay in place.

Compare deterministic frozen frames pixel-for-pixel including pointer and labels. Check transparent content over a colored background, letterboxing, transitions, setup, sleep and recovery. Then compare matched Grit seeds, power per delivered frame and presentation p95. This skips clear and destination blending only. Driver optimizations can already make those cheap. Unset the variable and restart the host to disable.
