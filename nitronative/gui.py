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
from .io import user_dir
from .keyboard import light_on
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
        self.busy = False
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
            self.submit("sample", lambda: decorate(self.client.status(), self.sample(), self.config))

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

    @Slot()
    def restore(self):
        self.start({}, True)

    def start(self, settings, restore, expected=None):
        if self.applying:
            return
        self.applying = True
        self.pending = None
        def calculate():
            result = self.client.run(settings, False, restore, expected)
            return settings, restore, result
        self.submit("preview", calculate)

    @Slot()
    def confirm(self):
        if self.pending and not self.applying and not self.read_only:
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
