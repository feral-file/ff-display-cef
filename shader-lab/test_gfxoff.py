"""Guard behavior with a fake driver. No debugfs access needed."""

import unittest

from gaps import check_guard
from gfxoff import Guard


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.state = 1

        def write(_, value):
            self.writes.append(value)
            self.state = value

        self.guard = Guard(None, lambda _: self.state, write)

    def feed(self, values):
        for v in values:
            self.guard.sample(v)

    def test_idle_and_short_bursts(self):
        self.feed([0, 90, 100, 91, 95, 89] * 6)
        self.guard.release()
        self.assertEqual([], self.writes)

    def test_refcount_balanced(self):
        self.feed([90] * 10 + [0] * 9 + [60] + [0] * 9)
        self.assertEqual([0], self.writes)
        self.guard.sample(0)
        self.assertEqual([0, 1], self.writes)
        self.feed([100] * 7)
        self.guard.release()
        self.guard.release()
        self.assertEqual([0, 1, 0, 1], self.writes)

    def test_other_owner(self):
        self.state = 0
        self.feed([100] * 10 + [10] * 10)
        self.guard.release()
        self.assertEqual([], self.writes)

    def test_failed_write_has_no_release(self):
        def fail(_, value):
            raise OSError("denied")

        self.guard.write = fail
        with self.assertRaises(OSError):
            self.guard.acquire()
        self.guard.release()
        self.assertFalse(self.guard.held)

    def test_missing_confirmation_balanced(self):
        self.guard.read = lambda _: 1
        with self.assertRaises(RuntimeError):
            self.guard.acquire()
        self.guard.release()
        self.assertEqual([0, 1], self.writes)

    def test_guard_coverage(self):
        log = "1 acquired\n1.1 status 2\n2.1 status 2\n3 released\n4 final 1"
        check_guard(log, 1.5, 2.9)
        for invalid in [
            log.replace("status 2", "status 0"),
            log.replace("final 1", "final 0"),
            log.split("4 final")[0],
            log.replace("3 released", "5 released"),
        ]:
            with self.assertRaises(ValueError):
                check_guard(invalid, 1.5, 2.9)
        with self.assertRaises(ValueError):
            check_guard(log, 0, 2.9)


if __name__ == "__main__":
    unittest.main()
