"""Keyboard discovery. Running this file directly only reads local sysfs."""
import os
from pathlib import Path
import platform
import re
import subprocess


ZONES = ("left", "center-left", "center-right", "right")
GAMING_GUID = "7a4ddfe7-5b5d-40b4-8595-4408e0cc7f56"


def read_text(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return None


def keyboard_leds(sys):
    return sorted((sys / "class/leds").glob("*:kbd_backlight*"))


def single_level_leds(sys):
    return [led for led in keyboard_leds(sys) if re.fullmatch(
        r"(?:acer|acer-wmi):(?:white|red|):kbd_backlight", led.name, re.I)]


def zone_leds(sys):
    base = sys / "class/leds"
    zones = [base / f"acer-wmi:rgb:kbd_backlight-{name}" for name in ZONES]
    if all(read_text(p / "multi_index") == "red green blue" and
           read_text(p / "max_brightness") == "255" for p in zones):
        return zones
    return []


def firmware_marker(sys):
    root = sys / "firmware/dmi/entries"
    unknown = "sin lectura concluyente"
    try:
        entries = [p for p in root.iterdir() if p.name.startswith("171-")]
    except OSError:
        return unknown
    if not entries:
        return unknown
    complete = True
    for entry in entries:
        try:
            block = (entry / "raw").read_bytes()
        except OSError:
            complete = False
            continue
        if (len(block) < 4 or block[0] != 171 or not 4 <= block[1] <= len(block)
                or (block[1] - 4) % 5):
            complete = False
            continue
        if 0x13 in block[4:block[1]:5]:
            return "presente"
    return "ausente en las tablas leídas" if complete else unknown


def diagnosis(sys=Path("/sys")):
    device = sys / "bus/platform/devices/acer-wmi"
    group = device / "four_zoned_kb"
    mod = device / "driver/module"
    leds = keyboard_leds(sys)
    dmi = sys / "class/dmi/id"
    wmi = sys / "bus/wmi/devices"
    try:
        guid = any((p.name.lower() == GAMING_GUID or p.name.lower().startswith(GAMING_GUID + "-")) for p in wmi.iterdir())
        gaming = "presente" if guid else "ausente"
    except OSError:
        gaming = "sin lectura"
    rows = [
        ("Modelo", read_text(dmi / "product_name") or "desconocido"),
        ("Kernel", platform.release()),
        ("Controlador Acer", mod.resolve().name if mod.exists() else "sin identificar"),
        ("WMI de juegos Acer", gaming),
        ("Indicador RGB del firmware (tipo 171)", firmware_marker(sys)),
        ("LED de teclado", ", ".join(p.name for p in leds) or "ninguno"),
    ]
    for led in leds:
        rows.append((led.name, f"{read_text(led / 'brightness')} / {read_text(led / 'max_brightness')}"))
    for name in ("four_zone_mode", "per_zone_mode"):
        path = group / name
        rows.append((name, (read_text(path) or "error de lectura") if path.exists() else "ausente"))
    return "\n".join(f"{key}: {value}" for key, value in rows)


RGB_HELPER = Path("/usr/lib/nitro-native/rgb/sesion.py")
LOGIN_APP = Path("/usr/local/lib/nitro-rgb-login")


def color_backend(controls, model, allow_login=True):
    if (allow_login and model == "Nitro AN515-58" and platform.release() == "7.3.6-3-cachyos"
            and RGB_HELPER.is_file() and (LOGIN_APP / "linuwu_sense.ko").is_file()
            and read_text(LOGIN_APP / "uid") == str(os.getuid())):
        return "login"
    if controls.get("lighting", {}).get("available"):
        return "lighting"
    if all(controls.get(f"zone{i}_{field}", {}).get("available") for i in range(1, 5)
           for field in ("color", "brightness")):
        return "zones"
    return ""


def normalize_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Elige un color RGB válido.")
    return value[1:].lower()


def color_settings(backend, rgb, controls):
    code = normalize_color(rgb)
    if backend == "lighting":
        return {"lighting": "zones:" + ",".join([code] * 4 + ["100"])}
    if backend == "zones":
        channels = " ".join(str(int(code[i:i + 2], 16)) for i in (0, 2, 4))
        settings = {}
        for i in range(1, 5):
            settings[f"zone{i}_color"] = channels
            key = f"zone{i}_brightness"
            current = controls[key]["value"]
            settings[key] = current if int(current) > 0 else "128"
        return settings
    raise ValueError("El controlador no ofrece color RGB.")


def login_color(rgb, apply=False):
    code = normalize_color(rgb)
    args = (["/usr/bin/pkexec", str(RGB_HELPER), "color", code] if apply else
            ["/usr/bin/python3", "-I", str(RGB_HELPER.with_name("prueba.py")), "on", "--dry-run", "--color", code])
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    if result.returncode:
        if apply and result.returncode in (126, 127):
            raise ValueError("Polkit no autorizó el cambio de color.")
        details = (result.stderr or result.stdout).strip().splitlines()
        raise ValueError(details[-1] if details else "No se pudo cambiar el color del teclado.")


def light_on(controls):
    """Build one reversible request from controls returned by the daemon."""
    def available(key):
        return controls.get(key, {}).get("available", False)

    if all(available(f"zone{i}_{field}") for i in range(1, 5) for field in ("color", "brightness")):
        request = {}
        for i in range(1, 5):
            color = f"zone{i}_color"
            level = f"zone{i}_brightness"
            old_color = controls[color]["value"]
            request[color] = "255 0 0" if old_color == "0 0 0" else old_color
            request[level] = str(max(int(controls[level]["value"]), 128))
        return request
    if available("lighting"):
        current = controls["lighting"]["value"]
        kind, payload = current.split(":", 1)
        fields = payload.split(",")
        if kind == "zones":
            has_color = any(c != "000000" for c in fields[:4])
            if has_color and int(fields[4]) > 0:
                # The controller already reports light. Preserve its exact state.
                return {"lighting": current}
            if not has_color:
                fields[:4] = ["ff0000"] * 4
            # AN515-58 Linuwu scales RGB bytes by the requested percentage.
            # Full scale keeps these channel values intact on readback.
            fields[4] = "100"
        else:
            fields[2] = "100"
            if fields[0] not in ("2", "3") and fields[4:] == ["0", "0", "0"]:
                fields[4] = "255"
        return {"lighting": kind + ":" + ",".join(fields)}
    if available("brightness"):
        data = controls["brightness"]
        return {"brightness": str(max(int(data["value"]), (data["max"] + 1) // 2))}
    raise ValueError("Sin control de iluminación recuperable. Ejecuta nitrosensectl keyboard diagnose.")


if __name__ == "__main__":
    print(diagnosis())
