import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .cli import decorate
from .demo import Demo
from .io import load_json, save_json, user_dir
from .keyboard import color_backend, color_settings, light_on, login_color, normalize_color
from .sensors import Sampler
from .presets import Presets


class Bridge(QObject):
    changed = Signal()
    notice = Signal(str)
    delivered = Signal(object, str)
    preview = Signal(str)
    def __init__(self, client, sample, config, read_only=False):
        super().__init__()
        self.client, self.sample, self.config = client, sample, config
        self.read_only = read_only
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.data = {}
        self.color_plan = None
        try:
            self.last_color = "#" + normalize_color(load_json(config / "keyboard-color.json", "#a00000"))
        except (OSError, ValueError):
            self.last_color = "#a00000"
        self.busy = False
        self.stopped = False
        self.applying = False
        self.pending = None
        self.sampler_timer = QTimer(self, interval=2000)
        self.sampler_timer.timeout.connect(self.poll)
        self.delivered.connect(self.accept, Qt.ConnectionType.QueuedConnection)
        self.sampler_timer.start()

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self.data

    def submit(self, kind, fn):
        if self.stopped:
            return
        def work():
            try:
                self.delivered.emit(fn(), kind)
            except Exception as exc:
                self.delivered.emit(str(exc), kind + "-error")
        self.pool.submit(work)

    @Slot()
    def poll(self):
        if not self.busy and not self.applying:
            self.busy = True
            def sample():
                status = decorate(self.client.status(), self.sample(), self.config)
                status["color_backend"] = color_backend(status["controls"], status["dmi"]["product_name"],
                                                        allow_login=not isinstance(self.client, Demo))
                status["chosen_color"] = self.last_color
                return status
            self.submit("sample", sample)

    @Slot(str, str)
    def plan(self, key, value):
        self.start({key: value}, False)

    @Slot()
    def keyboardOn(self):
        try:
            controls = self.data.get("controls", {})
            settings = light_on(controls)
            self.start(settings, False, {key: controls[key]["value"] for key in settings})
        except ValueError as exc:
            self.notice.emit(str(exc))

    @Slot(str)
    def planColor(self, rgb):
        if self.applying:
            return
        self.pending = self.color_plan = None
        self.applying = True
        backend = self.data.get("color_backend", "")
        controls = self.data.get("controls", {})
        def calculate():
            color = "#" + normalize_color(rgb)
            settings, expected = {}, {}
            if backend == "login":
                login_color(color)
            else:
                settings = color_settings(backend, color, controls)
                plan = self.client.run(settings, False)
                expected = {s["control"]: s["before"] for s in plan["changes"]}
            return backend, color, settings, expected
        self.submit("color-preview", calculate)

    @Slot()
    def restore(self):
        self.start({}, True)

    def start(self, settings, restore, expected=None):
        if self.applying:
            return
        self.applying = True
        self.pending = self.color_plan = None
        def calculate():
            result = self.client.run(settings, False, restore, expected)
            return settings, restore, result
        self.submit("preview", calculate)

    @Slot()
    def confirm(self):
        if self.read_only or self.applying:
            return
        if self.color_plan:
            backend, color, settings, expected = self.color_plan
            self.color_plan = None
            self.applying = True
            def apply():
                if backend == "login":
                    login_color(color, apply=True)
                else:
                    self.client.run(settings, True, expected=expected)
                return color
            self.submit("color-applied", apply)
        elif self.pending:
            settings, restore, plan = self.pending
            expected = {s["control"]: s["before"] for s in plan["changes"]}
            self.pending = None
            self.applying = True
            self.submit("applied", lambda: self.client.run(settings, True, restore, expected))

    @Slot(object, str)
    def accept(self, result, kind):
        if kind.startswith("sample"):
            self.busy = False
        else:
            self.applying = False
        if kind.endswith("-error"):
            self.notice.emit(result)
        elif kind == "sample":
            self.data = result
            self.changed.emit()
        elif kind == "color-preview":
            self.color_plan = result
            backend, color, _, _ = result
            message = f"Aplicar {color.upper()} a todo el teclado."
            if backend == "login":
                message += " KDE usará este color al iniciar sesión si el encendido automático está activo."
            self.preview.emit(message)
        elif kind == "color-applied":
            self.last_color = result
            self.data["chosen_color"] = result
            self.changed.emit()
            try:
                save_json(self.config / "keyboard-color.json", result)
            except OSError:
                self.notice.emit("Color aplicado. No se pudo guardar la muestra local.")
            else:
                self.notice.emit(f"Color {result.upper()} confirmado por el controlador.")
            self.poll()
        elif kind == "preview":
            self.pending = result
            lines = [f"{s['control']}   {s['before']} → {s['after']}" for s in result[2]["changes"]
                     if s["before"] != s["after"]]
            if lines:
                self.preview.emit("\n".join(lines))
            else:
                self.pending = None
                self.notice.emit("El equipo ya tiene estos valores.")
        elif kind == "saved":
            self.notice.emit(f"Perfil guardado: {result}")
        else:
            self.notice.emit("Cambio confirmado por el controlador.")
            self.poll()

    @Slot(str, str, str)
    def savePreset(self, name, key, value):
        if self.applying:
            return
        self.applying = True
        def save():
            settings = {key: value}
            self.client.run(settings)
            Presets(self.config).save("presets", name.strip(), settings)
            return name
        self.submit("saved", save)

    @Slot(str)
    def kdeSettings(self, module):
        if module in ("kcm_access", "kcm_keys"):
            try:
                subprocess.Popen(["kcmshell6", module])
            except OSError as exc:
                self.notice.emit(str(exc))

    @Slot()
    def stop(self):
        self.stopped = True
        self.sampler_timer.stop()
        self.pool.shutdown(wait=True, cancel_futures=True)


def icon():
    pix = QPixmap(64, 64)
    pix.fill(QColor("#202023"))
    p = QPainter(pix)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ff824b"))
    for x, y in ((11, 33), (26, 23), (41, 12)):
        p.drawRect(x, y, 10, 52-y)
    p.end()
    return QIcon(pix)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="desactivar Aplicar durante la sesión")
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Nitro Native")
    app.setDesktopFileName("io.github.NitroNative")
    app.setWindowIcon(icon())
    QQuickStyle.setStyle("Material")
    if args.demo:
        client = Demo()
        rgb = client.hw.sys / "bus/platform/devices/acer-wmi/four_zoned_kb"
        rgb.mkdir(exist_ok=True, parents=True)
        (rgb / "four_zone_mode").write_text("0,0,100,0,0,0,0")
        (rgb / "per_zone_mode").write_text("a00000,a00000,a00000,a00000,100")
        bridge = Bridge(client, client.sample, client.root / "config", args.dry_run)
    else:
        from .bus import Remote
        bridge = Bridge(Remote(), Sampler().sample, user_dir(), args.dry_run)
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("controller", bridge)
    ctx.setContextProperty("demoMode", args.demo)
    ctx.setContextProperty("readOnlySession", args.dry_run)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Main.qml").resolve())))
    if not engine.rootObjects():
        bridge.stop()
        return 1
    window = engine.rootObjects()[0]
    tray = QSystemTrayIcon(app.windowIcon(), app)
    def show():
        window.show()
        window.raise_()
        window.requestActivate()
    if QSystemTrayIcon.isSystemTrayAvailable():
        menu = QMenu()
        menu.addAction("Abrir Nitro Native", show)
        menu.addAction("Salir", app.quit)
        tray.setContextMenu(menu)
        tray.setToolTip("Nitro Native")
        tray.activated.connect(lambda why: show() if why == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        app.setQuitOnLastWindowClosed(False)
    bridge.poll()
    app.aboutToQuit.connect(bridge.stop)
    return app.exec()
