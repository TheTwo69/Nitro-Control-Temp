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
        bios = self.sys / "class/dmi/id/bios_version"
        bios.parent.mkdir(parents=True)
        bios.write_text("V2.21")
        self.backup = root / "saved" / "original.json"
        overrides = dict(WORK=work, STATE=self.state, STAGED=work / "module", SOURCE=source,
                         DIGEST=hashlib.sha256(b"mock").hexdigest(), SYS=self.sys, MODE=self.mode,
                         ZONES=self.zones, PROFILE=profile, BACKUP=self.backup)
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

    def emulate_write(self, path, value):
        path.write_text(value)
        if path == self.zones:
            level = value.split(",")[-1]
            self.mode.write_text("0,0," + level + ",0,0,0,0")
        else:
            colors = self.zones.read_text().split(",")[:4]
            self.zones.write_text(",".join([*colors, value.split(",")[2]]))

    def test_login_repeats_preserves_first_snapshot_and_restores_static(self):
        before = trial.baseline()
        with patch.object(trial, "put", self.emulate_write):
            trial.worker("on")
            self.assertEqual(self.zones.read_text(), "a00000,a00000,a00000,a00000,100")
            self.assertTrue((self.mod / "acer_wmi").is_dir())
            first = self.backup.read_bytes()
            trial.worker("on")
            self.assertEqual(self.backup.read_bytes(), first)
            trial.worker("restore")
            self.assertEqual(trial.baseline(), before)
            self.assertFalse(self.backup.exists())
            self.assertTrue((self.mod / "acer_wmi").is_dir())

    def test_login_restores_dynamic_mode_and_hidden_palette(self):
        self.mode.write_text("1,4,30,0,17,0,0")
        self.zones.write_text("030000,050000,070000,010000,30")
        original = trial.baseline()
        with patch.object(trial, "put", self.emulate_write):
            trial.worker("on")
            self.assertEqual(self.mode.read_text(), "1,4,100,0,160,0,0")
            trial.worker("restore")
        self.assertEqual(trial.baseline(), original)

    def test_failed_login_readback_recovers_stock_and_rgb(self):
        original = trial.baseline()
        def bad_readback(path, value):
            self.emulate_write(path, value.replace("a00000", "aa0000"))
        with patch.object(trial, "put", bad_readback), self.assertRaisesRegex(ValueError, "cuatro zonas"):
            trial.worker("on")
        self.assertEqual(trial.baseline(), original)
        self.assertTrue((self.mod / "acer_wmi").is_dir())
        self.assertFalse(self.state.exists())

    def test_color_persists_through_login_and_restores_original(self):
        original = trial.baseline()
        with patch.object(trial, "put", self.emulate_write):
            trial.worker("on")   # Existing v1 snapshot without a color preference.
            trial.worker("on", "11AAff")
            self.assertEqual(self.zones.read_text(), "11aaff,11aaff,11aaff,11aaff,100")
            self.assertTrue((self.mod / "acer_wmi").is_dir())
            self.emulate_write(self.zones, original["zones"])
            trial.worker("on")
            self.assertTrue(self.zones.read_text().startswith("11aaff,"))
            trial.worker("restore")
            self.assertEqual(trial.baseline(), original)

    def test_dynamic_color_packs_channels_in_rgb_order(self):
        self.mode.write_text("2,4,0,0,0,0,0")
        with patch.object(trial, "put", self.emulate_write):
            trial.worker("on", "0180fe")
            self.assertEqual(self.mode.read_text(), "1,4,100,0,1,128,254")

    def test_invalid_color_never_switches_provider(self):
        with self.assertRaises(ValueError):
            trial.worker("on", "aa1234ff")
        self.assertEqual(self.commands, [])

    def test_failed_color_keeps_previous_preference(self):
        with patch.object(trial, "put", self.emulate_write):
            trial.worker("on", "0000ff")
        before = self.backup.read_bytes()
        def bad_readback(path, value):
            self.emulate_write(path, value.replace("00ff00", "aaaaaa"))
        with patch.object(trial, "put", bad_readback), self.assertRaises(ValueError):
            trial.worker("on", "00ff00")
        self.assertTrue((self.mod / "acer_wmi").is_dir())
        self.assertEqual(self.backup.read_bytes(), before)
        self.assertTrue(self.zones.read_text().startswith("0000ff,"))

    def test_invert_scaling(self):
        self.assertEqual(trial.restore_zones("7f0000,007f00,00007f,000000,50"),
                         "fe0000,00fe00,0000fe,000000,50")
        with self.assertRaises(ValueError):
            trial.restore_zones("ff0000,000000,000000,000000,0")


if __name__ == "__main__":
    unittest.main()
