"""Sampling runs in the unprivileged client. Missing or sleeping devices remain null."""
import csv
import subprocess
import time
from pathlib import Path

from .io import number, read


def read_cpu(proc):
    raw = read(proc / "stat")
    if raw:
        try:
            fields = raw.splitlines()[0].split()
            if fields[0] == "cpu":
                # guest and guest_nice are already included in user and nice.
                values = list(map(int, fields[1:9]))
                return sum(values), sum(values[3:5])
        except (IndexError, ValueError):
            pass
    return None


def display_pci(sys):
    cards = []
    for d in sorted((sys / "bus/pci/devices").glob("*")):
        if not (read(d / "class") or "").startswith("0x03"):
            continue
        ids = [read(d / k) or "" for k in ("vendor", "device", "subsystem_vendor", "subsystem_device")]
        cards.append({"address": d.name, "pci": ":".join(i.removeprefix("0x") for i in ids),
                      "driver": (d / "driver").resolve().name if (d / "driver").exists() else None,
                      "runtime": read(d / "power/runtime_status")})
    return cards


def gpu_sample(cards):
    card = next((c for c in cards if c["pci"].startswith("10de:")), None)
    empty = {"name": None, "celsius": None, "percent": None, "mhz": None, "memory_mhz": None,
             "state": "sin NVIDIA" if card is None else "sin datos"}
    if card is None or card["runtime"] in ("suspended", "suspending"):
        if card:
            empty["state"] = "suspendida"
        return empty
    try:
        import pynvml as nv
    except ImportError:
        nv = None
    if nv is not None:
        try:
            nv.nvmlInit()
            try:
                device = nv.nvmlDeviceGetHandleByPciBusId(card["address"])
                def query(fn, *args):
                    try:
                        return fn(device, *args)
                    except nv.NVMLError:
                        return None
                usage = query(nv.nvmlDeviceGetUtilizationRates)
                limits = {}
                for key, function in (("graphics", "nvmlDeviceGetGpcClkMinMaxVfOffset"),
                                      ("memory", "nvmlDeviceGetMemClkMinMaxVfOffset")):
                    if hasattr(nv, function):
                        limits[key] = query(getattr(nv, function))
                name = query(nv.nvmlDeviceGetName)
                return {"name": name.decode() if isinstance(name, bytes) else name,
                        "celsius": query(nv.nvmlDeviceGetTemperature, nv.NVML_TEMPERATURE_GPU),
                        "percent": usage.gpu if usage is not None else None,
                        "mhz": query(nv.nvmlDeviceGetClockInfo, nv.NVML_CLOCK_GRAPHICS),
                        "memory_mhz": query(nv.nvmlDeviceGetClockInfo, nv.NVML_CLOCK_MEM),
                        "offset_ranges_mhz": limits, "state": "activa · NVML"}
            finally:
                nv.nvmlShutdown()
        except nv.NVMLError:
            pass
    try:
        run = subprocess.run(["nvidia-smi", "-i", card["address"],
                              "--query-gpu=name,temperature.gpu,utilization.gpu,clocks.current.graphics,clocks.current.memory",
                              "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, check=True, timeout=2)
        name, *values = next(csv.reader(run.stdout.splitlines(), skipinitialspace=True))
        if len(values) != 4:
            return empty
        def numeric(text):
            try:
                return int(text.strip())
            except ValueError:
                return None
        return dict(zip(("name", "celsius", "percent", "mhz", "memory_mhz", "state"),
                        (name, *map(numeric, values), "activa")))
    except (OSError, subprocess.SubprocessError, ValueError, StopIteration):
        return empty


class Sampler:
    def __init__(self, sys=Path("/sys"), proc=Path("/proc"), gpu=gpu_sample):
        self.sys, self.proc, self.gpu = sys, proc, gpu
        self.previous = read_cpu(proc)

    def sample(self):
        current = read_cpu(self.proc)
        cpu_percent = None
        if current and self.previous and current[0] > self.previous[0]:
            total = current[0] - self.previous[0]
            idle = current[1] - self.previous[1]
            cpu_percent = round(max(0, min(100, (total - idle) * 100 / total)), 1)
        self.previous = current
        packages, cores, fans, acer_temp = [], [], {}, []
        for d in sorted((self.sys / "class/hwmon").glob("hwmon*")):
            name = read(d / "name")
            if name == "coretemp":
                for sensor in d.glob("temp*_input"):
                    value = number(sensor, 1000)
                    if value is not None:
                        label = read(d / sensor.name.replace("_input", "_label")) or ""
                        (packages if label.startswith("Package") else cores).append(value)
            if name == "acer":
                for sensor in sorted(d.glob("fan[0-9]*_input")):
                    rpm = number(sensor)
                    fans[sensor.stem.split("_")[0]] = int(rpm) if rpm is not None else None
                for sensor in d.glob("temp*_input"):
                    acer_temp.append({"channel": sensor.stem, "celsius": number(sensor, 1000)})
        freqs = [number(p / "scaling_cur_freq", 1000)
                 for p in (self.sys / "devices/system/cpu/cpufreq").glob("policy*")]
        clocks = [v for v in freqs if v is not None]
        memory = {}
        for line in (read(self.proc / "meminfo") or "").splitlines():
            cols = line.split()
            if len(cols) >= 2 and cols[0] in ("MemTotal:", "MemAvailable:") and cols[1].isdigit():
                memory[cols[0]] = int(cols[1]) * 1024
        total, available = memory.get("MemTotal:"), memory.get("MemAvailable:")
        cards = display_pci(self.sys)
        intel_mhz = None
        for card in (self.sys / "class/drm").glob("card[0-9]*"):
            if not card.name[4:].isdigit() or read(card / "device/vendor") != "0x8086":
                continue
            intel_mhz = number(card / "gt/gt0/rps_cur_freq_mhz")
            if intel_mhz is None:
                intel_mhz = number(card / "gt_cur_freq_mhz")
            break
        return {"time": time.time(), "cpu_percent": cpu_percent, "cpu_celsius": max(packages or cores, default=None),
                "cpu_mhz": round(sum(clocks) / len(clocks)) if clocks else None,
                "ram_total": total, "ram_used": total - available if total and available is not None else None,
                "fans_rpm": fans, "acer_temperatures": acer_temp, "graphics": cards, "igpu_mhz": intel_mhz,
                "gpu": self.gpu(cards)}
