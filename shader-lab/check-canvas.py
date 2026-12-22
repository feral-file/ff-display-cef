"""Fail closed on missing evidence, unexpected fallback, or changed output."""

import argparse
import json
import re
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "mode",
    choices=(
        "sweep",
        "positive",
        "negative",
        "scope",
        "pdf",
        "power",
        "normal",
        "cache",
        "share",
        "share-cache",
    ),
)
parser.add_argument("run", type=Path)
parser.add_argument("--stock", type=Path)
parser.add_argument(
    "--guard-log",
    type=Path,
    help="Require an uninterrupted GFXOFF hold throughout this run",
)
args = parser.parse_args()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def load(file):
    rows = list(map(json.loads, file.read_text().splitlines()))
    require(
        not any(
            "error" in row or "FF_QUAD_REJECT" in row.get("marker", "") for row in rows
        ),
        "Rejected command or browser error",
    )
    require(
        sum(row.get("done") is True for row in rows) == 1,
        "Missing or duplicate completion",
    )
    return rows


def one(rows, key):
    values = [row[key] for row in rows if key in row]
    require(len(values) == 1, "Expected exactly one " + key)
    return values[0]


def digest(value):
    return re.fullmatch("[a-f0-9]{64}", value)


def frames(rows):
    data = one(rows, "frames")
    require([item["index"] for item in data] == list(range(8)), "Incomplete frame set")
    require(
        all(
            item["w"] == 3840 and item["h"] == 2160 and digest(item["hash"])
            for item in data
        ),
        "Invalid 4K hashes",
    )
    require(len({item["hash"] for item in data}) == 8, "Repeated frame")
    return data


def baseline():
    require(
        args.stock is not None and not args.stock.samefile(args.run),
        "Supply independent --stock",
    )
    rows = load(args.stock)
    require(
        not any(
            "marker" in row or "native" in row or "preserved_msaa" in row
            for row in rows
        ),
        "Unexpected stock activation",
    )
    return rows


run = load(args.run)
if args.guard_log:
    from gaps import check_guard

    check_guard(
        args.guard_log.read_text(),
        min(r["time"] for r in run),
        max(r["time"] for r in run),
    )
elif args.mode == "power":
    raise SystemExit("Supply --guard-log")
markers = [row["marker"].split(":")[0] for row in run if "marker" in row]
if args.mode == "sweep":
    stock = baseline()
    for rows in (stock, run):
        require(
            (one(rows, "width"), one(rows, "height"), one(rows, "samples"))
            == (3840, 2160, 4),
            "Unexpected rendering setup",
        )
    originals = one(stock, "originals")
    require(
        [entry["phase"] for entry in originals] == [(i + 0.5) / 48 for i in range(48)]
        and all(digest(entry["hash"]) for entry in originals)
        and len({entry["hash"] for entry in originals}) == 48,
        "Incomplete stock sweep",
    )
    require(originals == one(run, "originals"), "Resolved RGBA changed")
elif args.mode in ("positive", "negative", "scope"):
    count = 8 if args.mode == "scope" else 7
    require(
        [(r["phase"], r["diff"]) for r in run if "phase" in r]
        == [(i, 0) for i in range(count)],
        "Missing phase or pixel difference",
    )
    if args.mode == "scope":
        require(
            {"FF_QUAD_COPY", "FF_QUAD_SHARE", "FF_BIND_CACHE"}.issubset(markers),
            "Missing direct or fallback coverage",
        )
    else:
        require(
            markers
            == ["FF_CEF_AUTO_PREDICATE"] * (4 if args.mode == "positive" else 0),
            "Unexpected shader activation",
        )
else:
    stock = baseline()
    a = one(stock, "composite")
    require(digest(a) and a == one(run, "composite"), "Compositor changed")
    if args.mode == "pdf":
        for channel in ("red", "blue"):
            require(one(run, channel) == one(stock, channel) > 100, "PDF color missing")
    else:
        require(
            one(stock, "metrics") == dict(pointers=0, reused=0, uploads=0, paired=0),
            "Unexpected stock activity",
        )
        require(frames(stock) == frames(run), "Resolved RGBA changed")
        if args.mode == "power":
            require(not markers, "Unexpected renderer changes")
        else:
            require("FF_BIND_CACHE" in markers, "No binding reuse")
        require(one(run, "start") == one(run, "end") == "p5", "Missing timing interval")
        m = one(run, "metrics")
        if "cache" in args.mode:
            require(0 < m["reused"] <= m["pointers"], "Missing layout cache hits")
        else:
            require(m["reused"] == m["pointers"] == 0, "Unexpected layout cache")
        if "share" in args.mode:
            require(0 < m["paired"] == m["uploads"], "Unpaired upload")
            require(
                "FF_QUAD_COPY" in markers and "FF_QUAD_SHARE" not in markers,
                "Expected conversion for this p5 fixture",
            )
        else:
            require(
                m["uploads"] == m["paired"] == 0
                and not any(k.startswith("FF_QUAD_") for k in markers),
                "Unexpected paired draw",
            )
print(args.mode, "passed", *markers)
