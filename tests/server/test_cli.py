import io
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from mydrop.cli import main
from mydrop.config import Settings, config_path, parse_args, state_dir


class Configuration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Temporary directories can be reached through aliases such as macOS /var.
        self.home = Path(tmp.name).resolve()
        for location in ("user_config_path", "user_state_path"):
            mock = patch("mydrop.config." + location, return_value=self.home / location)
            mock.start()
            self.addCleanup(mock.stop)

    def write(self, text):
        config_path().parent.mkdir(exist_ok=True)
        config_path().write_text(text, encoding="utf-8")

    def test_config_init_roundtrip_and_exclusive_creation(self):
        self.assertEqual(parse_args([]), Settings())
        with redirect_stdout(io.StringIO()) as output:
            main(["config", "--init"])
        self.assertIn(str(state_dir()), output.getvalue())
        self.assertEqual(tomllib.loads(output.getvalue())["sharing"]["mode"], "both")
        self.assertEqual(parse_args([]), Settings())
        self.write("[server]\nport = 4444")
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            main(["config", "--init"])
        self.assertEqual(parse_args([]).port, 4444)

    def test_overrides_and_relative_paths(self):
        self.write("""
[server]
port = 7777
cert = "cert.pem"
key = "key.pem"
timeout = 42
[sharing]
folder = "../other folder"
approval = true
max_bytes = 2048
[clipboard]
enabled = false
max_bytes = 30
[desktop]
tray = true
""")
        saved = parse_args([])
        self.assertEqual(saved.folder, self.home / "other folder")
        self.assertEqual(saved.key, config_path().parent / "key.pem")
        self.assertEqual(saved.max_bytes, 2048)
        self.assertTrue(saved.approve)
        self.assertTrue(saved.tray)
        self.assertEqual(saved.text_bytes, 0)
        cli = parse_args(["--port", "0", "--no-approve", "--no-tray", "--text-bytes", "12"])
        self.assertEqual(cli.port, 0)
        self.assertEqual(cli.text_bytes, 12)
        self.assertFalse(cli.approve)
        self.assertFalse(cli.tray)
        self.assertEqual(cli.timeout, 42)

    def test_os_errors_have_a_cli_message_and_leave_no_partial_config(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError("denied")):
            for args in (["config", "--init"], ["status"]):
                with self.assertRaisesRegex(SystemExit, "MyDrop: denied"):
                    main(args)
        with (
            patch("mydrop.config.format_settings", side_effect=OSError("full")),
            self.assertRaisesRegex(SystemExit, "MyDrop: full"),
        ):
            main(["config", "--init"])
        self.assertFalse(config_path().exists())

    def test_invalid_values(self):
        for text in [
            "[broken",
            "a = 1",
            "[server]\nport = true",
            "[sharing]\nmode = 'x'",
            "[clipboard]\nenabled = 1",
            "[server]\nunknown = 4",
            "[sharing]\nfolder = ''",
        ]:
            self.write(text)
            with (
                self.subTest(text=text),
                self.assertRaises(SystemExit),
                redirect_stderr(io.StringIO()),
            ):
                parse_args([])


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(tmp)
        self.enterContext(patch("mydrop.config.user_state_path", return_value=self.home / "state"))
        self.enterContext(
            patch("mydrop.config.user_config_path", return_value=self.home / "config")
        )

    def output(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            main(args)
        return out.getvalue()

    def test_control_real_server(self):
        import os
        import threading
        import time

        from mydrop import MyDropServer
        from mydrop.session import manage, query, registry, sessions

        self.assertIn("No running", self.output("status"))
        with self.assertRaisesRegex(SystemExit, "No running"):
            main(["stop"])
        settings = Settings(host="127.0.0.1", folder=self.home / "files", approve=True)
        with MyDropServer(settings) as app:
            url = f"http://127.0.0.1:{app.server_port}/{app.key}/"
            started = threading.Event()

            def serve():
                with manage(app, url):
                    started.set()
                    app.serve_forever(0.01)

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            self.assertTrue(started.wait(5))
            try:
                record, info = sessions()[0]
                self.assertNotIn("url", info)
                self.assertNotIn(app.key, record.read_text())
                self.assertEqual(sessions(-1), [])
                if os.name == "posix":
                    self.assertEqual(record.stat().st_mode & 0o777, 0o600)
                self.assertIn("foreground", self.output("status", "--pid", str(os.getpid())))
                self.assertNotIn(app.key, self.output("status"))
                with patch("mydrop.cli.show_qr") as qr:
                    self.assertIn(url, self.output("qr"))
                    qr.assert_called_once_with(url)
                with patch("mydrop.cli.webbrowser.open", return_value=False) as launch:
                    self.assertIn(url, self.output("open"))
                    launch.assert_called_once_with(url)
                app.peers["tab"] = "127.0.0.1"
                app.pairings["abcdef00"] = ("1234", time.monotonic())
                self.assertIn("abcdef  1234", self.output("devices"))
                self.assertIn("127.0.0.1", self.output("devices"))
                self.assertNotIn("1234", record.read_text())
                app.last_active -= settings.expire
                with self.assertRaisesRegex(SystemExit, "expired"):
                    main(["qr"])
                self.assertIn("stopped", self.output("stop"))
                thread.join(3)
                self.assertFalse(thread.is_alive())
                self.assertFalse(record.exists())
                self.assertIsNone(query(record))
                self.assertEqual(list(registry().glob("*.json")), [])
            finally:
                if thread.is_alive():
                    app.shutdown()

    def test_drain_before_unregister(self):
        import threading
        from http.client import HTTPConnection

        from mydrop import MyDropServer
        from mydrop.session import manage, query, sessions
        from mydrop.storage import commit_upload

        settings = Settings(host="127.0.0.1", folder=self.home / "files")
        writing, release = threading.Event(), threading.Event()

        def blocked_commit(*args):
            writing.set()
            release.wait(10)
            return commit_upload(*args)

        with (
            MyDropServer(settings) as app,
            patch("mydrop.http.uploads.commit_upload", blocked_commit),
        ):
            started = threading.Event()

            def serve():
                with manage(app, "unused", background=True):
                    started.set()
                    app.serve_forever(0.01)

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            self.assertTrue(started.wait(5))
            conn = HTTPConnection(*app.server_address, timeout=5)
            try:
                record, _ = sessions()[0]
                conn.request("PUT", f"/{app.key}/file", b"accepted")
                self.assertTrue(writing.wait(3))
                self.assertIsNotNone(query(record, "stop"))
                self.assertIn("background  stopping", self.output("status"))
                with self.assertRaisesRegex(SystemExit, "stopping"):
                    main(["qr"])
                self.assertTrue(query(record, "stop")["stopping"])
                self.assertFalse((settings.folder / "file").exists())
                release.set()
                self.assertEqual(conn.getresponse().status, 201)
            finally:
                release.set()
                conn.close()
                app.shutdown()
                thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual((settings.folder / "file").read_bytes(), b"accepted")
            self.assertFalse(record.exists())

    def test_stop_timeout_reports_pending_work(self):
        from unittest.mock import Mock

        record = Mock()
        record.exists.return_value = True
        with (
            patch("mydrop.cli.sessions", return_value=[(record, {})]),
            patch("mydrop.cli.query", return_value={"stopping": True}),
            patch("mydrop.cli.time.monotonic", side_effect=[1, 7]),
        ):
            output = self.output("stop")
        self.assertIn("Active transfers may still finish", output)
        self.assertNotIn("MyDrop stopped", output)

    def test_background_launch_and_options(self):
        from unittest.mock import MagicMock

        from mydrop.session import start_background

        info = {
            "bound": "0.0.0.0",
            "background": True,
            "pid": 123,
            "url": "http://localhost/",
            "folder": "inbox",
        }
        with (
            patch("mydrop.session.sessions", return_value=[("record", info)]),
            self.assertRaisesRegex(SystemExit, "already running"),
        ):
            start_background([])
        child = MagicMock()
        child.poll.return_value = None
        with (
            patch("mydrop.session.subprocess.Popen", return_value=child) as create,
            patch("mydrop.session.sessions", side_effect=[[], [], [("record", info)]]),
            patch("mydrop.session.query", return_value=info),
            patch("mydrop.cli.show_qr"),
        ):
            output = self.output("start", "--background", "--approve")
            for message in (
                "Background PID 123",
                "one-time code",
                "all IPv4",
                "unencrypted",
                "Idle expiry",
                "reusable",
            ):
                self.assertIn(message, output)
            self.assertIn("--approve", create.call_args.args[0])
            self.assertNotIn("--background", create.call_args.args[0])
            self.assertTrue((state_dir() / "logs/mydrop.log").is_file())
        child.poll.return_value = 1
        with (
            patch("mydrop.session.subprocess.Popen", return_value=child),
            self.assertRaisesRegex(SystemExit, "startup"),
        ):
            start_background([])

    def test_install_status_requires_the_right_session(self):
        from scripts.check_install import running

        row = "PID 234  background  running  both  /tmp/two words"
        self.assertTrue(running(f"another session\r\n{row}\r\n", "234"))
        self.assertFalse(running(row, "23"))
        for state in ("expired", "stopping"):
            self.assertFalse(running(row.replace("running", state), "234"))
        for invalid in (
            "",
            "No running MyDrop session.",
            row.replace("both", "send"),
            row.replace("background", "foreground"),
        ):
            self.assertFalse(running(invalid, "234"))

    def test_command_errors(self):
        with self.assertRaisesRegex(SystemExit, "tray"):
            main(["start", "--tray", "--background"])
        with self.assertRaisesRegex(SystemExit, "Unknown command"):
            main(["bad"])
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            main(["--folder", str(state_dir())])
        with (
            patch("mydrop.cli.sessions", return_value=[("one", {}), ("two", {})]),
            self.assertRaises(SystemExit),
            redirect_stderr(io.StringIO()),
        ):
            main(["stop"])
