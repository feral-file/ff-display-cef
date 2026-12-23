"""Bounded Rembrandt lab test. Lower only the graphics clock ceiling."""

import argparse
from contextlib import contextmanager
import fcntl
from pathlib import Path
import signal
import time


def table(ceiling):
    return f"OD_SCLK: 0: 200Mhz 1: {ceiling}Mhz OD_RANGE: SCLK: 200Mhz 2200Mhz"


class Clock:
    def __init__(self, device):
        self.device = device
        self.mode = device / "power_dpm_force_performance_level"
        self.od = device / "pp_od_clk_voltage"

    def verify(self, mode, ceiling):
        actual = " ".join(self.od.read_text().replace("\0", "").split())
        if self.mode.read_text().strip() != mode or actual != table(ceiling):
            raise RuntimeError("Unexpected clock mode or range")

    def commit(self, command):
        self.od.write_text(command + "\n")
        self.od.write_text("c\n")

    @contextmanager
    def limited(self, ceiling):
        if ceiling not in range(1750, 2150, 50) or type(ceiling) is not int:
            raise ValueError("Unsupported test ceiling")
        pci = tuple((self.device / k).read_text().strip() for k in ("vendor", "device"))
        if pci != ("0x1002", "0x1681"):
            raise RuntimeError("Expected FF1 Rembrandt")
        self.verify("auto", 2200)
        self.mode.write_text("manual\n")
        try:
            self.commit(f"s 1 {ceiling}")
            self.verify("manual", ceiling)
            print(time.monotonic(), "manual", 200, ceiling, flush=True)
            yield
        finally:
            try:
                self.commit("r")
            finally:
                self.mode.write_text("auto\n")
            self.verify("auto", 2200)
            print(time.monotonic(), "auto", 200, 2200, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, required=True)
    parser.add_argument("--mhz", type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 300:
        parser.error("Duration must be between 1 and 300 seconds")
    stop = False

    def finish(*_):
        nonlocal stop
        stop = True

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, finish)
    clock = Clock(Path("/sys/class/drm/card1/device"))
    with clock.od.open("rb", buffering=0) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with clock.limited(args.mhz):
            end = time.monotonic() + args.seconds
            while not stop and time.monotonic() < end:
                time.sleep(0.1)


if __name__ == "__main__":
    main()
