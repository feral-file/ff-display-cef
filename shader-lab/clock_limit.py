"""Bounded Rembrandt lab test. Lower only the graphics clock ceiling."""

import argparse
from contextlib import ExitStack, contextmanager
import fcntl
from pathlib import Path
import signal
import os
import select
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


def follow(clock, ceiling, fd, deadline, stopping):
    """Renew on paced frames only. Lost connection or silence releases the GPU."""
    expiry = 0.0
    held = False
    samples = []
    retry = 0.0
    sample_at = time.monotonic()
    with ExitStack() as lease:
        while not stopping() and time.monotonic() < deadline:
            # Keep samples independent of submission times. Always sampling
            # shortly after a swap can hide the idle part of every frame.
            wait = max(0.0, sample_at - time.monotonic())
            readable, _, _ = select.select([fd], [], [], wait)
            if readable:
                data = os.read(fd, 4096)
                if not data or data.strip(b"01"):
                    return
                expiry = time.monotonic() + 0.3 if data.endswith(b"1") else 0.0
            requested = time.monotonic() < expiry
            now = time.monotonic()
            due = now >= sample_at
            if due:
                sample_at = now + 0.037
            if not requested:
                samples.clear()
            elif now >= retry and due:
                busy = int((clock.device / "gpu_busy_percent").read_text())
                if not 0 <= busy <= 100:
                    return
                samples.append((now, busy))
                while samples and samples[0][0] < now - 1.5:
                    samples.pop(0)
            ready = len(samples) >= 10 and now - samples[0][0] >= 1
            busy_mean = sum(v for _, v in samples) / max(len(samples), 1)
            if not held:
                requested = requested and ready and busy_mean < 90 and now >= retry
            elif ready and busy_mean >= 97:
                requested = False
            if requested and not held:
                lease.enter_context(clock.limited(ceiling))
            elif held and not requested:
                lease.close()
                samples.clear()
                retry = now + 10
            held = requested


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, required=True)
    parser.add_argument("--mhz", type=int, required=True)
    parser.add_argument("--follow", action="store_true", help="Read native host demand from stdin")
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
        if args.follow:
            follow(clock, args.mhz, 0, time.monotonic() + args.seconds, lambda: stop)
            return
        with clock.limited(args.mhz):
            end = time.monotonic() + args.seconds
            while not stop and time.monotonic() < end:
                time.sleep(0.1)


if __name__ == "__main__":
    main()
