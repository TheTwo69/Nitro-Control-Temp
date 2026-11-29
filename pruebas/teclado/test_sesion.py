import os
import subprocess
from types import SimpleNamespace
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sesion


class SessionTests(unittest.TestCase):
    def test_only_active_local_graphical_login(self):
        for properties, allowed in [
            ("User=1000\nRemote=no\nActive=yes\nType=wayland\nClass=user", True),
            ("User=1000\nRemote=no\nActive=yes\nType=x11\nClass=user", True),
            ("User=1000\nRemote=yes\nActive=yes\nType=wayland\nClass=user", False),
            ("User=1001\nRemote=no\nActive=yes\nType=wayland\nClass=user", False),
            ("User=1000\nRemote=no\nActive=yes\nType=tty\nClass=user", False),
            ("User=1000\nRemote=no\nActive=no\nType=wayland\nClass=user", False)
        ]:
            with self.subTest(properties=properties), patch.object(
                    sesion, "run", side_effect=["1 1000 nitro seat0\n", properties]):
                self.assertEqual(sesion.graphical(1000), allowed)

    def test_dry_run_never_installs(self):
        with patch.object(sys, "argv", ["sesion.py", "--dry-run"]), patch.object(
                sesion, "graphical", return_value=True), patch.object(os, "geteuid", return_value=1000), patch.object(sesion, "run") as run:
            sesion.main()
        run.assert_called_once_with("/usr/bin/python3", "-I", str(sesion.HERE / "prueba.py"), "on", "--dry-run")

    def test_persistent_files_and_removal_without_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "src"
            src.mkdir()
            for name in ("prueba.py", "sesion.py", "linuwu_sense.ko"):
                (src / name).write_bytes(b"mock")
            app = root / "opt"
            with patch.multiple(sesion, HERE=src, APP=app, OWNER=app / "uid",
                                USER_UNIT=root / "user/unit", SYSTEM_UNIT=root / "system/unit",
                                RULE=root / "polkit/rule", MODULE_HASH=sesion.hashlib.sha256(b"mock").hexdigest()), \
                    patch.object(os, "geteuid", return_value=0), patch.dict(os.environ, SUDO_UID="1000"), \
                    patch.object(sesion.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="nitro")), \
                    patch.object(sesion, "run"):
                sesion.system_action("system-install")
                self.assertEqual(sesion.OWNER.read_text(), "1000")
                self.assertIn("graphical-session.target", sesion.USER_UNIT.read_text())
                self.assertIn("ConditionKernelVersion=", sesion.SYSTEM_UNIT.read_text())
                self.assertIn('action.lookup("verb") === "start"', sesion.RULE.read_text())
                sesion.system_action("system-install")
                sesion.system_action("system-remove")
                self.assertFalse(app.exists())
                self.assertFalse(sesion.RULE.exists())
                self.assertFalse(sesion.SYSTEM_UNIT.exists())
                self.assertFalse(sesion.USER_UNIT.exists())

    def test_first_start_failure_does_not_enable(self):
        calls = []
        def fake_run(*args):
            calls.append(args)
            if "restart" in args:
                raise subprocess.CalledProcessError(1, args)
        with patch.object(sys, "argv", ["sesion.py", "--install"]), patch.object(
                sesion, "graphical", return_value=True), patch.object(os, "geteuid", return_value=1000), \
                patch.object(sesion, "run", fake_run), self.assertRaises(subprocess.CalledProcessError):
            sesion.main()
        self.assertFalse(any("enable" in action for action in calls))

    def test_disable_removes_login_trigger_without_writing_keyboard(self):
        with patch.object(sys, "argv", ["sesion.py", "--disable"]), patch.object(
                os, "geteuid", return_value=1000), patch.object(sesion, "USER_UNIT", Path(__file__)), \
                patch.object(sesion, "enrolled"), patch.object(sesion, "run") as run:
            sesion.main()
        run.assert_called_once_with("/usr/bin/systemctl", "--user", "disable", "--now", sesion.UNIT)

    def test_color_requires_matching_graphical_account_and_valid_input(self):
        with tempfile.TemporaryDirectory() as temp:
            owner = Path(temp) / "uid"
            owner.write_text("1000")
            with patch.object(sesion, "OWNER", owner), patch.object(os, "geteuid", return_value=0), \
                    patch.dict(os.environ, PKEXEC_UID="1000"), patch.object(sesion, "graphical", return_value=True), \
                    patch.object(sesion, "run") as run, patch.object(sys, "argv", ["sesion.py", "color", "A1b2C3"]):
                sesion.main()
                run.assert_called_once_with("/usr/bin/python3", "-I", str(sesion.HERE / "prueba.py"),
                                            "on", "--apply", "--color", "a1b2c3")
                run.reset_mock()
                with patch.dict(os.environ, PKEXEC_UID="1001"), self.assertRaises(ValueError):
                    sesion.main()
                with patch.object(sys, "argv", ["sesion.py", "color", "1234"]), self.assertRaises(ValueError):
                    sesion.main()
                run.assert_not_called()
