"""Validate a single Grit soak window or the combined shader and CPU sweep."""

import argparse
import json
import re
import statistics as st
from pathlib import Path

from gaps import check, check_guard


def load(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    check(
        sum(r.get("done") is True for r in rows) == 1
        and not any("error" in r for r in rows),
        "Run failed or incomplete",
    )
    (gpu,) = [r for r in rows if "gpu" in r]
    check(
        (gpu["width"], gpu["height"], gpu["samples"]) == (3840, 2160, 4)
        and "RADV" in gpu["gpu"],
        "Unexpected GPU configuration",
    )
    return rows


def check_cpu(rows, phases):
    check(any(r.get("native") for r in rows), "Inactive ANGLE pass")
    renders = [r for r in rows if "phase" in r]
    check(
        [r["phase"] for r in renders] == phases, "Incomplete or reordered comparisons"
    )
    check(
        all(
            r["mode"] == "cpu"
            and r["max"] == r["diff"] == 0
            and r["stats"]["removed"] > 0
            and r["stats"]["forecasts"] == 0
            for r in renders
        ),
        "Pixel mismatch or wrong CPU path",
    )


def sweep(rows, stock, guard, warm_cache=False):
    check(
        not any("native" in r or "phase" in r for r in stock), "Invalid stock reference"
    )
    (expected,) = [r["originals"] for r in stock if r.get("done")]
    (actual,) = [r["originals"] for r in rows if r.get("done")]
    phases = [(i + 0.5) / 48 for i in range(48)]
    check(
        [r["phase"] for r in expected] == phases
        and len({r["hash"] for r in expected}) == 48
        and all(re.fullmatch("[a-f0-9]{64}", r["hash"]) for r in expected),
        "Invalid stock sweep",
    )
    check(expected == actual, "Original shader differs from installed CEF")
    check_cpu(rows, phases)
    check_guard(guard, min(r["time"] for r in rows), max(r["time"] for r in rows))
    result = {"frames": len(phases), "different_pixels": 0}
    if warm_cache:
        counts = [r["stats"]["reused"] for r in rows if "phase" in r]
        check(counts[0] == 0 and min(counts[1:]) > 0, "Missing cross-pose reuse")
        result["reused"] = sum(counts)
    if any("composite" in r for r in rows + stock):
        (ref,) = [r for r in stock if "composite" in r]
        (capture,) = [r for r in rows if "composite" in r]
        check(
            ref["nonuniform"]
            and capture["nonuniform"]
            and re.fullmatch("[a-f0-9]{64}", ref["composite"])
            and ref["composite"] == capture["composite"],
            "Blank or mismatched compositor output",
        )
        result["composite"] = ref["composite"]
    return result


def fixed_ceiling(log, start, end):
    """Require one verified acquisition and a later return to the stock range."""
    initial, final = (line.split() for line in log.splitlines())
    mhz = int(initial[-1])
    check(
        initial[1:] == ["manual", "200", str(mhz)]
        and mhz in range(1750, 2150, 50)
        and final[1:] == ["auto", "200", "2200"]
        and 0 <= float(initial[0]) <= start < end <= float(final[0]) < float("inf"),
        "Invalid clock coverage or restoration",
    )
    return mhz


def timestamps(rows):
    stamps = set()
    for r in rows:
        if "present" in r:
            hi, lo, ns, *_ = map(
                int, r["present"].split(".presented(")[1].split(")")[0].split(",")
            )
            stamps.add((hi << 32) + lo + ns * 1e-9)
    return sorted(stamps)


def metrics(rows, stamps, a, b):
    pts = [t for t in stamps if a <= t < b]
    sensors = [r for r in rows if "ppt" in r and a <= r["time"] < b]
    check(len(pts) >= 3 and len(sensors) >= 5 * (b - a), "Insufficient samples")
    times = [a] + [r["time"] for r in sensors] + [b]
    check(all(0 <= y - x < 1 for x, y in zip(times, times[1:])), "Gap in sensor log")
    check(pts[0] - a < 1 and b - pts[-1] < 1, "Incomplete Wayland feedback")
    fps = (len(pts) - 1) / (pts[-1] - pts[0])
    dt = [1000 * (y - x) for x, y in zip(pts, pts[1:])]
    # Midpoint integration accounts for the randomized polling interval.
    weights = [(y - x) / 2 for x, y in zip(times, times[2:])]
    weights[0] += (times[1] - a) / 2
    weights[-1] += (b - times[-2]) / 2

    def mean(k):
        return sum(w * r[k] for w, r in zip(weights, sensors)) / (b - a)

    memory = {}
    if any("dimm" in r for r in sensors):
        check(all("dimm" in r for r in sensors), "Incomplete DIMM readings")
        memory = dict(dimm=mean("dimm"), dimm_peak=max(r["dimm"] for r in sensors))
    watts = mean("ppt")
    return dict(
        fps=fps,
        watts=watts,
        joules=watts / fps,
        tctl=mean("temp"),
        peak=max(r["temp"] for r in sensors),
        busy=mean("busy"),
        mhz=mean("mhz"),
        p95_ms=st.quantiles(dt, n=100)[94],
        worst_ms=max(dt),
        # This bench runs at 60 Hz. Allow for timestamp rounding near 100 ms.
        six_or_more_pct=100 * sum(x >= 5500 / 60 for x in dt) / len(dt),
        samples=len(sensors),
        presents=len(pts),
        # Yellow Carp SMU13 bit positions, valid only on this tested APU.
        fppt=sum(bool(r["throttle"] & 0x02) for r in sensors),
        sppt=sum(bool(r["throttle"] & 0x0C) for r in sensors),
        thermal=sum(bool(r["throttle"] & 0x70) for r in sensors),
        prochot=sum(bool(r["throttle"] & 0x600) for r in sensors),
        **memory,
    )


def timing(rows, mode, target, seconds, guard=None):
    (a,) = [r for r in rows if "start" in r]
    (b,) = [r for r in rows if "end" in r]
    cpu = mode != "stock"
    check(
        a["start"] == b["end"] == ("cpu" if cpu else "base") and a["target"] == target,
        "Wrong workload",
    )
    check(
        seconds >= 30
        and abs(b["elapsed"] - seconds * 1000) < 1000
        and abs(b["time"] - a["time"] - seconds) < 1,
        "Wrong duration",
    )
    if cpu:
        check_cpu(rows, [0, 0.0713, 0.25, 0.371, 0.5, 0.602, 0.75, 0.956])
        s = b["stats"]
        check(
            0 < s["hits"] <= s["draws"]
            and s["removed"] > 0
            and s["forecasts"] == s["prefetched"] == 0,
            "Inactive cache or predictor enabled",
        )
    else:
        check(
            not any("native" in r or "phase" in r for r in rows),
            "Unexpected optimization",
        )
    start, end = a["time"], b["time"]
    if mode == "combined":
        check(guard is not None, "Missing guard evidence")
        check_guard(guard, start, end)
    else:
        check(guard is None, "Unexpected guard log")
    stamps = timestamps(rows)
    overall = metrics(rows, stamps, start, end)
    check(
        abs(overall["fps"] - b["fps"]) < 0.25, "Presentation and render rates diverged"
    )
    return dict(
        mode=mode,
        target=target,
        render=b["fps"],
        **overall,
        last30=metrics(rows, stamps, end - 30, end),
        bins=[
            metrics(rows, stamps, start + i, start + i + 10)
            for i in range(0, seconds - 9, 10)
        ]
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("mode", choices=("stock", "cpu", "combined", "sweep"))
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--target", type=int, choices=(0, 12), default=0)
    p.add_argument("--stock", type=Path)
    p.add_argument("--guard-log", type=Path)
    p.add_argument("--clock-log", type=Path)
    p.add_argument("--warm-cache", action="store_true")
    args = p.parse_args()
    if args.warm_cache and args.mode != "sweep":
        p.error("--warm-cache requires a sweep")
    rows = load(args.run)
    guard = args.guard_log.read_text() if args.guard_log else None
    if args.mode == "sweep":
        if not (args.stock and guard):
            p.error("Supply --stock and --guard-log")
        result = sweep(rows, load(args.stock), guard, args.warm_cache)
    else:
        result = timing(rows, args.mode, args.target, args.seconds, guard)
    if args.clock_log:
        samples = [r["time"] for r in rows]
        result["ceiling_mhz"] = fixed_ceiling(
            args.clock_log.read_text(), min(samples), max(samples)
        )
    print(json.dumps(result, allow_nan=False))
