"""Filesystem fixture derived from the user's screenshots. Other metrics are illustrative."""
import math
import tempfile
from pathlib import Path

from .hardware import Changes, Hardware
from .sensors import Sampler


class Demo:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nitro-demo-")
        self.root = Path(self.tmp.name)
        sys = self.root / "sys"
        self.proc = self.root / "proc"
        files = {"class/dmi/id/sys_vendor": "Acer", "class/dmi/id/product_name": "Nitro AN515-58",
                 "class/dmi/id/bios_version": "V2.21", "class/platform-profile/platform-profile-0/name": "acer-wmi",
                 "class/platform-profile/platform-profile-0/profile": "balanced",
                 "class/platform-profile/platform-profile-0/choices": "low-power quiet balanced balanced-performance performance",
                 "class/hwmon/hwmon4/name": "acer", "class/hwmon/hwmon4/fan1_input": "2027",
                 "class/hwmon/hwmon4/fan2_input": "2097", "class/hwmon/hwmon4/pwm1": "0",
                 "class/hwmon/hwmon4/pwm2": "0", "class/hwmon/hwmon6/name": "coretemp",
                 "class/hwmon/hwmon6/temp1_label": "Package id 0", "class/hwmon/hwmon6/temp1_input": "51000",
                 "class/power_supply/ACAD/type": "Mains", "class/power_supply/ACAD/online": "1",
                 "class/power_supply/BAT1/type": "Battery", "class/power_supply/BAT1/capacity": "84",
                 "devices/system/cpu/cpufreq/policy0/scaling_cur_freq": "2496000"}
        for address, vendor, device in (("0000:00:02.0","0x8086","0x46a3"),
                                        ("0000:01:00.0","0x10de","0x25a2")):
            for key, value in (("class","0x030000"),("vendor",vendor),("device",device),
                               ("subsystem_vendor","0x1025"),("subsystem_device","0x159c")):
                files[f"bus/pci/devices/{address}/{key}"] = value
        for i in (1, 2):
            # A directory at the mock attribute returns an OSError on read, like an unreadable sysfs mode.
            (sys / f"class/hwmon/hwmon4/pwm{i}_enable").mkdir(parents=True)
        for path, value in files.items():
            f = sys / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(value + "\n")
        self.proc.mkdir()
        (self.proc / "stat").write_text("cpu  120 0 30 950 0 0 0 0\n")
        (self.proc / "meminfo").write_text("MemTotal: 16384000 kB\nMemAvailable: 10200000 kB\n")
        self.hw = Hardware(sys)
        self.changes = Changes(self.hw, self.root / "state.json")
        self.tick = 0
        self.sampler = Sampler(sys, self.proc, self.gpu)

    def gpu(self, _):
        return {"name": "RTX 3050 Mobile (simulada)", "celsius": 47 + self.tick % 4,
                "percent": 28 + self.tick % 6, "mhz": 1230, "memory_mhz": 5000, "state": "simulada"}

    def sample(self):
        self.tick += 1
        (self.proc / "stat").write_text(f"cpu {120 + 24*self.tick} 0 30 {950 + 76*self.tick} 0 0 0 0\n")
        value = 51 + round(3 * math.sin(self.tick / 4))
        (self.hw.sys / "class/hwmon/hwmon6/temp1_input").write_text(str(value * 1000))
        return self.sampler.sample()

    def status(self):
        return {**self.hw.status(), "service": "simulación local"}

    def run(self, settings, apply=False, restore=False, expected=None):
        return self.changes.run(settings, apply, restore, expected)
