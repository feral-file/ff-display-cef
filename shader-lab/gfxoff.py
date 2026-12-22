"""Bounded FF1 lab workaround for slow GPU service after a graphics idle gap.

Run separately from the unprivileged CEF process. Never run a browser as root.
The AMDGPU inhibit is reference counted and device-wide.
"""

import argparse
import fcntl
from pathlib import Path
import signal
import struct
import time


def read_word(path):
    with path.open("rb", buffering=0) as f:
        return struct.unpack("=I", f.read(4))[0]


def write_word(path, value):
    with path.open("wb", buffering=0) as f:
        if f.write(struct.pack("=I", value)) != 4:
            raise OSError("Incomplete GFXOFF request")


class Guard:
    def __init__(self, control, read=read_word, write=write_word):
        self.control = control
        self.read = read
        self.write = write
        self.held = False
        self.high = self.low = 0

    def release(self):
        if self.held:
            self.write(self.control, 1)
            self.held = False
            print(time.monotonic(), "released", flush=True)
        self.high = self.low = 0

    def acquire(self):
        if not self.held and self.read(self.control) == 1:
            self.write(self.control, 0)
            self.held = True
            if self.read(self.control) != 0:
                raise RuntimeError("GFXOFF inhibit not confirmed")
            print(time.monotonic(), "acquired", flush=True)

    def sample(self, busy):
        if not 0 <= busy <= 100:
            raise ValueError("Invalid busy counter")
        self.high = self.high + 1 if busy >= 90 else 0
        self.low = self.low + 1 if busy < 60 else 0
        if self.high >= 5:
            self.acquire()
        if self.held and self.low >= 10:
            self.release()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds", type=int, required=True)
    p.add_argument("--card", type=int, default=1)
    p.add_argument(
        "--verify-awake",
        action="store_true",
        help="Hold through low-occupancy pixel readbacks for up to 180 seconds",
    )
    args = p.parse_args()
    if args.verify_awake and args.seconds > 180:
        p.error("Verification must be bounded to three minutes")
    if not 1 <= args.seconds <= 3600 or args.card < 0:
        p.error("Use a positive duration up to one hour and a valid card")
    base = Path(f"/sys/class/drm/card{args.card}/device")
    pci = tuple((base / name).read_text().strip() for name in ("vendor", "device"))
    if pci != ("0x1002", "0x1681"):
        raise SystemExit("Expected the tested Rembrandt GPU")
    control = Path(f"/sys/kernel/debug/dri/{args.card}/amdgpu_gfxoff")
    status = control.with_name("amdgpu_gfxoff_status")
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stop)
    with control.open("rb", buffering=0) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if read_word(control) != 1:
            raise SystemExit("GFXOFF already inhibited")
        guard = Guard(control)
        deadline = time.monotonic() + args.seconds
        next_check = 0
        try:
            if args.verify_awake:
                guard.acquire()
                if not guard.held:
                    raise RuntimeError("Could not acquire verification guard")
            while not stopping and time.monotonic() < deadline:
                if not args.verify_awake:
                    guard.sample(int((base / "gpu_busy_percent").read_text()))
                if guard.held and time.monotonic() >= next_check:
                    value = read_word(status)
                    print(time.monotonic(), "status", value, flush=True)
                    if value != 2:
                        raise RuntimeError("Graphics engine is not awake")
                    next_check = time.monotonic() + 1
                time.sleep(0.2)
        finally:
            guard.release()
            time.sleep(0.5)
            final = read_word(control)
            print(time.monotonic(), "final", final, flush=True)
            if final != 1:
                # Another client may hold a reference. Never release twice.
                raise RuntimeError("GFXOFF re-enable not confirmed")


if __name__ == "__main__":
    main()
