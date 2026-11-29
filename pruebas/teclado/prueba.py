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
PROFILE = SYS / "firmware/acpi/platform_profile"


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


def journal(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


def put(path, value):
    with path.open("w", encoding="ascii") as attr:
        attr.write(value + "\n")


def recover():
    if not STATE.exists():
        return
    state = json.loads(STATE.read_text())
    light_error = None
    if (SYS / "module/linuwu_sense").exists():
        try:
            if "light" in state:
                old = state["light"]
                if state["static"]:
                    put(ZONES, restore_zones(old["zones"]))
                if read(MODE) != old["mode"]:
                    put(MODE, old["mode"])
                require(baseline() == old, "El firmware no confirmó la restauración RGB.")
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
    if "light" in state:
        require(state.get("rgb_restored"), light_error or "No se confirmó la restauración del teclado.")
    STATE.unlink()
    STAGED.unlink(missing_ok=True)
    print("Controlador acer_wmi y perfil inicial confirmados.", flush=True)


def worker():
    require(os.geteuid() == 0, "La fase de carga requiere autorización.")
    WORK.mkdir(exist_ok=True, mode=0o700)
    require(not STATE.exists(), "Prueba interrumpida. Usa --recover antes de continuar.")
    profile = prepare()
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
        state.update(light=original, static=static)
        journal(state)
        if static:
            pulse = "a00000,a00000,a00000,a00000,100"
            put(ZONES, pulse)
            require(read(ZONES).lower() == pulse, "El firmware no confirmó el rojo en las cuatro zonas.")
        else:
            pulse = "1,4,100,0,160,0,0"
            put(MODE, pulse)
            require(read(MODE) == pulse, "El firmware no confirmó el efecto rojo.")
        print("Observa el teclado durante ocho segundos.", flush=True)
        time.sleep(8)
    finally:
        recover()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", choices=["worker", "cleanup"], help=argparse.SUPPRESS)
    group = parser.add_mutually_exclusive_group()
    for name in ("dry-run", "apply", "recover"):
        group.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    if args.action == "worker":
        worker()
    elif args.action == "cleanup":
        require(os.geteuid() == 0, "Se requiere autorización para recuperar.")
        recover()
    else:
        if not args.recover:
            profile = prepare()
            print(f"Vista previa · {KERNEL} · perfil {profile}\nRelevo temporal de acer_wmi, lectura y copia RGB, luz roja durante 8 s y restauración.", flush=True)
        if args.apply or args.recover:
            # A transient system service stays alive if the terminal disconnects.
            script = str(Path(__file__).resolve())
            cmd = ["sudo", "systemd-run", "--unit=nitro-rgb-temporal", "--wait", "--collect", "--pipe",
                   "--property=Type=exec", "--property=RuntimeMaxSec=120s"]
            if args.apply:
                cmd.append("--property=ExecStopPost=/usr/bin/python3 -I /run/nitro-rgb-temporal/runner.py cleanup")
            call(*cmd, "/usr/bin/python3", "-I", script, "cleanup" if args.recover else "worker")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print("Prueba RGB:", exc, file=sys.stderr)
        sys.exit(1)
