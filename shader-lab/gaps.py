"""Analyze steady periods after deliberately idle animation callbacks."""

import argparse
import json
import statistics
from pathlib import Path


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def check_guard(log, start, end):
    """Match a complete capture to one acquisition on the same monotonic clock."""
    import math

    active = None
    last = None
    covered = False
    final = False
    for line in log.splitlines():
        token, action, *args = line.split()
        t = float(token)
        check(
            not final and math.isfinite(t) and (last is None or t >= last),
            "Unordered guard log",
        )
        if active is not None:
            check(t - last <= 2, "Missing awake samples")
        last = t
        if action == "acquired":
            check(active is None, "Duplicate acquisition")
            active = t
            sampled = False
        elif action == "status":
            check(active is not None and args == ["2"], "Unexpected GFXOFF state")
            sampled = True
        elif action == "released":
            check(active is not None and sampled, "Missing guard evidence")
            covered |= active <= start < end <= t
            active = None
        else:
            check(
                action == "final" and args == ["1"] and active is None,
                "GFXOFF restoration not confirmed",
            )
            final = True
    check(final and covered, "Guard did not cover the entire interval")


def analyze(rows, idle=False, cpu=False, target=0):
    check(not any("error" in r for r in rows), "Browser error")
    check(sum(r.get("done") is True for r in rows) == 1, "Incomplete run")
    check(
        any(
            (r.get("width"), r.get("height"), r.get("samples")) == (3840, 2160, 4)
            for r in rows
        ),
        "Wrong resolution or MSAA",
    )
    gaps = [r for r in rows if "gap" in r]
    expected = (
        [0, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 5, 5, 4, 6, 8]
        if idle
        else [0, 1, 1, 2, 1, 3, 1, 0, 2, 1, 4, 1, 2, 0, 1, 1]
    )
    check(
        [r["gap"] for r in gaps] == expected,
        "Missing or reordered stimulus",
    )
    (start,) = [r for r in rows if "start" in r]
    (end,) = [r for r in rows if "end" in r]
    check(
        start["start"] == end["end"] == ("cpu" if cpu else "base")
        and start.get("target", 0) == target,
        "Wrong workload or speed",
    )
    if cpu:
        checks = [r for r in rows if "phase" in r]
        check(
            any(r.get("native") for r in rows)
            and len(checks) == 8
            and all(r["mode"] == "cpu" and r["diff"] == r["max"] == 0 for r in checks)
            and end["stats"]["removed"] > 0
            and end["stats"]["hits"] > 0,
            "CPU or ANGLE optimization missing or mismatched",
        )
    else:
        check(not any(r.get("native") for r in rows), "Unexpected shader activation")
    presented = set()
    for row in rows:
        if "present" in row:
            hi, lo, ns, *_ = map(
                int, row["present"].split(".presented(")[1].split(")")[0].split(",")
            )
            presented.add((hi << 32) + lo + ns * 1e-9)
    out = []
    for idx, (start, stop) in enumerate(zip(gaps, gaps[1:] + [end])):
        # Leave room for queued work and the next animation callback gap.
        a = start["time"] + 0.35
        b = stop["time"] - stop.get("delay", 0) / 1000 - 0.1
        stamps = sorted(t for t in presented if a <= t < b)
        sensors = [r for r in rows if a <= r["time"] < b and "ppt" in r]
        check(
            b - a > 1
            and len(stamps) > 2
            and len(sensors) >= 5
            and stop["frames"] > start["frames"],
            "Sparse window",
        )

        def mean(field):
            return statistics.mean(r[field] for r in sensors)

        out.append(
            dict(
                index=idx,
                gap=start["gap"],
                delay_ms=start["delay"],
                fps=(len(stamps) - 1) / (stamps[-1] - stamps[0]),
                watts=mean("ppt"),
                mhz=mean("mhz"),
                tctl=mean("temp"),
            )
        )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("logs", type=Path, nargs="+")
    p.add_argument("--idle-gaps", action="store_true")
    p.add_argument("--guard-log", type=Path)
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--target", type=int, default=0, choices=(0, 12))
    args = p.parse_args()
    for log in args.logs:
        rows = [json.loads(l) for l in log.read_text().splitlines()]
        windows = analyze(rows, args.idle_gaps, args.cpu, args.target)
        if args.guard_log:
            check_guard(
                args.guard_log.read_text(),
                next(r["time"] for r in rows if "gap" in r),
                next(r["time"] for r in rows if "end" in r),
            )
        print(log.name, "index gap delay_ms fps watts mhz tctl")
        for w in windows:
            print(*[round(v, 2) for v in w.values()])
        print(
            "Min/median/max window FPS",
            *[
                round(fn(w["fps"] for w in windows), 2)
                for fn in (min, statistics.median, max)
            ]
        )
