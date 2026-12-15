"""Unit tests for bridge/linux/fwload.py (firmware sysfs fallback feeder). Fake sysfs and firmware trees, no kernel.
Run: python -m unittest discover -s tests/bridge -v"""
import lzma
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "bridge", "linux"))
import fwload  # noqa: E402
import aapd  # noqa: E402

FW_NAME = "mediatek/BT_RAM_CODE_MT7922_1_1_hdr.bin"
BLOB = bytes(range(256)) * 600   # > one 64 KiB write chunk


class Tree:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sysfs = os.path.join(self.tmp.name, "sys")
        self.fw = os.path.join(self.tmp.name, "lib", "firmware")
        os.makedirs(self.sysfs)
        os.makedirs(os.path.join(self.fw, "mediatek"))

    def request(self, name):
        d = os.path.join(self.sysfs, name.replace("/", "!"))
        os.makedirs(d)
        for f in ("loading", "data"):
            open(os.path.join(d, f), "wb").close()
        return d

    def put(self, name, data, suffix=""):
        with open(os.path.join(self.fw, name + suffix), "wb") as f:
            f.write(data)

    def read(self, d, f):
        with open(os.path.join(d, f), "rb") as fh:
            return fh.read()


class FindFirmwareTests(unittest.TestCase):
    def setUp(self):
        self.t = Tree()

    def tearDown(self):
        self.t.tmp.cleanup()

    def test_plain_file(self):
        self.t.put(FW_NAME, BLOB)
        self.assertEqual(fwload.find_firmware(FW_NAME, (self.t.fw,)), BLOB)

    def test_xz_file(self):
        self.t.put(FW_NAME, lzma.compress(BLOB), ".xz")
        self.assertEqual(fwload.find_firmware(FW_NAME, (self.t.fw,)), BLOB)

    def test_zst_file(self):
        # Alpine's python3 has no compression.zstd: the feeder then uses the zstd program (provision --mediatek installs it)
        try:
            from compression import zstd
            packed = zstd.compress(BLOB)
        except ImportError:
            exe = shutil.which("zstd")
            if exe is None:
                self.skipTest("neither compression.zstd nor the zstd program is available")
            packed = subprocess.run([exe, "-c"], input=BLOB, capture_output=True, check=True).stdout
        self.t.put(FW_NAME, packed, ".zst")
        self.assertEqual(fwload.find_firmware(FW_NAME, (self.t.fw,)), BLOB)

    def test_missing(self):
        self.assertIsNone(fwload.find_firmware(FW_NAME, (self.t.fw,)))

    def test_path_escape_rejected(self):
        self.assertIsNone(fwload.find_firmware("../../etc/shadow", (self.t.fw,)))
        self.assertIsNone(fwload.find_firmware("/etc/shadow", (self.t.fw,)))


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.t = Tree()

    def tearDown(self):
        self.t.tmp.cleanup()

    def test_pending_maps_bang_to_slash(self):
        self.t.request(FW_NAME)
        os.makedirs(os.path.join(self.t.sysfs, "timeout_dir_without_loading"))
        self.assertEqual(fwload.pending(self.t.sysfs), [FW_NAME])

    def test_loads_data_and_commits(self):
        d = self.t.request(FW_NAME)
        self.t.put(FW_NAME, BLOB)
        self.assertEqual(fwload.answer(FW_NAME, self.t.sysfs, (self.t.fw,)), "loaded:%d" % len(BLOB))
        self.assertEqual(self.t.read(d, "data"), BLOB)
        self.assertEqual(self.t.read(d, "loading"), b"0")

    def test_missing_file_aborts_request(self):
        d = self.t.request("mediatek/unknown.bin")
        self.assertEqual(fwload.answer("mediatek/unknown.bin", self.t.sysfs, (self.t.fw,)), "missing")
        self.assertEqual(self.t.read(d, "loading"), b"-1")
        self.assertEqual(self.t.read(d, "data"), b"")

    def test_vanished_request_is_an_error_not_a_crash(self):
        self.t.put(FW_NAME, BLOB)
        self.assertTrue(fwload.answer(FW_NAME, self.t.sysfs, (self.t.fw,)).startswith("error:"))

    def test_feeder_poll_once_serves_and_records(self):
        self.t.request(FW_NAME)
        self.t.put(FW_NAME, BLOB)
        seen = []
        f = fwload.Feeder(self.t.sysfs, (self.t.fw,), log=lambda n, o: seen.append((n, o)))
        f.poll_once()
        self.assertEqual(seen, [(FW_NAME, "loaded:%d" % len(BLOB))])
        self.assertEqual(f.served, seen)


class EnableTests(unittest.TestCase):
    def test_enable_writes_one(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "force_sysfs_fallback")
            open(p, "w").close()
            self.assertIsNone(fwload.enable_fallback(p))
            with open(p) as f:
                self.assertEqual(f.read(), "1")

    def test_enable_reports_kernel_without_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("unavailable", fwload.enable_fallback(os.path.join(d, "missing", "force_sysfs_fallback")))


class DaemonFeederTests(unittest.TestCase):
    def test_not_started_without_fallback(self):
        env = {}
        self.assertIsNone(aapd.start_firmware_feeder(enable=lambda: "unavailable", environ=env))
        self.assertNotIn("APC_FWLOAD_RUNNING", env)

    def test_started_and_marked_for_bridge_sh(self):
        class FakeFeeder:
            def __init__(self, log):
                self.started = False

            def start(self):
                self.started = True
                return self
        env = {}
        f = aapd.start_firmware_feeder(enable=lambda: None, feeder_factory=FakeFeeder, environ=env)
        self.assertTrue(f.started)
        self.assertEqual(env["APC_FWLOAD_RUNNING"], "1")


if __name__ == "__main__":
    unittest.main()
