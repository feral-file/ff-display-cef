"""Check stock and lab WebGL readbacks from the fallback fixture pair."""

import json
import argparse
from pathlib import Path


def frames(path, expect_export=False):
    rows = list(map(json.loads, Path(path).read_text().splitlines()))
    if any(row.get("native") or row.get("error") for row in rows):
        raise ValueError(f"Unexpected specialization or error in {path}")
    if any(row.get("preserved_msaa") for row in rows) != expect_export:
        raise ValueError(f"Unexpected MSAA export activation in {path}")
    results = [row["frames"] for row in rows if row.get("done")]
    if len(results) != 1 or [r["index"] for r in results[0]] != list(range(8)):
        raise ValueError(f"Incomplete readback in {path}")
    if any(r.get("diff", 0) for r in results[0]):
        raise ValueError(f"Post-presentation mismatch in {path}")
    return results[0]


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--preserved-msaa", action="store_true")
parser.add_argument("stock")
parser.add_argument("lab")
args = parser.parse_args()
stock, lab = frames(args.stock), frames(args.lab, args.preserved_msaa)
if args.preserved_msaa and (
    len({r["hash"] for r in stock}) != 8
    or any((r["w"], r["h"]) != (3840, 2160) for r in stock)
):
    raise SystemExit("Expected eight distinct 4K frames")
if stock != lab:
    raise SystemExit("Readback mismatch")
print(
    f'{len(stock)} matching frames at {stock[0]["w"]}x{stock[0]["h"]}, {len({r["hash"] for r in stock})} distinct'
)
