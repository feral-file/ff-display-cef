"""Run an isolated, transient CEF window on a lab FF1. Input HTML on stdin."""

import http.server, sys, os, subprocess as sp, tempfile, time, json, secrets, threading, random
from pathlib import Path

import argparse
import hashlib
import struct

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--yellow-carp",
    action="store_true",
    help="Record throttle_status on the tested Rembrandt GPU",
)
parser.add_argument(
    "--capture",
    action="store_true",
    help="Hash a frozen compositor frame after the final sample",
)
parser.add_argument(
    "--quad",
    action="store_true",
    help="Enable one-shot canvas sampling on trusted fixtures only",
)
parser.add_argument(
    "--pdf", action="store_true", help="Serve the PDF fixture and check rendered colors"
)
parser.add_argument(
    "seconds", type=int, help="Seconds per arm, 0 for pixel checks only"
)
parser.add_argument(
    "--matched",
    action="store_true",
    help="Target 12 fps for soak, gap or CPU fixtures, otherwise 10 fps",
)
args = parser.parse_args()
if args.seconds < 0:
    parser.error("Provide a nonnegative duration")
seconds = -args.seconds if args.matched else args.seconds
if not (Path(os.environ["LAB_DIR"]) / "libcef.so").is_file():
    parser.error("LAB_DIR must contain the lab DSO")
for path, expected in [
    ("hwmon/hwmon4/name", "amdgpu"),
    ("hwmon/hwmon4/power1_label", "PPT"),
    ("hwmon/hwmon2/temp1_label", "Tctl"),
]:
    if (Path("/sys/class") / path).read_text().strip() != expected:
        parser.error("Check sensor mapping on this device")


def dimm_sensor():
    sensors = []
    for path in Path("/sys/class/hwmon").glob("hwmon*"):
        if (path / "name").read_text().strip() == "spd5118":
            sensors.append(path / "temp1_input")
    return sensors


memory_sensors = dimm_sensor() if args.yellow_carp else []


def throttle_status():
    if not args.yellow_carp:
        return {}
    device = Path("/sys/class/drm/card1/device")
    metrics = (device / "gpu_metrics").read_bytes()
    if len(metrics) != 120 or struct.unpack_from("<HBB", metrics) != (120, 2, 1):
        raise RuntimeError("Expected AMDGPU gpu_metrics v2.1")
    row = {"throttle": struct.unpack_from("<I", metrics, 108)[0]}
    if memory_sensors:
        row["dimm"] = max(int(path.read_text()) for path in memory_sensors) / 1000
    return row


if args.yellow_carp:
    if Path("/sys/class/drm/card1/device/device").read_text().strip() != "0x1681":
        parser.error("Unknown throttle mask for this GPU")
    throttle_status()
page = sys.stdin.buffer.read()
route = "/" + secrets.token_hex(16) + ("/FF1.pdf" if args.pdf else "?" + str(seconds))
lock = threading.Lock()
done = threading.Event()


def emit(data):
    with lock:
        print(json.dumps(dict(time=time.monotonic(), **data)), flush=True)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != route:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf" if args.pdf else "text/html")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        if self.path != route:
            return self.send_error(404)
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        emit(data)
        self.send_response(204)
        self.end_headers()
        if data.get("done") or data.get("error"):
            done.set()


with tempfile.TemporaryDirectory() as profile, http.server.HTTPServer(
    ("127.0.0.1", 0), Handler
) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:" + str(server.server_port) + route

    def feedback(proc):
        for line in proc.stderr:
            if "wp_presentation_feedback" in line and ".presented(" in line:
                emit({"present": line.strip()})
            elif "FF_CEF_BOUNDED_ALPHA:" in line:
                emit({"native": True})
            elif "FF_EXPORT_MSAA:" in line:
                emit({"preserved_msaa": True})
            elif any(
                token in line
                for token in ("FF_QUAD_", "FF_BIND_CACHE:", "FF_CEF_AUTO_PREDICATE:")
            ):
                emit({"marker": line.strip()})
            elif "ERROR:" in line and not done.is_set():
                print(line[:240], file=sys.stderr)

    env = dict(
        os.environ,
        LD_LIBRARY_PATH=os.environ["LAB_DIR"],
        WAYLAND_DISPLAY="wayland-0",
        AMD_DEBUG="nodcc",
        WAYLAND_DEBUG="client",
    )
    env.pop("FF_LAB_QUAD", None)
    if args.quad:
        env["FF_LAB_QUAD"] = "1"
    proc = sp.Popen(
        "/usr/lib/feral-display/feral-display --cef --ozone-platform=wayland --kiosk --no-first-run --disable-background-networking --use-angle=vulkan --disable-vulkan-surface --enable-features=Vulkan,VulkanFromANGLE,DefaultANGLEVulkan".split()
        + (["--disable-extensions"] if args.pdf else [])
        + ["--user-data-dir=" + profile, "--ffos-start-url=" + url],
        env=env,
        stderr=sp.PIPE,
        text=True,
        errors="replace",
        stdin=sp.DEVNULL,
    )
    threading.Thread(target=feedback, args=(proc,), daemon=True).start()
    try:
        deadline = time.monotonic() + 80 + abs(seconds) * 16
        while (
            not done.wait(random.uniform(0.045, 0.085))
            and time.monotonic() < deadline
            and proc.poll() is None
        ):
            emit(
                {
                    **throttle_status(),
                    "mhz": int(Path("/sys/class/hwmon/hwmon4/freq1_input").read_text())
                    / 1e6,
                    "ppt": int(Path("/sys/class/hwmon/hwmon4/power1_input").read_text())
                    / 1e6,
                    "temp": int(Path("/sys/class/hwmon/hwmon2/temp1_input").read_text())
                    / 1000,
                    "busy": int(
                        Path("/sys/class/drm/card1/device/gpu_busy_percent").read_text()
                    ),
                }
            )
            if args.pdf and time.monotonic() > deadline - 74:
                break
        if args.capture or args.pdf:
            time.sleep(0.4)

            def capture():
                image = sp.check_output(
                    ["grim", "-t", "ppm", "-"],
                    env=dict(os.environ, WAYLAND_DISPLAY="wayland-0"),
                    timeout=8,
                )
                magic, dims, depth, rgb = image.split(b"\n", 3)
                if (magic, dims, depth) != (b"P6", b"3840 2160", b"255") or len(
                    rgb
                ) != 3840 * 2160 * 3:
                    raise RuntimeError("Unexpected compositor capture format")
                return rgb

            rgb = capture()
            time.sleep(0.12)
            if capture() != rgb:
                raise RuntimeError("Unstable compositor frame")
            emit(
                {
                    "composite": hashlib.sha256(rgb).hexdigest(),
                    "nonuniform": rgb != rgb[:3] * (3840 * 2160),
                }
            )
            if args.pdf:
                # Stay aligned to RGB pixels. Searching byte strings can
                # misidentify a run of red pixels as shifted blue.
                red = sum(
                    rgb[i : i + 3] == bytes((255, 0, 0)) for i in range(0, len(rgb), 51)
                )
                blue = sum(
                    rgb[i : i + 3] == bytes((0, 0, 255)) for i in range(0, len(rgb), 51)
                )
                emit({"red": red, "blue": blue, "done": min(red, blue) > 100})
    finally:
        done.set()
        proc.terminate()
        try:
            proc.wait(3)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()
