import unittest

from replay import analyze, replay


def trace(slots):
    return dict(
        browserFeedbackFallbacks=0,
        waylandPresentation=dict(
            available=True,
            clockId=1,
            clockSampleValid=True,
            omitted=0,
            truncatedTimestamps=0,
            refreshNanoseconds=16666666,
            changedTimestampsNs=[round(t * 1e9 / 60) for t in slots],
        ),
    )


class ReplayTests(unittest.TestCase):
    def test_small_jitter_and_restart_positions(self):
        slots = [5 * i for i in range(360)]
        slots[20] -= 1
        slots[40] += 1
        out = analyze(trace(slots), 0, 30, 12)
        self.assertEqual(out["late_intervals"], 2)
        self.assertEqual(out["drift"], 0)
        zero, one, two = out["trials"]
        self.assertEqual(zero["late"], 1)
        self.assertTrue(one["feasible"])
        self.assertEqual(one["max_hold"], 2)
        self.assertEqual(one["failed_restarts"], 1)
        self.assertEqual(two["failed_restarts"], 0)
        for t in out["trials"]:
            failures = sum(
                not replay(slots[i:], 5, t["delay"])["feasible"]
                for i in range(out["restarts"])
            )
            self.assertEqual(t["failed_restarts"], failures)

    def test_insufficient_throughput_and_buffer(self):
        slow = analyze(trace(range(0, 1800, 6)), 0, 30, 12)
        self.assertTrue(all(t["late"] for t in slow["trials"]))
        self.assertTrue(replay([0, 5, 6], 5, 1)["feasible"])
        self.assertEqual(replay([0, 5, 6], 5, 2)["overflow"], 1)

    def test_bad_evidence(self):
        m = trace(range(0, 1800, 5))
        for key, value in (("omitted", 1), ("clockId", 0), ("refreshNanoseconds", 0)):
            broken = dict(m, waylandPresentation=dict(m["waylandPresentation"]))
            broken["waylandPresentation"][key] = value
            with self.assertRaises(ValueError):
                analyze(broken, 0, 30, 12)
        with self.assertRaises(ValueError):
            analyze(m, 0, 30, 13)
        m["waylandPresentation"]["changedTimestampsNs"][1] = 0
        with self.assertRaises(ValueError):
            analyze(m, 0, 30, 12)
