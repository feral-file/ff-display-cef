"""Offline test of ordered, fixed-cadence delivery using native presentation data."""

import argparse
import json
from pathlib import Path
from statistics import mean


def ticks(metrics, start_ns, seconds, fps):
    w = metrics["waylandPresentation"]
    if not (
        w["available"]
        and w["clockId"] == 1
        and w["clockSampleValid"]
        and not w["omitted"]
        and not w["truncatedTimestamps"]
        and not metrics["browserFeedbackFallbacks"]
    ):
        raise ValueError("Incomplete presentation feedback or wrong time base")
    refresh = w["refreshNanoseconds"]
    if refresh <= 0 or fps <= 0 or seconds < 10 or start_ns < 0:
        raise ValueError("Invalid timing parameters")
    step = round(1e9 / (refresh * fps))
    if step < 2 or abs(step * refresh * fps - 1e9) > 10000:
        raise ValueError("Target must divide the fixed refresh rate")
    end = start_ns + seconds * 10**9
    pts = [t for t in w["changedTimestampsNs"] if start_ns <= t < end]
    if len(pts) < 3 or pts[0] - start_ns >= 1e9 or end - pts[-1] >= 1e9:
        raise ValueError("Incomplete trace window")
    raw = [(t - pts[0]) / refresh for t in pts]
    slots = list(map(round, raw))
    if any(abs(x - y) > 0.1 for x, y in zip(raw, slots)) or any(
        b <= a for a, b in zip(slots, slots[1:])
    ):
        raise ValueError("Expected ordered fixed-refresh presentations")
    return slots, step


def replay(slots, step, delay):
    """One waiting frame. Release before accepting another at the same tick."""
    if not 0 <= delay < step:
        raise ValueError("Startup delay must be shorter than one target period")
    holds = [slots[0] + delay + i * step - t for i, t in enumerate(slots)]
    # A negative hold needs a frame before it exists. A hold longer than one
    # target period requires two waiting frames, outside this experiment.
    late = sum(h < 0 for h in holds)
    overflow = sum(h > step for h in holds)
    return dict(
        delay=delay,
        late=late,
        overflow=overflow,
        feasible=not (late or overflow),
        max_hold=max(holds) if not (late or overflow) else None,
        mean_hold=mean(holds) if not (late or overflow) else None,
    )


def analyze(metrics, start_ns, seconds, fps):
    slots, step = ticks(metrics, start_ns, seconds, fps)
    offsets = [t - i * step for i, t in enumerate(slots)]
    # Re-anchor after every possible first frame with ten seconds of
    # subsequent feedback. The remaining offsets must fit in a single period
    # ending at the delayed anchor. Track suffix extrema in a backward pass.
    starts = [t for t in slots if t + 10 * fps * step <= slots[-1]]
    candidates = []
    for delay in range(min(step, 3)):
        trial = replay(slots, step, delay)
        low = high = offsets[-1]
        failures = 0
        for i in reversed(range(len(offsets))):
            low, high = min(low, offsets[i]), max(high, offsets[i])
            if i < len(starts):
                anchor = offsets[i] + delay
                failures += high > anchor or anchor - low > step
        trial["failed_restarts"] = failures
        candidates.append(trial)
    return dict(
        frames=len(slots),
        step=step,
        drift=offsets[-1],
        late_intervals=sum(y - x > step for x, y in zip(slots, slots[1:])),
        restarts=len(starts),
        trials=candidates,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--start-ns", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--fps", type=int, default=12)
    args = parser.parse_args()
    result = analyze(
        json.loads(args.metrics.read_text()), args.start_ns, args.seconds, args.fps
    )
    print(json.dumps(result, allow_nan=False))
