"""Private D-Bus with the real service, test hardware and a local polkit double."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def mock_authority(directory):
    from gi.repository import Gio, GLib
    from nitronative.bus import ACTION
    conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    interface = "org.freedesktop.PolicyKit1.Authority"
    xml = f"""<node><interface name="{interface}"><method name="CheckAuthorization">
    <arg type="(sa{{sv}})" direction="in"/><arg type="s" direction="in"/>
    <arg type="a{{ss}}" direction="in"/><arg type="u" direction="in"/>
    <arg type="s" direction="in"/><arg type="(bba{{ss}})" direction="out"/></method></interface></node>"""
    info = Gio.DBusNodeInfo.new_for_xml(xml)
    def call(conn, sender, path, iface, method, params, invocation):
        subject, action, _, flags, _ = params.unpack()
        assert subject[0] == "system-bus-name" and subject[1]["name"].startswith(":")
        assert action == ACTION and flags == 1
        (directory / "calls").write_text(subject[1]["name"])
        grant = (directory / "allow").exists()
        invocation.return_value(GLib.Variant("((bba{ss}))", ((grant, False, {}),)))
    conn.register_object("/org/freedesktop/PolicyKit1/Authority", info.interfaces[0], call, None, None)
    Gio.bus_own_name_on_connection(conn, "org.freedesktop.PolicyKit1", Gio.BusNameOwnerFlags.NONE, None, None)
    GLib.MainLoop().run()


def mock_service():
    from gi.repository import Gio
    from nitronative.bus import serve
    from nitronative.demo import Demo
    demo = Demo()
    serve(Gio.bus_get_sync(Gio.BusType.SESSION, None), demo.changes)


def scenario(directory):
    from gi.repository import Gio, GLib
    from nitronative.bus import NAME, Remote
    daemons = [subprocess.Popen([sys.executable, __file__, role, str(directory)])
               for role in ("polkit", "service")]
    try:
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        client = Remote(conn)
        for _ in range(100):
            names = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "ListNames", None, None, Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
            if NAME in names and "org.freedesktop.PolicyKit1" in names:
                break
            time.sleep(.03)
        assert client.status()["controls"]["profile"]["value"] == "balanced"
        assert client.run({"profile":"quiet"})["apply"] is False
        assert not (directory/"calls").exists()
        try:
            client.run({"profile":"quiet"}, True)
        except GLib.Error as exc:
            assert "Polkit no autorizó" in str(exc), str(exc)
        else:
            raise AssertionError("Escritura sin autorización")
        assert (directory/"calls").exists()
        assert client.status()["controls"]["profile"]["value"] == "balanced"
        (directory/"allow").touch()
        assert client.run({"profile":"quiet"}, True)["apply"]
        assert client.status()["controls"]["profile"]["value"] == "quiet"
        assert client.run({}, True, True)["changes"][0]["after"] == "balanced"
        cli = subprocess.run([sys.executable, str(ROOT/"bin/nitrosensectl"), "set", "profile=quiet", "--dry-run"],
                             env={**os.environ,"DBUS_SYSTEM_BUS_ADDRESS":os.environ["DBUS_SESSION_BUS_ADDRESS"]},
                             capture_output=True, text=True, check=True)
        assert '"apply": false' in cli.stdout
    finally:
        for p in daemons:
            p.terminate()
        for p in daemons:
            p.wait(timeout=5)


class BusTests(unittest.TestCase):
    def test_private_bus_and_polkit(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["dbus-run-session", "--", sys.executable, __file__, "scenario", directory],
                           check=True, timeout=25)


if __name__ == "__main__" and len(sys.argv)>1:
    {"service":lambda _:mock_service(), "scenario":scenario, "polkit":mock_authority}[sys.argv[1]](Path(sys.argv[2]))
