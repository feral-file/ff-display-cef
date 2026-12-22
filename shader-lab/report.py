"""Summarize native CEF and compositor evidence for a completed lab run."""

import json, sys, statistics as st
from collections import defaultdict

if not __debug__:
    raise RuntimeError("Run with Python assertions enabled")
data = [json.loads(line) for line in open(sys.argv[1])]
assert any(x.get("done") for x in data) and not any("error" in x for x in data)
if sys.argv[2:] == ["--original-only"]:
    assert [x["start"] for x in data if "start" in x] == ["base"]
    assert [x["end"] for x in data if "end" in x] == ["base"]
    assert not any("phase" in x or "native" in x or "originals" in x for x in data)
    assert any(
        x.get("width") == 3840 and x.get("height") == 2160 and x.get("samples") == 4
        for x in data
    )
    cpu = False
    print("Timing only. Verify resolved RGBA separately with check-canvas.py sweep.")
else:
    assert any(x.get("native") for x in data), "missing native activation"
    poses = [x for x in data if "phase" in x]
    cpu = any(x.get("mode") == "cpu" for x in poses)
    sweep = [x["originals"] for x in data if "originals" in x]
    count = 48 if sweep else 8
    if sweep:
        stock = [json.loads(line) for line in open(sys.argv[2])]
        assert not any("error" in x or x.get("native") for x in stock)
        assert sweep == [x["originals"] for x in stock if x.get("done")]
        assert len(sweep) == 1 and len(sweep[0]) == count
        assert len({x["hash"] for x in sweep[0]}) == count
        for run in (stock, data):
            assert any(
                x.get("width") == 3840
                and x.get("height") == 2160
                and x.get("samples") == 4
                for x in run
            )
        if cpu:
            for x in poses:
                if x["mode"] in ("cpu", "neural"):
                    assert x["stats"]["removed"] > 0
                if x["mode"] == "neural":
                    assert x["stats"]["forecasts"] > 0
        print("Stock RGBA hashes matched", count)
    assert len(poses) == count * (3 if cpu else 1)
    for mode in (["guard", "cpu", "neural"] if cpu else ["guard"]):
        phases = {x["phase"] for x in poses if x.get("mode", "guard") == mode}
        assert len(phases) == count
        if sweep:
            assert phases == {x["phase"] for x in sweep[0]}
    assert all(x["diff"] == 0 for x in poses)
    if any("start" in x or "end" in x for x in data):
        arms = ["base", "guard", "paced", "paced", "guard", "base"]
        if cpu:
            arms = ["base", "guard", "cpu", "neural", "neural", "cpu", "guard", "base"]
        if any(x.get("start") == "equalCPU" for x in data):
            arms = ["equalBase", "equalCPU", "equalCPU", "equalBase"]
        elif any(x.get("start") == "equalBase" for x in data):
            arms = [
                "guard",
                "base",
                "equalBase",
                "equalGuard",
                "equalGuard",
                "equalBase",
                "base",
                "guard",
            ]
        assert [x["start"] for x in data if "start" in x] == arms
        assert [x["end"] for x in data if "end" in x] == arms
        assert any(
            x.get("width") == 3840 and x.get("height") == 2160 and x.get("samples") == 4
            for x in data
        )
    print("Matched", len(poses), "poses")
by = defaultdict(list)
for x in data:
    if "start" in x:
        start = x
    if "end" not in x:
        continue
    assert start["start"] == x["end"]
    a, b = start["time"], x["time"]
    sensors = [z for z in data if a <= z["time"] < b and "ppt" in z]
    times = set()
    for z in data:
        if "present" not in z:
            continue
        hi, lo, ns, *_ = map(
            int, z["present"].split(".presented(")[1].split(")")[0].split(",")
        )
        t = (hi << 32) + lo + ns * 1e-9
        if a <= t < b:
            times.add(t)
    t = sorted(times)
    assert len(t) > 1 and sensors
    fps = (len(t) - 1) / (t[-1] - t[0])
    dt = [1000 * (r - l) for l, r in zip(t, t[1:])]
    watts = st.mean(z["ppt"] for z in sensors)
    v = [
        fps,
        x["fps"],
        st.median(dt),
        st.quantiles(dt, n=100)[94],
        watts,
        watts / fps,
        st.mean(z["temp"] for z in sensors),
        st.mean(z["temp"] for z in sensors if z["time"] > b - 10),
        st.mean(z["busy"] for z in sensors),
    ]
    if all("mhz" in z for z in sensors):
        v.append(st.mean(z["mhz"] for z in sensors))
    by[x["end"]].append(v)
    print(x["end"], len(t), len(sensors), *[round(n, 3) for n in v])
print(
    "Mode presentedFPS renderFPS medianMs p95Ms PPT_W J/frame meanC final10sC busyPct"
    + (" meanMHz" if any("mhz" in x for x in data) else "")
)
for k, values in by.items():
    print(k, *[round(st.mean(col), 3) for col in zip(*values)])
if cpu:
    for mode in ("cpu", "neural", "equalCPU"):
        totals = defaultdict(float)
        for row in data:
            if row.get("end") == mode:
                for key, val in row["stats"].items():
                    totals[key] += val
        if not totals:
            continue
        assert totals["draws"] > 0 and totals["removed"] > 0
        print(
            mode,
            "draws",
            int(totals["draws"]),
            "cached",
            int(totals["hits"]),
            "prefetched",
            int(totals["prefetched"]),
            "removed triangles",
            int(totals["removed"] / 3),
        )
        if mode == "neural":
            assert totals["forecasts"] > 0
            print(
                "next-key accuracy",
                {
                    k: round(totals[k] / totals["forecasts"], 5)
                    for k in ("hold", "linear", "network")
                },
            )
