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
        self.home = Path(tmp.name)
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
        self.write('[server]\nport = 4444')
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
folder = "other folder"
approval = true
max_bytes = 2048
[clipboard]
enabled = false
max_bytes = 30
[desktop]
tray = true
""")
        saved = parse_args([])
        self.assertEqual(saved.folder, config_path().parent / "other folder")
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

    def test_invalid_values(self):
        for text in ["[broken", "a = 1", "[server]\nport = true", "[sharing]\nmode = 'x'",
                     "[clipboard]\nenabled = 1", "[server]\nunknown = 4", "[sharing]\nfolder = ''"]:
            self.write(text)
            with self.subTest(text=text), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                parse_args([])
