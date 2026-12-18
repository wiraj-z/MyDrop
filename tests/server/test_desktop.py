import unittest
from pathlib import Path
from unittest.mock import patch


class Desktop(unittest.TestCase):
    def test_tray_actions_and_notifications(self):
        from unittest.mock import MagicMock

        from mydrop.desktop import run_tray

        server, tray = MagicMock(), MagicMock()
        server.settings.folder = Path.cwd()
        server.peers = {"browser": "127.0.0.1"}
        tray.MenuItem.side_effect = lambda title, action, **kw: (title, action)
        tray.Menu.side_effect = lambda *items: items
        icon = tray.Icon.return_value

        def use_tray():
            menu = tray.Icon.call_args.args[3]
            menu[0][1]()
            self.assertIn("127.0.0.1", menu[1][0](None))
            menu[2][1]()
            server.notify("file.txt")
            menu[3][1]()

        icon.run.side_effect = use_tray
        with (
            patch.dict("sys.modules", {"PIL": MagicMock(), "pystray": tray}),
            patch("mydrop.desktop.webbrowser.open") as launch,
        ):
            run_tray(server, "http://localhost/")
            launch.assert_any_call("http://localhost/")
            launch.assert_any_call(Path.cwd().as_uri())
        icon.notify.assert_called_once_with("Received file.txt", "MyDrop")
        icon.stop.assert_called_once()
        server.shutdown.assert_called_once()
        self.assertIsNone(server.notify)

    def test_missing_desktop_extra(self):
        from mydrop.desktop import run_tray

        with (
            patch.dict("sys.modules", {"pystray": None}),
            self.assertRaisesRegex(SystemExit, "desktop extra"),
        ):
            run_tray(None, "")
