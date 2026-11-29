import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gi.repository import Gio, GLib

from .hardware import Changes, Hardware

NAME = "io.github.NitroNative.Control1"
OBJECT = "/io/github/NitroNative/Control1"
ACTION = "io.github.nitronative.configure"
XML = f"""<node><interface name="{NAME}">
<method name="Status"><arg type="s" direction="out"/></method>
<method name="Change"><arg name="settings" type="s" direction="in"/>
<arg name="apply" type="b" direction="in"/><arg name="restore" type="b" direction="in"/>
<arg name="expected" type="s" direction="in"/>
<arg type="s" direction="out"/></method></interface></node>"""


def authority(connection, sender):
    if not sender or not sender.startswith(":"):
        raise PermissionError("Falta la identidad única D-Bus")
    subject = ("system-bus-name", {"name": GLib.Variant("s", sender)})
    args = GLib.Variant("((sa{sv})sa{ss}us)", (subject, ACTION, {}, 1, ""))
    result = connection.call_sync("org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority",
                                  "org.freedesktop.PolicyKit1.Authority", "CheckAuthorization", args,
                                  GLib.VariantType.new("((bba{ss}))"), Gio.DBusCallFlags.NONE, 90000, None)
    if not result.unpack()[0][0]:
        raise PermissionError("Polkit no autorizó la operación")


def serve(connection, changes, authorize=authority):
    loop = GLib.MainLoop()
    info = Gio.DBusNodeInfo.new_for_xml(XML)
    auth_workers = ThreadPoolExecutor(max_workers=3)
    waiting = set()

    def send(invocation, result):
        invocation.return_value(GLib.Variant("(s)", (json.dumps(result, allow_nan=False),)))

    def finish(future, conn, sender, invocation, settings, restore, expected):
        waiting.discard(sender)
        try:
            future.result()
            owner = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                   "org.freedesktop.DBus", "NameHasOwner", GLib.Variant("(s)", (sender,)),
                                   None, Gio.DBusCallFlags.NONE, 3000, None)
            if not owner.unpack()[0]:
                raise PermissionError("El solicitante se desconectó")
            result = changes.run(settings, True, restore, expected)
            logging.info("Cambio autorizado por %s: %s", sender, ", ".join(s["control"] for s in result["changes"]))
            send(invocation, result)
        except Exception as exc:
            logging.warning("Cambio rechazado o incompleto: %s", exc)
            invocation.return_dbus_error(NAME + ".Error", str(exc))
        return GLib.SOURCE_REMOVE

    def dispatch(conn, sender, path, interface, method, params, invocation):
        try:
            if method == "Status":
                result = changes.hw.status()
            elif method == "Change":
                payload, apply, restore, guard = params.unpack()
                if len(payload) > 2048 or len(guard) > 2048:
                    raise ValueError("Petición demasiado extensa")
                settings = json.loads(payload)
                expected = json.loads(guard)
                if apply:
                    if sender in waiting or len(waiting) >= 8:
                        raise ValueError("Ya hay operaciones pendientes de autorización")
                    # Check the operation before displaying the authentication dialog.
                    changes.run(settings, False, restore, expected)
                    waiting.add(sender)
                    future = auth_workers.submit(authorize, conn, sender)
                    future.add_done_callback(lambda done: GLib.idle_add(
                        finish, done, conn, sender, invocation, settings, restore, expected))
                    return
                result = changes.run(settings, False, restore, expected)
            else:
                raise ValueError("Operación desconocida")
            send(invocation, result)
        except Exception as exc:
            invocation.return_dbus_error(NAME + ".Error", str(exc))
    connection.register_object(OBJECT, info.interfaces[0], dispatch, None, None)
    reply = connection.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                 "RequestName", GLib.Variant("(su)", (NAME, 4)), None,
                                 Gio.DBusCallFlags.NONE, 5000, None)
    if reply.unpack()[0] != 1:
        raise RuntimeError("Ya existe un servicio Nitro Native")
    loop.run()


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    serve(Gio.bus_get_sync(Gio.BusType.SYSTEM, None),
          Changes(Hardware(), Path("/var/lib/nitro-native/state.json")))


class Remote:
    def __init__(self, connection=None):
        self.connection = connection

    def call(self, method, args=None):
        if self.connection is None:
            self.connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        response = self.connection.call_sync(NAME, OBJECT, NAME, method, args, GLib.VariantType.new("(s)"),
                                             Gio.DBusCallFlags.NONE, 110000, None)
        return json.loads(response.unpack()[0])

    def status(self):
        try:
            result = self.call("Status")
            result["service"] = "conectado"
        except GLib.Error:
            result = Hardware().status()
            result["service"] = "sin servicio · lectura local"
        return result

    def run(self, settings, apply=False, restore=False, expected=None):
        return self.call("Change", GLib.Variant("(sbbs)", (json.dumps(settings), apply, restore, json.dumps(expected))))
