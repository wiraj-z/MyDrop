import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from mydrop import MyDropServer, Settings
from mydrop.cli import main, show_qr
from mydrop.config import parse_args
from mydrop.server import local_ip


class Startup(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("mydrop.config.load_settings", return_value=Settings()))

    def test_bind_does_not_look_up_hostname(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        settings = Settings(folder=folder, host="127.0.0.1", port=0)
        with (
            patch("socket.getfqdn", side_effect=AssertionError("Unexpected hostname lookup")),
            MyDropServer(settings) as server,
        ):
            self.assertEqual((server.server_name, server.server_port), server.server_address)
            self.assertGreater(server.server_port, 0)

    def test_configuration(self):
        settings = Settings(
            folder=Path.cwd(),
            host="127.0.0.1",
            port=9000,
            timeout=0.5,
            max_bytes=10,
            reserve_bytes=5,
            refresh=0,
        )
        args = parse_args(
            [
                "--folder",
                ".",
                "--host",
                settings.host,
                "--port",
                "9000",
                "--refresh",
                "0",
                "--timeout",
                "0.5",
                "--max-bytes",
                "10",
                "--reserve-bytes",
                "5",
            ]
        )
        self.assertEqual(args, settings)

    def test_invalid_configuration(self):
        for option, value in [
            ("--connections", "0"),
            ("--cert", "cert.pem"),
            ("--expire", "nan"),
            ("--port", "65536"),
            ("--timeout", "0"),
            ("--timeout", "nan"),
            ("--refresh", "-1"),
            ("--refresh", "inf"),
            ("--max-bytes", "-1"),
            ("--reserve-bytes", "-1"),
        ]:
            with (
                self.subTest(option=option, value=value),
                redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as error:
                    parse_args([option, value])
                self.assertEqual(error.exception.code, 2)

    def test_keep_certificates_outside_share(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(["--folder", ".", "--cert", "public.pem", "--key", "private.pem"])

    def test_address_detection_and_fallback(self):
        with patch("mydrop.server.socket.socket") as factory:
            sock = factory.return_value.__enter__.return_value
            sock.getsockname.return_value = ("192.0.2.1", 1234)
            self.assertEqual(local_ip(), "192.0.2.1")
            sock.connect.side_effect = OSError
            self.assertEqual(local_ip(), "127.0.0.1")

    def test_qr_uses_bound_port_and_session_key(self):
        with (
            patch("sys.argv", ["mydrop.py"]),
            patch("mydrop.cli.MyDropServer") as factory,
            patch("mydrop.cli.manage"),
            patch("mydrop.cli.local_ip", return_value="127.0.0.1"),
            patch("qrcode.QRCode") as qr,
            redirect_stdout(io.StringIO()) as output,
        ):
            server = factory.return_value.__enter__.return_value
            server.server_address = ("0.0.0.0", 34567)
            server.key = "session"
            server.serve_forever.side_effect = KeyboardInterrupt
            main()
            url = "http://127.0.0.1:34567/session/"
            qr.return_value.add_data.assert_called_once_with(url)
            qr.return_value.print_ascii.assert_called_once()
            self.assertIn(url, output.getvalue())
            self.assertIn("Loopback", output.getvalue())
            for message in (
                "all IPv4",
                "unencrypted",
                "Approval is off",
                "Idle expiry",
                "reusable",
            ):
                self.assertIn(message, output.getvalue())
            factory.return_value.__exit__.assert_called_once()

    def test_qr_terminal_fallback(self):
        with patch("qrcode.QRCode") as qr, redirect_stdout(io.StringIO()) as output:
            qr.return_value.print_ascii.side_effect = UnicodeError
            show_qr("http://localhost/")
            self.assertIn("Type the address", output.getvalue())

    def test_missing_assets_explain_build_before_binding(self):
        with (
            patch("sys.argv", ["mydrop.py"]),
            patch.object(Path, "is_file", return_value=False),
            self.assertRaisesRegex(SystemExit, "npm run build"),
        ):
            main()
