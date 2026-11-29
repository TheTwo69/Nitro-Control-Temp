import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_gui():
    from PySide6.QtCore import QObject, QTimer
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQml import QQmlEngine
    from PySide6.QtWidgets import QApplication
    from nitronative import gui
    from nitronative.demo import Demo
    class DemoWithKeyboard(Demo):
        def __init__(self):
            super().__init__()
            led = self.hw.sys / "class/leds/acer::kbd_backlight"
            led.mkdir(parents=True)
            (led / "brightness").write_text("0")
            (led / "max_brightness").write_text("3")
    gui.Demo = DemoWithKeyboard
    execute = QApplication.exec
    result = []
    def observe(app):
        window = next(w for w in app.topLevelWindows() if w.title() == "Nitro Native")
        def sample_ready():
            try:
                assert window.property("history").toVariant(), "La GUI no recibió muestras"
                tabs = window.findChild(QObject, "tabs")
                tabs.setProperty("currentIndex", 1)
                window.setWidth(670)
                bridge = QQmlEngine.contextForObject(window).contextProperty("controller")
                bridge.plan("profile", "quiet")
                def ready():
                    try:
                        dialog = window.findChild(QObject, "previewDialog")
                        assert dialog.property("visible")
                        assert bridge.client.status()["controls"]["profile"]["value"] == "balanced"
                        bridge.confirm()  # Even programmatic activation is blocked during dry-run.
                        assert bridge.client.status()["controls"]["profile"]["value"] == "balanced"
                        assert not window.grabWindow().isNull()
                        dialog.close()
                        bridge.keyboardOn()
                        def check_keyboard():
                            try:
                                assert dialog.property("visible")
                                assert bridge.pending[0] == {"brightness": "2"}
                                bridge.confirm()
                                assert bridge.client.status()["controls"]["brightness"]["value"] == "0"
                                result.append("ok")
                            finally:
                                app.quit()
                        QTimer.singleShot(400, check_keyboard)
                    except Exception:
                        app.quit()
                        raise
                QTimer.singleShot(600, ready)
            except Exception:
                app.quit()
                raise
        QTimer.singleShot(950, sample_ready)
        QTimer.singleShot(5000, app.quit)
        return execute()
    QApplication.exec = observe
    assert gui.main(["--demo", "--dry-run"]) == 0
    assert result == ["ok"]


class GuiTests(unittest.TestCase):
    def test_offscreen_monitor_and_profile_preview(self):
        with tempfile.TemporaryDirectory() as cache:
            subprocess.run([sys.executable, __file__, "smoke"], check=True, timeout=15,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                                "XDG_CACHE_HOME": cache, "QT_QUICK_CONTROLS_STYLE": "Material"})


if __name__ == "__main__":
    run_gui()
