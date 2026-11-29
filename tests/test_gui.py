import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_gui(writable=False):
    from PySide6.QtCore import QObject, QMetaObject, QTimer
    from PySide6.QtGui import QColor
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
    if writable:
        # Verify the same controls in a writable simulation with no host hardware.
        from unittest.mock import patch
        observed = []
        def color_only(app):
            window = next(w for w in app.topLevelWindows() if w.title() == "Nitro Native")
            def choose():
                bridge = QQmlEngine.contextForObject(window).contextProperty("controller")
                bridge.planColor("#00FF80")
                def apply(_):
                    bridge.confirm()
                def finished(message):
                    try:
                        assert "confirmado" in message, message
                        assert bridge.client.status()["controls"]["lighting"]["value"] == "zones:00ff80,00ff80,00ff80,00ff80,100"
                        assert (bridge.config / "keyboard-color.json").read_text() == '"#00ff80"'
                        observed.append(True)
                    finally:
                        app.quit()
                bridge.preview.connect(apply)
                bridge.notice.connect(finished)
            QTimer.singleShot(700, choose)
            QTimer.singleShot(5000, app.quit)
            return execute()
        execute = QApplication.exec
        with patch.object(QApplication, "exec", color_only):
            assert gui.main(["--demo"]) == 0
        assert observed == [True]
        return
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
                        choose = window.findChild(QObject, "chooseKeyboardColor")
                        assert choose.property("visible")
                        picker = window.findChild(QObject, "keyboardColorDialog")
                        QMetaObject.invokeMethod(choose, "clicked")
                        assert picker.property("visible")
                        picker.setProperty("selectedColor", QColor("#11aaff"))
                        QMetaObject.invokeMethod(picker, "accept")
                        def check_keyboard():
                            try:
                                assert dialog.property("visible")
                                assert bridge.color_plan[0:2] == ("lighting", "#11aaff")
                                bridge.confirm()
                                assert "11aaff" not in bridge.client.status()["controls"]["lighting"]["value"]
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
    def test_offscreen_confirm_color(self):
        with tempfile.TemporaryDirectory() as cache:
            subprocess.run([sys.executable, __file__, "color"], check=True, timeout=15,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                                "XDG_CACHE_HOME": cache})

    def test_offscreen_monitor_and_profile_preview(self):
        with tempfile.TemporaryDirectory() as cache:
            subprocess.run([sys.executable, __file__, "smoke"], check=True, timeout=15,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                                "XDG_CACHE_HOME": cache, "QT_QUICK_CONTROLS_STYLE": "Material"})


if __name__ == "__main__":
    run_gui(writable=sys.argv[-1] == "color")
