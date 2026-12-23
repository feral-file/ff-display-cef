import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from clock_limit import Clock, table


class TestClock(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.device = Path(root.name)
        self.clock = Clock(self.device)
        for key, value in (("vendor", "0x1002"), ("device", "0x1681")):
            (self.device / key).write_text(value)
        self.clock.mode.write_text("auto")
        self.clock.od.write_text(table(2200) + "\0")

    def test_declines_other_settings_before_writing(self):
        for invalid in (1600, 1799, 1800.0, 2200, 2250):
            with self.assertRaises(ValueError), self.clock.limited(invalid):
                self.fail()
        for filename, value in (
            ("pp_od_clk_voltage", table(2200) + " OTHER"),
            ("pp_od_clk_voltage", table(1950)),
            ("power_dpm_force_performance_level", "manual"),
            ("device", "0xffff"),
        ):
            path = self.device / filename
            previous = path.read_text()
            path.write_text(value)
            with self.assertRaises(RuntimeError), self.clock.limited(1800):
                self.fail()
            self.assertEqual(path.read_text(), value)
            path.write_text(previous)
        self.clock.verify("auto", 2200)

    def test_restore_after_failure(self):
        def commit(cmd):
            if cmd == "r":
                self.clock.od.write_text(table(2200))
            else:
                self.assertEqual(cmd, "s 1 1800")
                self.clock.od.write_text(table(1800))

        self.clock.commit = Mock(side_effect=commit)
        with self.assertRaises(TimeoutError), self.clock.limited(1800):
            self.clock.verify("manual", 1800)
            raise TimeoutError
        self.clock.verify("auto", 2200)

    def test_commit_failure_still_attempts_reset_and_auto(self):
        self.clock.commit = Mock(side_effect=OSError)
        with self.assertRaises(OSError), self.clock.limited(1800):
            self.fail()
        self.clock.commit.assert_called_with("r")
        self.assertEqual(self.clock.mode.read_text().strip(), "auto")
