"""Check stock and lab WebGL readbacks from the fallback fixture pair."""

import json
import sys
from pathlib import Path


def frames(path):
    rows = list(map(json.loads, Path(path).read_text().splitlines()))
    if any(row.get("native") or row.get("error") for row in rows):
        raise ValueError(f"Unexpected specialization or error in {path}")
    results = [row["frames"] for row in rows if row.get("done")]
    if len(results) != 1 or [r["index"] for r in results[0]] != list(range(8)):
        raise ValueError(f"Incomplete readback in {path}")
    return results[0]


stock, lab = map(frames, sys.argv[1:])
if stock != lab:
    raise SystemExit("Readback mismatch")
print(
    f'{len(stock)} matching frames at {stock[0]["w"]}x{stock[0]["h"]}, {len({r["hash"] for r in stock})} distinct'
)
