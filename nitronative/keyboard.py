"""Keyboard discovery. Running this file directly only reads local sysfs."""
from pathlib import Path
import platform
import re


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
