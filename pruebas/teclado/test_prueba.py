import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import prueba as trial


class TrialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.sys = root / "sys"
        self.mod = self.sys / "module"
        (self.mod / "acer_wmi").mkdir(parents=True)
        group = root / "rgb"
        group.mkdir()
        self.mode, self.zones = group / "mode", group / "zones"
        self.mode.write_text("0,0,0,0,0,0,0")
        self.zones.write_text("000000,000000,000000,000000,0")
        marker = self.sys / "firmware/dmi/entries/171-0/raw"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(bytes([171, 9, 0, 0, 19, 0, 0, 0, 0]))
        work = root / "run"
        source = root / "fake_module"
        source.write_bytes(b"mock")
        profile = root / "profile"
        profile.write_text("balanced")
        self.state = work / "estado.json"
        self.commands = []
        overrides = dict(WORK=work, STATE=self.state, STAGED=work / "module", SOURCE=source,
                         DIGEST=hashlib.sha256(b"mock").hexdigest(), SYS=self.sys, MODE=self.mode,
                         ZONES=self.zones, PROFILE=profile)
        p = patch.multiple(trial, **overrides)
        p.start()
        self.addCleanup(p.stop)
        for obj, name, replacement in [
            (trial, "prepare", lambda: "balanced"), (trial.os, "geteuid", lambda: 0),
            (trial, "provider", lambda: next(self.mod.iterdir()).name),
            (trial.time, "sleep", lambda _: None), (trial, "call", self.call)]:
            p = patch.object(obj, name, replacement)
            p.start()
            self.addCleanup(p.stop)

    def call(self, command, name):
        self.commands.append(command)
        if command == "rmmod":
            (self.mod / name).rmdir()
        elif command == "insmod":
            (self.mod / "linuwu_sense").mkdir()
        elif command == "modprobe":
            (self.mod / "acer_wmi").mkdir()
        else:
            raise AssertionError(command)

    def test_static_pulse_and_recovery(self):
        before = trial.baseline()
        trial.worker()
        self.assertEqual(trial.baseline(), before)
        self.assertFalse(self.state.exists())
        self.assertEqual(self.commands, ["rmmod", "insmod", "rmmod", "modprobe"])

    def test_dynamic_pulse_preserves_zones(self):
        self.mode.write_text("1,4,0,0,17,0,0")
        before = trial.baseline()
        trial.worker()
        self.assertEqual(trial.baseline(), before)

    def test_insert_failure_reloads_stock(self):
        def fail(command, name):
            if command == "insmod":
                raise OSError("mock signature rejection")
            self.call(command, name)
        with patch.object(trial, "call", fail), self.assertRaises(OSError):
            trial.worker()
        self.assertTrue((self.mod / "acer_wmi").is_dir())
        self.assertFalse(self.state.exists())

    def test_unreadable_rgb_reloads_without_pulse(self):
        self.mode.write_text("unsupported")
        with patch.object(trial, "put") as put, self.assertRaises(ValueError):
            trial.worker()
        put.assert_not_called()
        self.assertTrue((self.mod / "acer_wmi").is_dir())

    def test_invert_scaling(self):
        self.assertEqual(trial.restore_zones("7f0000,007f00,00007f,000000,50"),
                         "fe0000,00fe00,0000fe,000000,50")
        with self.assertRaises(ValueError):
            trial.restore_zones("ff0000,000000,000000,000000,0")


if __name__ == "__main__":
    unittest.main()
