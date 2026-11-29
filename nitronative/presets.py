"""User presets and explicit login, power and game triggers. No shell-evaluated commands."""
import fcntl
import re
import subprocess
import time

from .io import load_json, save_json, user_dir

EVENTS = ("login", "ac", "battery")


class Presets:
    def __init__(self, directory=None):
        self.directory = directory or user_dir()
        self.path = self.directory / "presets.json"

    def data(self):
        return load_json(self.path, {"presets": {}, "events": {}})

    def save(self, group, name, value):
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.directory / "presets.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = self.data()
            if group == "presets":
                if not re.fullmatch(r"[\w -]{1,48}", name) or not value:
                    raise ValueError("Nombre o contenido del perfil no válido")
            elif group == "events":
                if name not in EVENTS or (value is not None and value not in data["presets"]):
                    raise ValueError("Evento o perfil desconocido")
            else:
                raise ValueError("Colección desconocida")
            data[group][name] = value
            save_json(self.path, data)

    def get(self, name):
        settings = self.data()["presets"].get(name)
        if settings is None:
            raise ValueError(f"No existe el perfil {name}")
        return settings

    def watch(self, client, apply, log=print):
        def trigger(event):
            name = self.data()["events"].get(event)
            if name:
                try:
                    log(client.run(self.get(name), apply))
                except Exception as exc:
                    log(f"{event}: {exc}")
        trigger("login")
        last = None
        while True:
            current = client.status()["power"]["ac"]
            if current is not None and current != last:
                trigger("ac" if current else "battery")
            last = current
            time.sleep(5)

    def game(self, name, command, client, apply):
        if not command:
            raise ValueError("Falta el ejecutable del juego")
        settings = self.get(name)
        result = client.run(settings, apply)
        if not apply:
            return {"preview": result, "command": command}
        try:
            return {"exit_code": subprocess.run(command, check=False).returncode}
        finally:
            # Preserve changes made by a user while the game was running.
            state = client.status()["controls"]
            restore = {s["control"]: s["before"] for s in result["changes"]
                       if state.get(s["control"], {}).get("value") == s["after"] and s["before"] != s["after"]}
            if restore:
                expected = {k: state[k]["value"] for k in restore}
                client.run(restore, True, expected=expected)
