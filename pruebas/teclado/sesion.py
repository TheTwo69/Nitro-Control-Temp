#!/usr/bin/python3 -I
"""Install the keyboard action for one local graphical login on CachyOS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
APP = Path("/usr/local/lib/nitro-rgb-login")
UNIT = "nitro-rgb-login.service"
SYSTEM_UNIT = Path("/etc/systemd/system") / UNIT
USER_UNIT = Path("/etc/systemd/user") / UNIT
RULE = Path("/etc/polkit-1/rules.d/49-nitro-rgb-login.rules")
OWNER = APP / "uid"
KERNEL = "7.3.6-3-cachyos"
MODULE_HASH = "575b2883299c4cf41ace5bb2fce7036215088feb6042790f4db4c139a2b3f2d0"

SYSTEM = f"""[Unit]
Description=Iluminación del teclado Acer al entrar en el escritorio
After=systemd-logind.service
ConditionKernelVersion={KERNEL}
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I {APP}/sesion.py login
TimeoutStartSec=180
NoNewPrivileges=yes
ProtectHome=yes
ProtectSystem=strict
"""
USER = f"""[Unit]
Description=Encender el teclado del Nitro al iniciar sesión
PartOf=graphical-session.target
ConditionKernelVersion={KERNEL}

[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl --system --no-ask-password start {UNIT}
RemainAfterExit=yes

[Install]
WantedBy=graphical-session.target
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, output=False):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE if output else None).stdout


def policy(account):
    # A user-manager process is not necessarily part of a logind session.
    # The fixed root service independently checks the active graphical session.
    return f"""polkit.addRule(function(action, subject) {{
    if (action.id === "org.freedesktop.systemd1.manage-units" &&
        action.lookup("unit") === "{UNIT}" && action.lookup("verb") === "start" &&
        subject.user === {json.dumps(account)}) {{
        return polkit.Result.YES;
    }}
}});
"""


def graphical(uid):
    sessions = run("/usr/bin/loginctl", "list-sessions", "--no-legend", "--no-pager", output=True)
    for line in sessions.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[1] != str(uid):
            continue
        try:
            properties = run("/usr/bin/loginctl", "show-session", fields[0], "-p", "Active",
                             "-p", "User", "-p", "Remote", "-p", "Type", "-p", "Class", output=True)
        except subprocess.CalledProcessError:
            continue  # A session can disappear between enumeration and inspection.
        data = dict(row.split("=", 1) for row in properties.splitlines() if "=" in row)
        if (data.get("User") == str(uid) and data.get("Remote") == "no" and
                data.get("Active") == "yes" and data.get("Class") in ("user", "user-early") and
                data.get("Type") in ("wayland", "x11")):
            return True
    return False


def install_file(path, content, mode=0o644):
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.flush()
            os.fchmod(tmp.fileno(), mode)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def enrolled(uid):
    require(not OWNER.exists() or OWNER.read_text().strip() == str(uid),
            "La instalación está asociada a otra cuenta.")


def system_action(action):
    require(os.geteuid() == 0 and "SUDO_UID" in os.environ, "Ejecuta el instalador con tu usuario de KDE.")
    uid = int(os.environ["SUDO_UID"])
    require(uid > 0, "Selecciona la cuenta que usas en KDE.")
    account = pwd.getpwuid(uid).pw_name
    enrolled(uid)
    if action == "system-install":
        source = {name: (HERE / name).read_bytes() for name in ("prueba.py", "sesion.py", "linuwu_sense.ko")}
        require(hashlib.sha256(source["linuwu_sense.ko"]).hexdigest() == MODULE_HASH,
                "El SHA-256 del módulo no coincide.")
        for name, data in source.items():
            install_file(APP / name, data)
        install_file(OWNER, str(uid).encode())
        install_file(SYSTEM_UNIT, SYSTEM.encode())
        install_file(USER_UNIT, USER.encode())
        install_file(RULE, policy(account).encode())
    else:
        for path in (RULE, USER_UNIT, SYSTEM_UNIT, OWNER, APP / "linuwu_sense.ko",
                     APP / "sesion.py", APP / "prueba.py"):
            path.unlink(missing_ok=True)
        if APP.exists():
            APP.rmdir()
    run("/usr/bin/systemctl", "daemon-reload")


def main():
    if sys.argv[1:2] == ["color"]:
        require(os.geteuid() == 0 and "PKEXEC_UID" in os.environ, "El cambio de color requiere polkit.")
        uid = int(os.environ["PKEXEC_UID"])
        require(uid > 0 and OWNER.is_file() and OWNER.read_text().strip() == str(uid) and graphical(uid),
                "Elige el color desde la cuenta de KDE asociada al teclado.")
        require(len(sys.argv) == 3 and re.fullmatch("[0-9a-fA-F]{6}", sys.argv[2]), "Color RGB inválido.")
        run("/usr/bin/python3", "-I", str(HERE / "prueba.py"), "on", "--apply", "--color", sys.argv[2].lower())
        return
    parser = argparse.ArgumentParser(description="Iluminación automática del teclado en KDE")
    group = parser.add_mutually_exclusive_group()
    for flag in ("dry-run", "install", "disable", "uninstall"):
        group.add_argument("--" + flag, action="store_true")
    parser.add_argument("internal", nargs="?", choices=["login", "system-install", "system-remove"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.internal == "login":
        require(os.geteuid() == 0, "Ejecuta el servicio de sistema instalado.")
        uid = int(OWNER.read_text())
        for attempt in range(10):
            if graphical(uid):
                run("/usr/bin/python3", "-I", str(HERE / "prueba.py"), "on", "--apply")
                return
            if attempt < 9:
                time.sleep(1)
        raise ValueError("No se encontró la sesión gráfica local activa de la cuenta configurada.")
    if args.internal:
        return system_action(args.internal)
    require(os.geteuid() != 0, "Ejecuta este comando desde KDE con tu usuario habitual.")
    if args.disable or args.uninstall:
        enrolled(os.getuid())
        if USER_UNIT.exists():
            run("/usr/bin/systemctl", "--user", "disable", "--now", UNIT)
        if args.uninstall and OWNER.exists():
            # An incompatible kernel can still uninstall the integration. Keep its saved RGB state.
            if os.uname().release == KERNEL:
                run("/usr/bin/python3", "-I", str(APP / "prueba.py"), "restore", "--apply")
            else:
                print("Se conserva la copia RGB para el kernel compatible.", flush=True)
            run("sudo", "/usr/bin/python3", "-I", str(APP / "sesion.py"), "system-remove")
            run("/usr/bin/systemctl", "--user", "daemon-reload")
        print("Inicio automático desactivado.")
        return
    require(shutil.which("systemctl") and shutil.which("loginctl"), "Faltan las herramientas de systemd.")
    require(graphical(os.getuid()), "Ejecuta el instalador desde tu sesión gráfica local.")
    run("/usr/bin/python3", "-I", str(HERE / "prueba.py"), "on", "--dry-run")
    print("Inicio automático para", pwd.getpwuid(os.getuid()).pw_name,
          "al entrar en el escritorio. Se usará una unidad fija con autorización limitada.", flush=True)
    if args.install:
        run("sudo", "/usr/bin/python3", "-I", str(Path(__file__).resolve()), "system-install")
        run("/usr/bin/systemctl", "--user", "daemon-reload")
        run("/usr/bin/systemctl", "--user", "restart", UNIT)
        run("/usr/bin/systemctl", "--user", "enable", UNIT)
        print("Inicio automático activado. Comprueba la luz ahora y en el próximo inicio de sesión.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print("Nitro RGB:", error, file=sys.stderr)
        sys.exit(1)
