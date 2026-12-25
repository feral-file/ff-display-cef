"""Exercise the compiled comparator without a browser or third-party data."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class VideoAlignment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        src = Path(__file__).with_name("compare_video_frames.cc").resolve()
        subprocess.run([os.environ.get("CXX", "c++"), "-O2", "-std=c++20",
                        "-Wall", "-Wextra", "-Werror", src, "-o", cls.root / "check"],
                       check=True)

    def setUp(self):
        self.frame = bytes([30, 60, 90]) * (108 * 108)
        self.other = bytes([120, 160, 200]) * (108 * 108)
        self.clip = self.root / "clip.rgb"
        self.clip.write_bytes(self.frame + self.other)
        self.ppm("a", self.frame)
        self.ppm("b", self.other)

    def ppm(self, name, frame, border=0):
        # One extra row, outside the region used to identify video frames.
        data = bytes([border]) * 324 + frame
        (self.root / name).write_bytes(b"P6\n108 109\n255\n" + data)

    def check(self, manifest, status):
        result = subprocess.run(["./check", "clip.rgb", "0", "1", "108"],
                                input=manifest, text=True, capture_output=True,
                                cwd=self.root)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout

    def test_different_video_frames_are_not_a_visual_failure_or_pass(self):
        self.check("4 A a\n4 B b", 2)

    def test_different_animation_steps_are_not_paired(self):
        self.check("4 A a\n12 B a", 2)

    def test_order_is_irrelevant(self):
        result = self.check("4 A a\n4 A b\n4 B b\n4 B a", 0)
        self.assertIn("compared=2 failed=0", result)

    def test_duplicate_does_not_hide_an_error_outside_video(self):
        self.ppm("c", self.frame, 1)
        result = self.check("4 A a\n4 B a\n4 B c", 1)
        self.assertIn("changed_pixels=108/", result)

    def test_one_channel_inside_video(self):
        self.ppm("c", bytes([31]) + self.frame[1:])
        result = self.check("4 A a\n4 B c", 1)
        self.assertIn("changed_pixels=1/", result)

    def test_ambiguous_video(self):
        self.clip.write_bytes(self.frame * 2)
        self.assertIn("ambiguous=2", self.check("4 A a\n4 B a", 2))

    def test_reject_uncovered_step(self):
        self.check("4 A a\n4 B a\n12 B b", 2)

    def test_truncated_capture(self):
        (self.root / "b").write_bytes(b"P6\n108 109\n255\n")
        self.check("4 A a\n4 B b", 2)


if __name__ == "__main__":
    unittest.main()
