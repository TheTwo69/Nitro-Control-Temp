import argparse
import json
import sys
import time
from pathlib import Path

from .catalog import import_catalog
from .demo import Demo
from .keyboard import diagnosis, light_on
from .io import load_json, user_dir
from .presets import EVENTS, Presets
from .sensors import Sampler


def parse_settings(items):
    settings = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key or not value or key in settings:
            raise ValueError("Usa ajustes distintos en formato clave=valor")
        settings[key] = value
    return settings


def decorate(data, sample, config):
    catalog = load_json(config / "model.json", {})
    if catalog.get("model") != data["dmi"]["product_name"]:
        catalog = {}
    if catalog:
        for i, key in enumerate(("CPU", "GPU"), 1):
            if not catalog.get("fans", {}).get(key):
                data["controls"].pop(f"fan{i}", None)
        if not catalog.get("zones") or catalog.get("per_key"):
            data["controls"].pop("lighting", None)
    data["telemetry"] = sample
    data["catalog"] = {"loaded": bool(catalog), "zones": catalog.get("zones", []),
                       "gpu_match": next((catalog["gpu"][c["pci"]] for c in sample["graphics"]
                                          if c["pci"] in catalog.get("gpu", {})), None)}
    return data


def parser():
    top = argparse.ArgumentParser(prog="nitrosensectl", description="Nitro Native · control Acer sobre Linux")
    top.add_argument("--demo", action="store_true", help="equipo simulado")
    top.add_argument("--dry-run", action="store_true", help="simular cambios (predeterminado)")
    sub = top.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="sensores, capacidades y motivos de indisponibilidad")
    watch = sub.add_parser("monitor", help="muestras JSON por línea")
    watch.add_argument("--interval", type=float, default=2)
    watch.add_argument("--count", type=int)
    set_cmd = sub.add_parser("set", help="previsualizar o aplicar ajustes")
    set_cmd.add_argument("settings", nargs="+", metavar="clave=valor")
    keyboard = sub.add_parser("keyboard", help="diagnosticar o encender el teclado")
    keyboard_cmd = keyboard.add_subparsers(dest="keyboard_action", required=True)
    keyboard_cmd.add_parser("diagnose", help="leer el equipo local sin instalar el servicio")
    turn_on = keyboard_cmd.add_parser("on", help="previsualizar el encendido del teclado")
    restore = sub.add_parser("restore", help="restaurar la copia previa a los cambios")
    colors = sub.add_parser("default-colors", help="colores del INI con el brillo estático actual")
    imp = sub.add_parser("import-ini", help="importar solo los INI del modelo, en la cuenta del usuario")
    imp.add_argument("source", type=Path)
    save = sub.add_parser("save", help="guardar un perfil personal")
    save.add_argument("name")
    save.add_argument("settings", nargs="+")
    sub.add_parser("presets", help="listar perfiles y eventos")
    preset = sub.add_parser("preset", help="usar un perfil guardado")
    preset.add_argument("name")
    bind = sub.add_parser("bind", help="asociar perfil a login, ac o battery")
    bind.add_argument("event", choices=EVENTS)
    bind.add_argument("name", help="nombre guardado o '-' para desasociar")
    auto = sub.add_parser("autostart", help="procesar eventos de sesión y cargador")
    game = sub.add_parser("game", help="ejecutar un juego con perfil temporal")
    game.add_argument("name")
    game.add_argument("command", nargs=argparse.REMAINDER)
    for p in (set_cmd, restore, colors, preset, auto, game, turn_on):
        g = p.add_mutually_exclusive_group()
        g.add_argument("--apply", action="store_true", help="solicitar cambio real a polkit")
        g.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    apply = getattr(args, "apply", False)
    if apply and args.dry_run:
        raise SystemExit("--apply y --dry-run son excluyentes")
    if args.cmd == "keyboard" and args.keyboard_action == "diagnose":
        if args.demo:
            raise SystemExit("El diagnóstico necesita el teclado real. Quita --demo.")
        print(diagnosis())
        return 0
    if args.demo:
        client = Demo()
        config = client.root / "config"
        sample = client.sample
    else:
        from .bus import Remote
        client = Remote()
        config = user_dir()
        sample = Sampler().sample
    presets = Presets(config)
    def emit(item):
        print(json.dumps(item, ensure_ascii=False, allow_nan=False), flush=True)
    cmd = args.cmd
    try:
        if cmd == "status":
            if not args.demo:
                time.sleep(0.12)
            result = decorate(client.status(), sample(), config)
        elif cmd == "monitor":
            if not 0.5 <= args.interval <= 3600 or (args.count is not None and args.count < 1):
                raise ValueError("Intervalo 0,5–3600 s y recuento positivo")
            count = 0
            while True:
                emit(sample())
                count += 1
                if count == args.count:
                    return 0
                time.sleep(args.interval)
        elif cmd == "keyboard":
            status = client.status()
            controls = status["controls"]
            settings = light_on(controls)
            baseline = {key: controls[key]["value"] for key in settings}
            if all(baseline[key] == value for key, value in settings.items()):
                result = {"apply": False, "changes": [], "message":
                          "El controlador ya indica luz encendida. Si sigue oscuro, comparte el diagnóstico."}
            else:
                result = client.run(settings, apply, expected=baseline)
        elif cmd == "set":
            result = client.run(parse_settings(args.settings), apply)
        elif cmd == "restore":
            result = client.run({}, apply, restore=True)
        elif cmd == "default-colors":
            status = decorate(client.status(), sample(), config)
            light = status["controls"].get("lighting", {})
            zones = [c.lstrip("#").lower() for c in status["catalog"]["zones"]]
            if not light.get("available") or len(zones) != 4:
                raise ValueError("Se necesitan el INI de cuatro zonas y un backend RGB legible")
            active = light["value"]
            level = active.split(",")[-1] if active.startswith("zones:") else active.split(",")[2]
            result = client.run({"lighting":"zones:" + ",".join(zones + [level])}, apply)
        elif cmd == "import-ini":
            result = import_catalog(args.source, client.status()["dmi"]["product_name"], config)
        elif cmd == "save":
            settings = parse_settings(args.settings)
            client.run(settings)  # Validate a preview before storing.
            presets.save("presets", args.name, settings)
            result = {"saved": args.name}
        elif cmd == "presets":
            result = presets.data()
        elif cmd == "preset":
            result = client.run(presets.get(args.name), apply)
        elif cmd == "bind":
            presets.save("events", args.event, None if args.name == "-" else args.name)
            result = presets.data()["events"]
        elif cmd == "autostart":
            presets.watch(client, apply, emit)
            return 0
        else:
            command = args.command[1:] if args.command[:1] == ["--"] else args.command
            result = presets.game(args.name, command, client, apply)
            if "exit_code" in result:
                return result["exit_code"]
        emit(result)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"nitrosensectl: {exc}", file=sys.stderr)
        return 1
    return 0
