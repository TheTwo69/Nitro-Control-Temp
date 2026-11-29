#!/usr/bin/python3
"""Transient Linuwu-Sense test for one known kernel. Run --dry-run first."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

KERNEL = "7.3.6-3-cachyos"
DIGEST = "575b2883299c4cf41ace5bb2fce7036215088feb6042790f4db4c139a2b3f2d0"
SYS = Path("/sys")
DRIVER = SYS / "bus/platform/devices/acer-wmi/driver/module"
GROUP = SYS / "bus/platform/devices/acer-wmi/four_zoned_kb"
MODE, ZONES = GROUP / "four_zone_mode", GROUP / "per_zone_mode"
WORK = Path("/run/nitro-rgb-temporal")
STATE = WORK / "estado.json"
STAGED = WORK / "linuwu_sense.ko"
SOURCE = Path(__file__).resolve().with_name("linuwu_sense.ko")
if SOURCE.parent == Path("/usr/lib/nitro-native/rgb"):
    SOURCE = Path("/usr/local/lib/nitro-rgb-login/linuwu_sense.ko")
PROFILE = SYS / "firmware/acpi/platform_profile"
BACKUP = Path("/var/lib/nitro-rgb-login/original.json")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="ascii").strip()


def call(*args, capture=False):
    return subprocess.run(args, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def provider():
    return DRIVER.resolve().name if DRIVER.is_symlink() else ""


def baseline():
    mode = read(MODE)
    zones = read(ZONES).lower()
    require(re.fullmatch(r"[0-7],[0-9],(?:0|[1-9][0-9]?|100),[012],\d{1,3},\d{1,3},\d{1,3}", mode),
            "El controlador devuelve un modo de iluminación desconocido.")
    fields = list(map(int, mode.split(",")))
    require(max(fields[4:]) <= 255, "Color de efecto fuera de rango.")
    require(re.fullmatch(r"(?:[a-f0-9]{6},){4}(?:0|[1-9][0-9]?|100)", zones),
            "Los cuatro colores de partida no se pueden leer con precisión.")
    require(fields[2] == int(zones.split(",")[-1]), "El brillo cambió durante la lectura.")
    return {"mode": mode, "zones": zones}


def restore_zones(text):
    # On this model Linuwu scales each channel using floor(byte * brightness / 100).
    colors = text.split(",")
    level = int(colors.pop())
    result = []
    for color in colors:
        rgb = []
        for i in (0, 2, 4):
            target = int(color[i:i+2], 16)
            channel = (target * 100 + level - 1) // level if level else 0
            require(channel <= 255 and channel * level // 100 == target,
                    "El brillo inicial no permite restaurar los cuatro colores exactamente.")
            rgb.append(f"{channel:02x}")
        result.append("".join(rgb))
    return ",".join([*result, str(level)])


def prepare():
    require(platform.release() == KERNEL, "Este archivo de prueba requiere " + KERNEL)
    dmi = SYS / "class/dmi/id"
    require(read(dmi / "sys_vendor") == "Acer" and read(dmi / "product_name") == "Nitro AN515-58",
            "Modelo distinto del autorizado.")
    require(provider() == "acer_wmi" and not (SYS / "module/linuwu_sense").exists(),
            "El proveedor inicial debe ser acer_wmi.")
    require(not GROUP.exists(), "Ya hay una interfaz de cuatro zonas.")
    require(not list((SYS / "class/leds").glob("*:kbd_backlight*")), "Ya hay un LED de teclado.")
    for tool in ("modinfo", "modprobe", "insmod", "rmmod", "systemd-run"):
        require(shutil.which(tool), "Falta " + tool)
    require(SOURCE.is_file() and hashlib.sha256(SOURCE.read_bytes()).hexdigest() == DIGEST,
            "El módulo no coincide con el de esta prueba.")
    require(call("modinfo", "-F", "vermagic", str(SOURCE), capture=True).split()[0] == KERNEL and
            call("modinfo", "-F", "nitro_trial", str(SOURCE), capture=True).strip() == "an515_58_v1",
            "El módulo no tiene la identificación de esta prueba.")
    stock = Path(call("modinfo", "-n", "acer_wmi", capture=True).strip())
    require(stock.is_file() and stock.name.startswith("acer-wmi.ko"), "No se encontró el módulo original para recuperarlo.")
    require(not (SYS / "module/acer_wmi/holders").exists() or
            not any((SYS / "module/acer_wmi/holders").iterdir()), "Otro módulo necesita acer_wmi.")
    require(read(Path("/proc/sys/kernel/modules_disabled")) == "0", "El kernel bloquea la carga de módulos.")
    for path, tokens in [(SYS / "kernel/security/lockdown", ("[integrity]", "[confidentiality]")),
                         (SYS / "module/module/parameters/sig_enforce", ("Y", "1"))]:
        if path.exists():
            require(not any(token in read(path) for token in tokens), "La política del kernel requiere un módulo firmado.")
    call("modprobe", "--dry-run", "acer_wmi")
    require(PROFILE.is_file(), "Falta el perfil térmico que hay que comprobar al terminar.")
    return read(PROFILE)


def journal(state, path=None):
    path = STATE if path is None else path
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def put(path, value):
    with path.open("w", encoding="ascii") as attr:
        attr.write(value + "\n")


def restore_light(old, zones):
    if zones:
        put(ZONES, restore_zones(old["zones"]))
    if read(MODE) != old["mode"]:
        put(MODE, old["mode"])
    require(baseline() == old, "El firmware no confirmó la restauración RGB.")


def recover():
    if not STATE.exists():
        return
    state = json.loads(STATE.read_text())
    light_error = None
    if (SYS / "module/linuwu_sense").exists():
        try:
            if "light" in state and not state.get("confirmed"):
                restore_light(state["light"], state["static"])
                state["rgb_restored"] = True
                journal(state)
        except (OSError, ValueError) as exc:
            light_error = str(exc)
        finally:
            call("rmmod", "linuwu_sense")
    if not (SYS / "module/acer_wmi").exists():
        call("modprobe", "acer_wmi")
    require(provider() == "acer_wmi", "No se confirmó la vuelta de acer_wmi.")
    require(read(PROFILE) == state["profile"], "El perfil térmico no coincide con el inicial.")
    if "light" in state and not state.get("confirmed"):
        require(state.get("rgb_restored"), light_error or "No se confirmó la restauración del teclado.")
    if "selected_color" in state and state.get("confirmed") == "on":
        saved = json.loads(BACKUP.read_text())
        saved["color"] = state["selected_color"]
        journal(saved, BACKUP)
    if state.get("confirmed") == "restore":
        BACKUP.unlink(missing_ok=True)
    STATE.unlink()
    STAGED.unlink(missing_ok=True)
    print("Controlador acer_wmi y perfil inicial confirmados.", flush=True)


def rgb_code(value):
    require(isinstance(value, str) and re.fullmatch("[a-fA-F0-9]{6}", value), "Usa un color RGB de seis cifras.")
    return value.lower()


def worker(action="pulse", color=None):
    require(os.geteuid() == 0, "La fase de carga requiere autorización.")
    WORK.mkdir(exist_ok=True, mode=0o700)
    require(not STATE.exists(), "Prueba interrumpida. Usa --recover antes de continuar.")
    if action == "restore" and not BACKUP.exists():
        print("No hay una copia RGB pendiente.")
        return
    profile = prepare()
    saved = None
    if action in ("on", "restore"):
        bios = read(SYS / "class/dmi/id/bios_version")
        if BACKUP.exists():
            saved = json.loads(BACKUP.read_text())
            require(saved["bios"] == bios, "La copia RGB pertenece a otra versión de BIOS.")
    if color is not None:
        require(action == "on", "El color solo se admite para encender el teclado.")
    chosen = "a00000"
    if action == "on":
        chosen = rgb_code(color if color is not None else (saved or {}).get("color", chosen))
    records = (SYS / "firmware/dmi/entries").glob("171-*/raw")
    marker = False
    for record in records:
        block = record.read_bytes()
        if len(block) >= 4 and block[0] == 171 and 4 <= block[1] <= len(block):
            marker |= any(block[i] == 19 for i in range(4, block[1] - 4, 5))
    require(marker, "El firmware no confirmó el indicador RGB.")
    data = SOURCE.read_bytes()
    require(hashlib.sha256(data).hexdigest() == DIGEST, "El módulo cambió.")
    STAGED.write_bytes(data)
    # The independent cleanup hook runs from a root-owned location.
    (WORK / "runner.py").write_bytes(Path(__file__).read_bytes())
    state = {"profile": profile}
    journal(state)
    try:
        call("rmmod", "acer_wmi")
        call("insmod", str(STAGED))
        require(provider() == "linuwu_sense", "El módulo temporal no obtuvo el dispositivo.")
        original = baseline()
        print("Estado RGB inicial:", original, flush=True)
        static = original["mode"].startswith("0,")
        if static:
            restore_zones(original["zones"])  # Confirm exact inverse before making any change.
            require(original["mode"].split(",")[1:2] == ["0"] and original["mode"].split(",")[3] == "0",
                    "No se puede reproducir el modo estático inicial.")
        else:
            fields = list(map(int, original["mode"].split(",")))
            require((fields[3] in (1, 2) if fields[0] in (3, 4) else fields[3] == 0) and
                    (fields[0] not in (2, 3) or max(fields[4:]) == 0), "Efecto inicial no recuperable.")
        # For a dynamic starting mode we change only the active effect.
        # Never overwrite a hidden palette that cannot be exactly reconstructed.
        if action == "restore":
            desired = saved["light"]
            restore_palette = desired["mode"].startswith("0,")
            if not restore_palette:
                require(original["zones"].split(",")[:4] == desired["zones"].split(",")[:4],
                        "La paleta cambió desde el encendido. Se conserva la copia RGB.")
            if restore_palette and not static:
                restore_zones(original["zones"])
            state.update(light=original, static=(static or restore_palette))
            journal(state)
            restore_light(desired, restore_palette)
            state["confirmed"] = "restore"
            journal(state)
            return
        if action == "on" and saved is None:
            BACKUP.parent.mkdir(mode=0o700, exist_ok=True)
            journal({"bios": bios, "light": original}, BACKUP)
        state.update(light=original, static=static)
        journal(state)
        if static:
            pulse = ",".join([chosen] * 4 + ["100"])
            put(ZONES, pulse)
            require(read(ZONES).lower() == pulse, "El firmware no confirmó el color en las cuatro zonas.")
        else:
            channels = [str(int(chosen[i:i+2], 16)) for i in (0, 2, 4)]
            pulse = ",".join(["1", "4", "100", "0", *channels])
            put(MODE, pulse)
            require(read(MODE) == pulse, "El firmware no confirmó el efecto rojo.")
        if action == "on":
            if color is not None:
                state["selected_color"] = chosen
            state["confirmed"] = "on"
            journal(state)
            print("El firmware confirmó el encendido del teclado.", flush=True)
        else:
            print("Observa el teclado durante ocho segundos.", flush=True)
            time.sleep(8)
    finally:
        recover()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", choices=["on", "restore", "worker", "worker-on", "worker-restore", "cleanup"], help=argparse.SUPPRESS)
    group = parser.add_mutually_exclusive_group()
    for name in ("dry-run", "apply", "recover"):
        group.add_argument("--" + name, action="store_true")
    parser.add_argument("--color", metavar="RRGGBB")
    args = parser.parse_args()
    if args.color is not None:
        require(args.action in ("on", "worker-on"), "Elige la acción on para aplicar color.")
        args.color = rgb_code(args.color)
    if args.action in ("worker", "worker-on", "worker-restore"):
        worker({"worker": "pulse", "worker-on": "on", "worker-restore": "restore"}[args.action], args.color)
    elif args.action == "cleanup":
        require(os.geteuid() == 0, "Se requiere autorización para recuperar.")
        recover()
    else:
        if not args.recover:
            profile = prepare()
            plans = {None: "Luz roja durante 8 s y restauración.",
                     "on": "Guardar el estado inicial, encender el teclado y volver a acer_wmi.",
                     "restore": "Restaurar la copia RGB y volver a acer_wmi."}
            print(f"Vista previa · {KERNEL} · perfil {profile}\n{plans[args.action]}", flush=True)
        if args.apply or args.recover:
            # A transient system service stays alive if the terminal disconnects.
            script = str(Path(__file__).resolve())
            cmd = ([] if os.geteuid() == 0 else ["sudo"]) + ["systemd-run", "--unit=nitro-rgb-temporal", "--wait", "--collect", "--pipe",
                   "--property=Type=exec", "--property=RuntimeMaxSec=120s"]
            if args.apply:
                cmd.append("--property=ExecStopPost=/usr/bin/python3 -I /run/nitro-rgb-temporal/runner.py cleanup")
            action = {None: "worker", "on": "worker-on", "restore": "worker-restore"}[args.action]
            color_args = ["--color", args.color] if args.color is not None else []
            call(*cmd, "/usr/bin/python3", "-I", script, "cleanup" if args.recover else action, *color_args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print("Prueba RGB:", exc, file=sys.stderr)
        sys.exit(1)
