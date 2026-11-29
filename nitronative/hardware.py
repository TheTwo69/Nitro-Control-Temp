"""Only kernel attributes selected by the daemon are ever opened for writing."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .catalog import MODEL
from .keyboard import single_level_leds, zone_leds
from .io import load_json, number, read, save_json

PROFILES = ("low-power", "quiet", "balanced", "balanced-performance", "performance")
ADVANCED = {"battery_limiter": ("0", "1"), "backlight_timeout": ("0", "1"),
            "usb_charging": ("0", "10", "20", "30"), "lcd_override": ("0", "1"),
            "boot_animation_sound": ("0", "1")}


class Unavailable(ValueError):
    pass


def power(sys):
    supplies = list((sys / "class/power_supply").glob("*"))
    line = [read(d / "online") for d in supplies if read(d / "type") in
            ("Mains", "USB", "USB_C", "USB_PD", "USB_PD_DRP")]
    charges = [number(d / "capacity") for d in supplies if read(d / "type") == "Battery"]
    caps = [c for c in charges if c is not None and 0 <= c <= 100]
    return {"ac": True if "1" in line else False if "0" in line else None,
            "battery_percent": min(caps, default=None)}


def rgb_valid(text):
    fields = text.split(",")
    return (len(fields) == 5 and all(re.fullmatch(r"[0-9a-f]{6}", c) for c in fields[:4])
            and fields[4].isdigit() and 0 <= int(fields[4]) <= 100)


def lighting_valid(value):
    kind, _, text = value.partition(":")
    if kind == "zones":
        return rgb_valid(text)
    if kind != "effect" or not re.fullmatch(r"[0-9]+(?:,[0-9]+){6}", text):
        return False
    mode, speed, bright, direction, r, g, b = map(int, text.split(","))
    if not (1 <= mode <= 7 and speed <= 9 and bright <= 100 and max(r, g, b) <= 255):
        return False
    if mode in (2, 3) and (r or g or b):
        return False
    return direction in (1, 2) if mode in (3, 4) else direction == 0


@dataclass
class Setting:
    path: Path
    current: str | None
    choices: tuple = ()
    ceiling: int | None = None
    reason: str | None = None
    rgb: bool = False

    def accepts(self, value):
        if not isinstance(value, str) or len(value) > 64:
            return False
        if self.path.name == "multi_intensity":
            channels = value.split(" ")
            return len(channels) == 3 and all(re.fullmatch(r"0|[1-9][0-9]{0,2}", c)
                                              and int(c) <= 255 for c in channels)
        if self.rgb:
            return lighting_valid(value)
        if self.ceiling is not None:
            return bool(re.fullmatch(r"0|[1-9][0-9]{0,5}", value)) and int(value) <= self.ceiling
        return value in self.choices

    def public(self):
        return {"value": self.current, "choices": list(self.choices), "max": self.ceiling,
                "available": not self.reason, "reason": self.reason, "rgb": self.rgb}


class Hardware:
    def __init__(self, sys=Path("/sys")):
        self.sys = sys

    @property
    def identity(self):
        d = self.sys / "class/dmi/id"
        return {k: read(d / k) for k in ("sys_vendor", "product_name", "bios_version")}

    def controls(self):
        sys = self.sys
        identity = self.identity
        if identity["sys_vendor"] != "Acer" or identity["product_name"] != MODEL:
            return {}
        controls = {}
        def add(key, path, choices=(), ceiling=None, rgb=False, reason=None):
            if not path.exists():
                return
            setting = Setting(path, read(path), tuple(choices), ceiling, reason, rgb)
            if setting.current is None:
                setting.reason = "El controlador devuelve un error de lectura"
            elif path.name == "multi_intensity":
                setting.current = " ".join(setting.current.split())
                if not setting.accepts(setting.current):
                    setting.reason = "El color actual no se puede restaurar"
            elif not setting.accepts(setting.current):
                setting.reason = "El estado actual carece de una restauración validada"
            controls[key] = setting

        for p in sorted((sys / "class/platform-profile").glob("*")):
            if read(p / "name") == "acer-wmi":
                choices = (read(p / "choices") or "").split()
                add("profile", p / "profile", [c for c in PROFILES if c in choices])
                break
        for d in sorted((sys / "class/hwmon").glob("hwmon*")):
            if read(d / "name") != "acer":
                continue
            for i in (1, 2):
                rpm = number(d / f"fan{i}_input")
                reason = None if rpm is not None else "Sin lectura del tacómetro"
                add(f"fan{i}", d / f"pwm{i}_enable", ("2", "0"), reason=reason)
            break
        for i, zone in enumerate(zone_leds(sys), 1):
            add(f"zone{i}_color", zone / "multi_intensity")
            add(f"zone{i}_brightness", zone / "brightness", ceiling=255)
        leds = single_level_leds(sys)
        if len(leds) == 1:
            maximum = number(leds[0] / "max_brightness")
            if maximum is not None and 0 < maximum <= 65535:
                add("brightness", leds[0] / "brightness", ceiling=int(maximum))
        platform = sys / "bus/platform/devices/acer-wmi"
        for key, choices in ADVANCED.items():
            add(key, platform / "nitro_sense" / key, choices)
        if "battery_limiter" not in controls:
            batteries = [p for p in (sys / "class/power_supply").glob("BAT[01]")
                         if read(p / "type") == "Battery" and (p / "charge_control_end_threshold").exists()]
            if len(batteries) == 1:
                add("charge_end", batteries[0] / "charge_control_end_threshold", ("80", "100"))
        rgb = platform / "four_zoned_kb"
        if (rgb / "four_zone_mode").exists() and (rgb / "per_zone_mode").exists():
            mode = read(rgb / "four_zone_mode") or ""
            zones = read(rgb / "per_zone_mode") or ""
            current = "zones:" + zones if mode.startswith("0,") else "effect:" + mode
            reason = None if rgb_valid(zones) and lighting_valid(current) else "Estado RGB no recuperable"
            controls["lighting"] = Setting(rgb / "four_zone_mode", current, rgb=True, reason=reason)
        return controls

    def rapl(self):
        results = []
        for domain in sorted((self.sys / "class/powercap").glob("intel-rapl:[0-9]*")):
            if not (read(domain / "name") or "").startswith("package-"):
                continue
            for p in sorted(domain.glob("constraint_*_power_limit_uw")):
                name = read(p.with_name(p.name.replace("power_limit_uw", "name")))
                results.append({"package": read(domain / "name"), "name": name, "watts": number(p, 1_000_000)})
        return results

    def status(self):
        state = self.controls()
        return {"dmi": self.identity, "power": power(self.sys), "rapl": self.rapl(),
                "controls": {k: s.public() for k, s in state.items()},
                "limitations": {"fan_curve": "Sin curva recuperable en firmware validada",
                                "oc": "Sin validación física de offsets, unidades ni restauración",
                                "cpu_pl": "El INI no define límites OEM. Solo lectura",
                                "per_key": "PerKey=0 en el perfil AN515-58",
                                "factory": "No hay una operación de fábrica documentada"}}

    def resolve(self, key, value):
        setting = self.controls().get(key)
        if not setting or setting.reason:
            raise Unavailable(f"{key}: {setting.reason if setting else 'interfaz ausente'}")
        if not setting.accepts(value):
            raise Unavailable(f"{key}: valor incompatible con el controlador")
        if setting.rgb:
            attribute = "per_zone_mode" if value.startswith("zones:") else "four_zone_mode"
            setting.path = setting.path.with_name(attribute)
        if not os.access(setting.path, os.W_OK):
            raise Unavailable(f"{key}: atributo de solo lectura")
        if key == "profile" and value in ("performance", "balanced-performance") and value != setting.current:
            supply = power(self.sys)
            if supply["ac"] is not True or (supply["battery_percent"] or 0) < 40:
                raise Unavailable("Rendimiento requiere corriente y batería de al menos 40 %")
            temps = [number(p, 1000) for d in (self.sys / "class/hwmon").glob("hwmon*")
                     if read(d / "name") in ("coretemp", "acer") for p in d.glob("temp*_input")]
            temps = [v for v in temps if v is not None and 0 < v < 150]
            if not temps or max(temps) >= 90:
                raise Unavailable("Sin margen térmico comprobable para elevar el perfil (umbral local 90 °C)")
        return setting

    def write(self, key, value):
        setting = self.resolve(key, value)
        if setting.current == value:
            return
        # One write syscall per sysfs attribute. Resolve by device again at every step.
        with setting.path.open("w", encoding="ascii") as out:
            out.write((value.split(":", 1)[1] if setting.rgb else value) + "\n")
        updated = self.controls().get(key)
        if updated is None or updated.current != value:
            raise OSError(f"{key}: el firmware no confirmó el cambio")


class Changes:
    """Serialized by the single daemon. Journal contains logical controls, never paths."""
    def __init__(self, hardware, journal):
        self.hw, self.journal = hardware, journal

    def state(self):
        state = load_json(self.journal, {"original": {}, "pending": {}})
        if (state["original"] or state["pending"]) and state.get("dmi") != self.hw.identity:
            raise Unavailable("La copia corresponde a otro modelo o versión de BIOS")
        return state

    def plan(self, request):
        if not isinstance(request, dict) or not 1 <= len(request) <= 12:
            raise ValueError("Se requiere entre uno y doce ajustes")
        before = {k: self.hw.resolve(k, v).current for k, v in request.items()}
        return [{"control": k, "before": before[k], "after": v} for k, v in request.items()]

    def run(self, request, apply=False, restore=False, expected=None):
        state = self.state()
        if restore:
            request = {**state["pending"], **state["original"]}
            if not request:
                return {"apply": apply, "changes": []}
        elif state["pending"]:
            raise Unavailable("Hay una operación interrumpida. Revisa «restaurar»")
        plan = self.plan(request)
        if expected is not None and expected != {s["control"]: s["before"] for s in plan}:
            raise Unavailable("El estado ha cambiado. Actualiza la vista previa.")
        if not apply:
            return {"apply": False, "changes": plan}
        baseline = state["original"].copy()
        pending = state["pending"].copy()
        touched = {}
        for step in plan:
            k, v = step["control"], step["after"]
            if step["before"] == v:
                continue
            touched[k] = step["before"]
            state.update(dmi=self.hw.identity, pending={**touched, **pending})
            save_json(self.journal, state)
            try:
                self.hw.write(k, v)
            except (ValueError, OSError) as failure:
                unresolved = {}
                for key, old in reversed(touched.items()):
                    try:
                        self.hw.write(key, old)
                    except (ValueError, OSError):
                        unresolved[key] = old
                state.update(original=baseline, pending={**unresolved, **pending})
                save_json(self.journal, state)
                if unresolved:
                    raise Unavailable(f"{failure}. Restauración pendiente: {', '.join(unresolved)}") from failure
                raise
        for k, old in touched.items():
            baseline.setdefault(k, old)
        save_json(self.journal, {"dmi": self.hw.identity, "original": {} if restore else baseline, "pending": {}})
        return {"apply": True, "changes": plan}
