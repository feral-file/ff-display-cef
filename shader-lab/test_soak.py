import unittest
from gaps import analyze
from soak import fixed_ceiling, metrics, sweep, timing, timestamps


def playback():
    sensors = [
        dict(time=i / 10, ppt=15, temp=68, mhz=2000, busy=80, throttle=2)
        for i in range(300)
    ]
    feedback = []
    for i in range(360):
        sec, rem = divmod(i, 12)
        feedback.append(
            dict(
                present=f"wp_presentation_feedback#1.presented(0, {sec}, {round(rem*1e9/12)}, 0)"
            )
        )
    return (
        [dict(start="base", time=0, target=12)]
        + sensors
        + feedback
        + [dict(end="base", time=30, elapsed=30000, fps=12)]
    )


class SoakTests(unittest.TestCase):
    def test_duplicate_feedback_is_one_presentation(self):
        rows = playback()
        result = timing(rows + [rows[-2]], "stock", 12, 30)
        self.assertAlmostEqual(result["fps"], 12)
        self.assertEqual(result["presents"], 360)
        self.assertAlmostEqual(result["joules"], 1.25)
        self.assertEqual(result["thermal"], 0)
        self.assertEqual(len(result["bins"]), 3)

    def test_six_refresh_intervals_at_constant_mean_fps(self):
        rows = playback()
        pts = timestamps(rows)
        self.assertEqual(metrics(rows, pts, 0, 30)["six_or_more_pct"], 0)
        pts[1] += 1 / 60
        result = metrics(rows, pts, 0, 30)
        self.assertAlmostEqual(result["fps"], 12)
        self.assertAlmostEqual(result["six_or_more_pct"], 100 / 359)

    def test_distinguish_thermal_flags_from_power_flags(self):
        rows = playback()
        for i, mask in enumerate([2, 8, 16, 32, 64, 128, 512, 1024, 4096], 1):
            rows[i]["throttle"] = mask
        out = metrics(rows, timestamps(rows), 0, 30)
        self.assertEqual((out["thermal"], out["prochot"]), (3, 2))
        self.assertEqual((out["fppt"], out["sppt"]), (292, 1))

    def test_clock_coverage(self):
        log = "1 manual 200 1800\n31 auto 200 2200"
        self.assertEqual(fixed_ceiling(log, 2, 30), 1800)
        for bad in (
            log.replace("1800", "2200"),
            log.replace("2200", "1800"),
            log.replace("auto", "manual"),
            log.replace("31", "29"),
            log.replace("31", "inf"),
            log.splitlines()[0],
        ):
            with self.assertRaises(ValueError):
                fixed_ceiling(bad, 2, 30)

    def test_optional_dimm(self):
        rows = playback()
        for r in rows:
            if "ppt" in r:
                r["dimm"] = 61
        result = metrics(rows, timestamps(rows), 0, 30)
        self.assertAlmostEqual(result["dimm"], 61)
        self.assertEqual(result["dimm_peak"], 61)
        del rows[2]["dimm"]
        with self.assertRaises(ValueError):
            metrics(rows, timestamps(rows), 0, 30)

    def test_incomplete_or_mislabeled_timing(self):
        rows = playback()
        for mode, target, seconds in [
            ("cpu", 12, 30),
            ("stock", 0, 30),
            ("stock", 12, 180),
        ]:
            with self.assertRaises(ValueError):
                timing(rows, mode, target, seconds)
        with self.assertRaises(ValueError):
            timing(rows[:55] + rows[70:], "stock", 12, 30)

    def test_guarded_playback_requires_full_coverage(self):
        rows = playback()
        rows[0].update(start="cpu")
        stats = dict(removed=5, forecasts=0, prefetched=0, hits=4, draws=7)
        rows[-1].update(end="cpu", stats=stats)
        rows.append(dict(native=True))
        for phase in [0, 0.0713, 0.25, 0.371, 0.5, 0.602, 0.75, 0.956]:
            rows.append(dict(mode="cpu", phase=phase, diff=0, max=0, stats=stats))
        samples = "".join(f"{i} status 2\n" for i in range(31))
        log = "-1 acquired\n" + samples + "31 released\n32 final 1"
        self.assertAlmostEqual(timing(rows, "combined", 12, 30, log)["fps"], 12)
        for bad in (None, log.replace("10 status 2", "10 status 0")):
            with self.assertRaises(ValueError):
                timing(rows, "combined", 12, 30, bad)
        stats["hits"] = 0
        with self.assertRaises(ValueError):
            timing(rows, "combined", 12, 30, log)

    def test_paced_gap_measurement(self):
        stats = dict(hits=1, removed=1)
        rows = [
            dict(width=3840, height=2160, samples=4),
            dict(start="cpu", target=12, native=True),
        ]
        rows += [dict(mode="cpu", phase=i, diff=0, max=0) for i in range(8)]
        for i, gap in enumerate([0, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 5, 5, 4, 6, 8]):
            rows.append(dict(gap=gap, time=i * 2, delay=gap * 17, frames=i * 24))
        for i in range(32 * 12):
            sec, rem = divmod(i, 12)
            rows.append(dict(time=i / 12, ppt=21, temp=70, mhz=2200))
            rows.append(
                dict(present=f"x.presented(0,{sec},{round(rem*1e9/12)},0)")
            )
        rows.append(dict(end="cpu", done=True, time=32, frames=384, stats=stats))
        for r in rows:
            r.setdefault("time", 0)
        windows = analyze(rows, idle=True, cpu=True, target=12)
        self.assertEqual(len(windows), 16)
        self.assertAlmostEqual(windows[-1]["fps"], 12)
        with self.assertRaises(ValueError):
            analyze(rows, idle=True, cpu=True)
        rows[3]["diff"] = 1
        with self.assertRaises(ValueError):
            analyze(rows, idle=True, cpu=True, target=12)

    def test_sweep_requires_all_three_paths(self):
        frames = [dict(phase=(i + 0.5) / 48, hash=f"{i:064x}") for i in range(48)]
        stock = [dict(originals=frames, done=True, time=2)]
        rows = [dict(native=True, time=1)]
        rows.extend(
            dict(
                time=1.5,
                phase=x["phase"],
                mode="cpu",
                diff=0,
                max=0,
                stats=dict(removed=1, forecasts=0),
            )
            for x in frames
        )
        rows.extend(stock)
        log = "0 acquired\n0.1 status 2\n1.1 status 2\n2.1 status 2\n3 released\n4 final 1"
        self.assertEqual(sweep(rows, stock, log)["frames"], 48)
        for bad in (
            rows[1:],
            rows[:15] + rows[16:],
            [dict(rows[0], time=-1)] + rows[1:],
        ):
            with self.assertRaises(ValueError):
                sweep(bad, stock, log)
        for i, r in enumerate(rows[1:-1]):
            r["stats"]["reused"] = int(i > 0)
        rgb = dict(composite="1" * 64, nonuniform=True, time=2.2)
        result = sweep(rows + [rgb], stock + [rgb], log, True)
        self.assertEqual(result["reused"], 47)
        for bad in (dict(rgb, nonuniform=False), dict(rgb, composite="2" * 64)):
            with self.assertRaises(ValueError):
                sweep(rows + [bad], stock + [rgb], log)
        rows[4]["stats"]["reused"] = 0
        with self.assertRaises(ValueError):
            sweep(rows, stock, log, True)
        rows[10]["diff"] = 1
        with self.assertRaises(ValueError):
            sweep(rows, stock, log)


if __name__ == "__main__":
    unittest.main()
