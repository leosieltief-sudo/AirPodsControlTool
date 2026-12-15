#!/usr/bin/env python3
"""Feeds device firmware to the WSL kernel through the firmware loader's sysfs fallback.

The AirPods Control WSL kernel has no firmware built in (the MediaTek licence forbids shipping it inside the kernel),
and the kernel's direct loader looks in the VM's root namespace, not in this distribution's /lib/firmware. With
CONFIG_FW_LOADER_USER_HELPER and kernel.firmware_config.force_sysfs_fallback=1 every request_firmware() that finds no
file shows up as /sys/class/firmware/<name with '/' as '!'>/; this module answers such requests with the files of the
distribution's own linux-firmware-mediatek package (zstd-compressed on Alpine) and aborts requests it cannot answer, so
the kernel does not wait for the 60 s loader timeout.

    python3 fwload.py --watch SECONDS     serve requests for up to SECONDS (bridge.sh runs this during attach)
    python3 fwload.py --enable            only switch the sysfs fallback on
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import time

SYSFS = "/sys/class/firmware"
FALLBACK_SYSCTL = "/proc/sys/kernel/firmware_config/force_sysfs_fallback"
FW_ROOTS = ("/lib/firmware", "/usr/lib/firmware")


def enable_fallback(path=FALLBACK_SYSCTL):
    """Turns the sysfs fallback on. Returns None, or an error string (kernel without CONFIG_FW_LOADER_USER_HELPER)."""
    try:
        with open(path, "w") as f:
            f.write("1")
        return None
    except OSError as e:
        return "firmware sysfs fallback unavailable (%s): %s" % (path, e)


def _zstd_decompress(blob):
    try:
        from compression import zstd   # Python 3.14+
        return zstd.decompress(blob)
    except ImportError:
        pass
    exe = shutil.which("zstd")
    if exe is None:
        raise RuntimeError("no zstd decompressor (python3 >= 3.14 or the zstd package)")
    return subprocess.run([exe, "-dc"], input=blob, capture_output=True, check=True, timeout=30).stdout


def _xz_decompress(blob):
    import lzma
    return lzma.decompress(blob)


def find_firmware(name, roots=FW_ROOTS):
    """Contents of firmware file `name` (e.g. 'mediatek/BT_RAM_CODE_MT7922_1_1_hdr.bin') or None."""
    if not name or name.startswith("/") or ".." in name.split("/"):
        return None
    for root in roots:
        base = os.path.join(root, name)
        for suffix, unpack in (("", None), (".zst", _zstd_decompress), (".xz", _xz_decompress)):
            p = base + suffix
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    blob = f.read()
                return unpack(blob) if unpack else blob
    return None


def pending(sysfs=SYSFS):
    """Firmware names the kernel is currently waiting for."""
    try:
        entries = os.listdir(sysfs)
    except OSError:
        return []
    return [e.replace("!", "/") for e in entries if os.path.isfile(os.path.join(sysfs, e, "loading"))]


def answer(name, sysfs=SYSFS, roots=FW_ROOTS):
    """Answers one pending request. Returns 'loaded:<bytes>', 'missing' (request aborted) or 'error:<msg>'."""
    d = os.path.join(sysfs, name.replace("/", "!"))
    try:
        data = find_firmware(name, roots)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as e:
        data, err = None, str(e)
    else:
        err = None
    try:
        if data is None:
            with open(os.path.join(d, "loading"), "w") as f:
                f.write("-1")            # abort: the driver gets -ENOENT now instead of after the timeout
            return "error:" + err if err else "missing"
        with open(os.path.join(d, "loading"), "w") as f:
            f.write("1")
        with open(os.path.join(d, "data"), "wb") as f:
            for i in range(0, len(data), 65536):
                f.write(data[i:i + 65536])
        with open(os.path.join(d, "loading"), "w") as f:
            f.write("0")
        return "loaded:%d" % len(data)
    except OSError as e:
        return "error:%s" % e   # the request vanished (timeout/driver gone) while we were answering


class Feeder:
    """Answers firmware requests in a background thread until stopped."""

    def __init__(self, sysfs=SYSFS, roots=FW_ROOTS, interval=0.05, log=None):
        self.sysfs, self.roots, self.interval = sysfs, roots, interval
        self.log = log or (lambda name, outcome: None)
        self.served = []
        self._stop = threading.Event()
        self._thread = None

    def poll_once(self):
        for name in pending(self.sysfs):
            outcome = answer(name, self.sysfs, self.roots)
            self.served.append((name, outcome))
            self.log(name, outcome)

    def _run(self):
        while not self._stop.is_set():
            self.poll_once()
            self._stop.wait(self.interval)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="fwload", daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(2)
            self._thread = None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", type=float, default=0.0)
    ap.add_argument("--enable", action="store_true")
    a = ap.parse_args(argv)
    err = enable_fallback()
    if err:
        print("FWLOAD " + err, flush=True)
        return 1
    if a.watch > 0:
        f = Feeder(log=lambda n, o: print("FWLOAD %s %s" % (n, o), flush=True))
        end = time.monotonic() + a.watch
        while time.monotonic() < end:
            f.poll_once()
            time.sleep(f.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
