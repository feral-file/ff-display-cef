"""Exercise the decision to accept or reject an isolated p5 capture."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class CaptureChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.metrics = dict(pointers=0, reused=0, uploads=0, paired=0)
        self.frames = [
            dict(index=i, w=3840, h=2160, hash=f"{i:064x}") for i in range(8)
        ]
        self.rows = [
            dict(start="p5"),
            dict(metrics=self.metrics),
            dict(end="p5"),
            dict(frames=self.frames, done=True),
            dict(composite="b" * 64),
        ]
        self.write("stock", self.rows)
        self.rows.append(dict(marker="FF_BIND_CACHE: array"))

    def write(self, name, rows):
        (self.path / name).write_text("".join(json.dumps(r) + "\n" for r in rows))

    def check(self, mode, error=None, stock="stock"):
        self.write("run", self.rows)
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("check-canvas.py")),
                mode,
                str(self.path / "run"),
                "--stock",
                str(self.path / stock),
            ],
            capture_output=True,
            text=True,
        )
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_require_separate_stock_capture(self):
        self.check("normal")
        self.check("normal", "independent", stock="run")
        self.write("marked", self.rows)
        self.check("normal", "stock activation", stock="marked")

    def test_check_cache_in_both_directions(self):
        self.check("cache", "Missing layout cache hits")
        self.metrics.update(pointers=20, reused=18)
        self.check("cache")
        self.check("normal", "Unexpected layout cache")
        self.metrics.update(uploads=7, paired=7)
        self.rows.append(dict(marker="FF_QUAD_COPY: converted"))
        self.check("share-cache")
        self.check("share", "Unexpected layout cache")

    def test_check_transfer_and_rejection(self):
        self.metrics.update(uploads=7, paired=6)
        self.check("share", "Unpaired upload")
        self.metrics.update(paired=7)
        self.check("share", "Expected conversion")
        self.rows.append(dict(marker="FF_QUAD_COPY: converted"))
        self.check("share")
        self.rows.append(dict(marker="FF_QUAD_REJECT: no GPU transfer"))
        self.check("share", "Rejected command")

    def test_require_both_readbacks(self):
        self.rows[4]["composite"] = "c" * 64
        self.check("normal", "Compositor changed")
        self.rows[4]["composite"] = "b" * 64
        self.frames[7]["hash"] = "a" * 64
        self.check("normal", "Resolved RGBA changed")
        self.frames.pop()
        self.check("normal", "Incomplete frame set")


if __name__ == "__main__":
    unittest.main()
