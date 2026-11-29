import errno
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from nitronative.catalog import MODEL, import_catalog
from nitronative.demo import Demo
from nitronative.hardware import Changes, Unavailable, lighting_valid
from nitronative.io import load_json
from nitronative.keyboard import ZONES, color_backend, color_settings, diagnosis, firmware_marker, light_on, login_color
from nitronative.presets import Presets
from nitronative.sensors import gpu_sample, read_cpu


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.d = Demo()
        self.addCleanup(self.d.tmp.cleanup)
        self.sys = self.d.hw.sys
        self.fan = self.sys / "class/hwmon/hwmon4"
        self.profile = self.sys / "class/platform-profile/platform-profile-0/profile"

    def test_real_capture_and_enxio(self):
        actual = Path.read_text
        def emulate(path, *args, **kwargs):
            if path.name in ("pwm1_enable", "pwm2_enable"):
                raise OSError(errno.ENXIO, "No existe el dispositivo o la dirección")
            return actual(path, *args, **kwargs)
        with patch.object(Path, "read_text", emulate):
            status = self.d.status()
            self.assertEqual(status["controls"]["profile"]["value"], "balanced")
            self.assertFalse(status["controls"]["fan1"]["available"])
            self.assertFalse(status["controls"]["fan2"]["available"])
            self.assertEqual(self.d.sample()["fans_rpm"], {"fan1": 2027, "fan2": 2097})
            with self.assertRaises(Unavailable):
                self.d.run({"fan1": "0"}, True)

    def test_other_dmi_has_no_controls(self):
        (self.sys / "class/dmi/id/product_name").write_text("Other model")
        self.assertEqual(self.d.status()["controls"], {})

    def test_renumbered_acer_sensor(self):
        self.fan.rename(self.fan.with_name("hwmon49"))
        self.assertEqual(self.d.sample()["fans_rpm"]["fan2"], 2097)

    def test_no_sensors_not_zero(self):
        (self.fan / "fan1_input").unlink()
        self.assertNotIn("fan1", self.d.sample()["fans_rpm"])
        (self.sys / "class/hwmon/hwmon6/temp1_input").unlink()
        self.assertIsNone(self.d.sampler.sample()["cpu_celsius"])

    def test_dry_run_and_snapshot(self):
        p = self.d.run({"profile": "quiet"})
        self.assertFalse(p["apply"])
        self.assertEqual(self.profile.read_text().strip(), "balanced")
        self.assertFalse(self.d.changes.journal.exists())
        self.d.run({"profile": "quiet"}, True)
        self.d.run({"profile": "low-power"}, True)
        result = self.d.run({}, False, True)
        self.assertEqual(result["changes"][0]["after"], "balanced")
        self.d.run({}, True, True)
        self.assertEqual(self.profile.read_text().strip(), "balanced")
        self.assertFalse(self.d.changes.state()["original"])

    def test_preflight_and_privileged_path_validation(self):
        for changes in ({"profile": "bogus"}, {"../etc/shadow": "1"}, {"profile": 7}, {"fan1": "1"}):
            with self.assertRaises(Unavailable):
                self.d.run(changes, True)
        self.assertFalse(self.d.changes.journal.exists())

    def test_firmware_fans_auto_max_only(self):
        en = self.fan / "pwm1_enable"
        en.rmdir()
        en.write_text("2")
        self.d.run({"fan1": "0"}, True)
        self.assertEqual(en.read_text().strip(), "0")
        self.d.run({}, True, True)
        self.assertEqual(en.read_text().strip(), "2")
        en.write_text("1")
        self.assertFalse(self.d.status()["controls"]["fan1"]["available"])

    def test_power_and_thermal_limits(self):
        ac = self.sys / "class/power_supply/ACAD/online"
        capacity = self.sys / "class/power_supply/BAT1/capacity"
        temp = self.sys / "class/hwmon/hwmon6/temp1_input"
        for p, value in ((ac, "0"), (capacity, "39"), (temp, "91000"), (temp, "invalid")):
            old = p.read_text()
            p.write_text(value)
            with self.assertRaises(Unavailable):
                self.d.run({"profile": "performance"}, True)
            self.assertEqual(self.profile.read_text().strip(), "balanced")
            p.write_text(old)

    def test_readback_failure_rolls_back(self):
        advanced = self.sys / "bus/platform/devices/acer-wmi/nitro_sense/battery_limiter"
        advanced.parent.mkdir(parents=True)
        advanced.write_text("0")
        write = self.d.hw.write
        def fail(key, value):
            write(key, value)
            if (key, value) == ("battery_limiter", "1"):
                raise OSError("fallo después de escribir")
        with patch.object(self.d.hw, "write", fail), self.assertRaises(OSError):
            self.d.run({"profile": "quiet", "battery_limiter": "1"}, True)
        self.assertEqual(self.profile.read_text().strip(), "balanced")
        self.assertEqual(advanced.read_text().strip(), "0")
        self.assertFalse(self.d.changes.state()["pending"])

    def test_pending_recovery_across_restart(self):
        self.d.run({"profile": "quiet"}, True)
        state = self.d.changes.state()
        state["pending"] = {"profile": "quiet"}
        self.d.changes.journal.write_text(json.dumps(state))
        self.profile.write_text("low-power")
        restarted = Changes(self.d.hw, self.d.changes.journal)
        with self.assertRaises(Unavailable):
            restarted.run({"profile": "balanced"}, True)
        restarted.run({}, True, restore=True)
        self.assertEqual(self.profile.read_text().strip(), "balanced")

    def test_stale_gui_preview(self):
        self.profile.write_text("quiet")
        with self.assertRaisesRegex(Unavailable, "actualiza|Actualiza"):
            self.d.run({"profile": "low-power"}, True, expected={"profile": "balanced"})

    def test_preset_and_game_dry_run(self):
        profiles = Presets(self.d.root / "prefs")
        profiles.save("presets", "Tarde", {"profile": "quiet"})
        profiles.save("events", "ac", "Tarde")
        with patch("subprocess.run") as run:
            profiles.game("Tarde", ["dummy", ";"], self.d, False)
            run.assert_not_called()
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            profiles.game("Tarde", ["dummy", ";"], self.d, True)
            run.assert_called_once_with(["dummy", ";"], check=False)
        self.assertEqual(self.profile.read_text().strip(), "balanced")

    def test_gpu_suspended_and_unavailable(self):
        with patch("subprocess.run") as run:
            result = gpu_sample([{"pci": "10de:25a2:1025:159c", "runtime": "suspended"}])
            run.assert_not_called()
        self.assertEqual(result["state"], "suspendida")
        self.assertIsNone(result["percent"])
        with patch.dict("sys.modules", {"pynvml": None}), patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(gpu_sample([{"pci": "10de:25a2", "runtime": "active", "address": "a"}])["celsius"])

    def test_cpu_does_not_double_count_guest(self):
        (self.d.proc / "stat").write_text("cpu 4 0 1 20 3 0 0 0 2 1\n")
        self.assertEqual(read_cpu(self.d.proc), (28, 23))

    def test_lighting_and_limits(self):
        rgb = self.sys / "bus/platform/devices/acer-wmi/four_zoned_kb"
        rgb.mkdir(parents=True)
        (rgb / "four_zone_mode").write_text("0,0,100,0,0,0,0")
        (rgb / "per_zone_mode").write_text("ff0000,ff0000,ff0000,ff0000,100")
        # Effects read back through a separate attribute. Returning to static is
        # handled by the actual kernel driver; emulate its mode transition here.
        current = self.d.status()["controls"]["lighting"]["value"]
        self.assertTrue(current.startswith("zones:"))
        self.d.run({"lighting": "effect:1,4,75,0,255,0,10"}, True)
        self.assertEqual(self.d.status()["controls"]["lighting"]["value"], "effect:1,4,75,0,255,0,10")
        self.assertFalse(lighting_valid("effect:3,7,100,0,0,0,0"))
        self.assertFalse(lighting_valid("zones:ff0000,ff0000,ff0000,ff0000,180"))

    def test_keyboard_diagnosis_without_backend(self):
        led = self.sys / "class/leds/input2::capslock"
        led.mkdir(parents=True)
        (self.sys / "bus/wmi/devices/7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56-0").mkdir(parents=True)
        report = diagnosis(self.sys)
        self.assertIn("WMI de juegos Acer: presente", report)
        self.assertIn("LED de teclado: ninguno", report)
        self.assertIn("four_zone_mode: ausente", report)
        with self.assertRaisesRegex(ValueError, "diagnose"):
            light_on(self.d.status()["controls"])

    def test_firmware_marker_only_in_formatted_records(self):
        raw = self.sys / "firmware/dmi/entries/171-0/raw"
        raw.parent.mkdir(parents=True)
        raw.write_bytes(bytes((171, 9, 0, 0, 3, 0, 19, 0, 0, 19, 0, 0)))
        self.assertIn("ausente", firmware_marker(self.sys))
        raw.write_bytes(bytes((171, 9, 0, 0, 19, 0, 0, 0, 0, 0, 0)))
        self.assertEqual(firmware_marker(self.sys), "presente")
        raw.write_bytes(bytes((171, 255, 0, 0, 19)))
        self.assertIn("sin lectura", firmware_marker(self.sys))

    def test_keyboard_brightness_restore_and_ambiguous_devices(self):
        root = self.sys / "class/leds"
        def led(name):
            path = root / name
            path.mkdir(parents=True)
            (path / "brightness").write_text("0")
            (path / "max_brightness").write_text("3")
        led("input8::kbd_backlight")
        led("acer:white:kbd_backlight")
        request = light_on(self.d.status()["controls"])
        self.assertEqual(request, {"brightness": "2"})
        self.d.run(request)
        self.assertFalse(self.d.changes.journal.exists())
        self.d.run(request, True)
        self.d.run({}, True, restore=True)
        self.assertEqual(self.d.status()["controls"]["brightness"]["value"], "0")
        led("acer-wmi::kbd_backlight")
        with self.assertRaises(ValueError):
            light_on(self.d.status()["controls"])

    def test_keyboard_zones_require_all_four_and_restore(self):
        for label in ZONES:
            directory = self.sys / "class/leds" / ("acer-wmi:rgb:kbd_backlight-" + label)
            directory.mkdir(parents=True)
            for key, value in {"max_brightness": "255", "multi_index": "red green blue",
                               "brightness": "0", "multi_intensity": "0 0 0"}.items():
                (directory / key).write_text(value)
        (directory / "multi_intensity").write_text("0 127 42")
        original = self.d.status()["controls"]
        settings = light_on(original)
        self.assertEqual(settings["zone1_color"], "255 0 0")
        self.assertEqual(settings["zone4_color"], "0 127 42")
        with self.assertRaises(Unavailable):
            self.d.run({"zone1_color": "300 0 0"}, True)
        self.d.run(settings)
        self.assertEqual(original, self.d.status()["controls"])
        self.d.run(settings, True)
        self.assertEqual(self.d.status()["controls"]["zone1_brightness"]["value"], "128")
        self.d.run({}, True, restore=True)
        self.assertEqual(original, self.d.status()["controls"])
        (directory / "multi_index").write_text("blue red green")
        with self.assertRaises(ValueError):
            light_on(self.d.status()["controls"])

    def test_color_backend_and_channel_order(self):
        controls = {f"zone{i}_{field}": {"available": True, "value": "49"} for i in range(1, 5)
                    for field in ("color", "brightness")}
        self.assertEqual(color_backend(controls, MODEL, allow_login=False), "zones")
        controls["zone4_brightness"]["value"] = "0"
        settings = color_settings("zones", "#0180FE", controls)
        self.assertEqual(len(settings), 8)
        self.assertEqual(settings["zone3_color"], "1 128 254")
        self.assertEqual(settings["zone1_brightness"], "49")
        self.assertEqual(settings["zone4_brightness"], "128")
        del controls["zone3_color"]
        self.assertFalse(color_backend(controls, MODEL, allow_login=False))

    def test_login_color_preview_and_authentication(self):
        with patch("nitronative.keyboard.subprocess.run") as run:
            run.return_value.returncode = 0
            login_color("#80a0FF")
            self.assertIn("--dry-run", run.call_args.args[0])
            self.assertNotIn("/usr/bin/pkexec", run.call_args.args[0])
            login_color("#80a0FF", apply=True)
            self.assertEqual(run.call_args.args[0],
                             ["/usr/bin/pkexec", "/usr/lib/nitro-native/rgb/sesion.py", "color", "80a0ff"])
            run.return_value.returncode = 126
            with self.assertRaisesRegex(ValueError, "Polkit"):
                login_color("#80a0FF", apply=True)
            run.reset_mock()
            with self.assertRaises(ValueError):
                login_color("invalid", apply=True)
            run.assert_not_called()

    def test_keyboard_on_from_black_without_ini(self):
        rgb = self.sys / "bus/platform/devices/acer-wmi/four_zoned_kb"
        rgb.mkdir(parents=True)
        (rgb / "four_zone_mode").write_text("0,0,0,0,0,0,0")
        (rgb / "per_zone_mode").write_text("000000,000000,000000,000000,0")
        settings = light_on(self.d.status()["controls"])
        self.assertEqual(settings, {"lighting": "zones:ff0000,ff0000,ff0000,ff0000,100"})
        self.d.run(settings, True)
        self.d.run({}, True, restore=True)
        self.assertTrue((rgb / "per_zone_mode").read_text().strip().endswith(",0"))
        (rgb / "four_zone_mode").write_text("6,2,0,0,0,0,0")
        self.assertEqual(light_on(self.d.status()["controls"]), {"lighting": "effect:6,2,100,0,255,0,0"})

    def test_battery_threshold(self):
        path = self.sys / "class/power_supply/BAT1/charge_control_end_threshold"
        path.write_text("100")
        self.d.run({"charge_end":"80"}, True)
        with self.assertRaises(Unavailable):
            self.d.run({"charge_end":"6"}, True)
        self.d.run({}, True, True)
        self.assertEqual(path.read_text().strip(), "100")


class CatalogTests(unittest.TestCase):
    def test_import_selects_matching_subsystem_and_ignores_executables(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            path = d / "test.zip"
            device = r"PCI\VEN_10DE&DEV_25A2&SUBSYS_159C1025"
            with zipfile.ZipFile(path, "w") as z:
                prefix = f"bundle/Plugs/{MODEL}/"
                z.writestr(prefix+"Feature.ini", "[YearType]\nYear=2022")
                z.writestr(prefix+"HW_Support.ini", "[LightingType]\nType:1\nPerKey=0\n[FanSupport]\nCPU=1\nGPU=1\nSystem=0")
                z.writestr(prefix+"NitroSense.ini", f"[OC_GPU]\nGPUName1={device}\n[{device}]\nQuiet=0\nDefault=0\nPerformance=100\nRAM_Quiet=0\nRAM_Default=0\nRAM_Performance=200")
                z.writestr("../../external.exe", "ignored")
            result = import_catalog(path, MODEL, d / "prefs")
            self.assertEqual(result["gpu"]["10de:25a2:1025:159c"]["Performance"], [100, 200])
            self.assertNotIn("10de:25a2:1025:0001", result["gpu"])
            self.assertFalse(result["fans"]["System"])
            self.assertEqual([p.name for p in (d/"prefs").iterdir()], ["model.json"])

    def test_missing_ini_preserves_previous_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"model.json").write_text('{"saved":true}')
            with zipfile.ZipFile(root/"empty.zip", "w"):
                pass
            with self.assertRaises(ValueError):
                import_catalog(root/"empty.zip", MODEL, root)
            self.assertTrue(load_json(root/"model.json", {})["saved"])
