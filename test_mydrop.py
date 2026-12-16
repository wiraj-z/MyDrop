import shutil
import ssl
import subprocess
from http.client import HTTPSConnection
import errno
import hashlib
import io
import json
import socket
import tempfile
import threading
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mydrop import MyDropServer, Settings
from mydrop.cli import main, show_qr
from mydrop.config import parse_args
from mydrop.server import local_ip


class Transfers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.settings = Settings(
            folder=self.folder,
            host="127.0.0.1",
            max_bytes=10,
            reserve_bytes=5,
            timeout=0.5,
        )
        self.server = MyDropServer(self.settings)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def contents(self):
        marker = Path(self.server.transfers.lease.lock_file)
        return [file for file in self.folder.iterdir() if file != marker]

    def test_shared_text_roundtrip_and_stale_clear(self):
        def current():
            return json.loads(self.request("GET", "_app/files")[1])["clipboard"]

        route = "_app/clipboard"
        original = {"If-Match": '"0"'}
        text = "  café 📎\n<hello>  "
        version = self.server.version
        self.assertEqual(current()["text"], "")
        self.assertEqual(self.request("PUT", route, text.encode(), headers=original)[0], 204)
        self.assertGreater(self.server.version, version)
        self.assertEqual(current()["text"], text)
        self.assertEqual(self.request("DELETE", route, headers=original)[0], 412)
        self.assertEqual(self.request("PUT", route, b"old", headers=original)[0], 412)
        self.assertEqual(current()["text"], text)
        self.assertEqual(self.request("DELETE", route, headers={"If-Match": '"1"'})[0], 204)
        self.assertEqual(current()["text"], "")
        self.assertEqual(self.contents(), [])

    def test_clipboard_limit_and_permissions(self):
        route = "_app/clipboard"
        self.server.settings = replace(self.settings, text_bytes=3)
        for body, status in [(b"", 400), (b"\xff", 400), ("📎".encode(), 413)]:
            self.assertEqual(self.request("PUT", route, body)[0], status)
        self.assertEqual(self.request("PUT", route, b"abc", key="other")[0], 404)
        self.server.settings = replace(self.settings, approve=True)
        self.assertEqual(self.request("PUT", route, b"abc")[0], 403)
        for options in [dict(mode="send"), dict(mode="receive"), dict(text_bytes=0)]:
            self.server.settings = replace(self.settings, **options)
            self.assertIsNone(json.loads(self.request("GET", "_app/files")[1])["clipboard"])
            self.assertEqual(self.request("PUT", route, b"abc")[0], 403)
            self.assertEqual(self.request("DELETE", route)[0], 403)

    def test_clipboard_expires_with_session(self):
        self.server.clipboard = "test"
        self.server.last_active -= self.settings.expire
        self.server.service_actions()
        self.assertEqual(self.server.clipboard, "")
        self.assertEqual(self.request("GET", "_app/files")[0], 410)

    def test_orphan_recovery(self):
        self.assertEqual(self.send_part(0, b"abc"), 204)
        active = self.server.transfers.items["a" * 32].path
        marker = self.folder / (".upload-" + "c" * 32 + ".lock")
        marker.touch()
        orphan = self.folder / (marker.stem + "-abcd.tmp")
        orphan.touch()
        with MyDropServer(self.settings):
            self.assertTrue(active.exists())
            self.assertFalse(orphan.exists())
            self.assertFalse(marker.exists())

    def request(self, method, name, body=None, key=None, headers=None):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(
                method, f"/{key or self.server.key}/{name}", body, headers or {}
            )
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_uploads_and_duplicates(self):
        for data in [b"hello", b"world"]:
            self.assertEqual(self.request("PUT", "a%20b", data)[0], 201)
        self.assertEqual(self.request("GET", "a%20b"), (200, b"hello"))
        self.assertEqual(self.request("GET", "a%20b%20%281%29"), (200, b"world"))
        self.assertEqual(self.request("PUT", "empty", b"")[0], 201)
        self.assertEqual(self.request("GET", "empty"), (200, b""))

    def test_listing_and_client(self):
        (self.folder / "app.js").write_bytes(b"user file")
        (self.folder / ".upload-hidden").write_bytes(b"private")
        self.assertEqual(self.request("GET", "app.js"), (200, b"user file"))
        for route in ["", "_app/app.js", "_app/style.css", "_app/files"]:
            self.assertEqual(self.request("GET", route, key="wrong")[0], 404)
            self.assertEqual(self.request("GET", route)[0], 200)
        self.assertEqual(self.request("PUT", "_app/app.js", b"x")[0], 404)
        listing = json.loads(self.request("GET", "_app/files")[1])
        self.assertEqual(listing["refresh"], self.settings.refresh)
        self.assertEqual(listing["maxBytes"], self.settings.max_bytes)
        self.assertEqual(len(listing["files"]), 1)
        self.assertEqual(listing["files"][0]["name"], "app.js")
        self.assertEqual(listing["files"][0]["size"], 9)

    def test_write_failure_and_retry(self):
        with patch("mydrop.server.commit_upload", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.request("PUT", "retry", b"data")[0], 507)
        self.assertEqual(self.contents(), [])
        self.assertEqual(self.request("PUT", "retry", b"data")[0], 201)
        self.assertEqual(self.request("GET", "retry"), (200, b"data"))

    def test_no_hard_links(self):
        with patch("mydrop.server.os.link", side_effect=OSError(errno.EPERM, "unsupported")):
            self.assertEqual(self.request("PUT", "test", b"data")[0], 201)
        self.assertEqual(self.request("GET", "test"), (200, b"data"))

    def test_private_files(self):
        (self.folder / ".upload-test.tmp").write_bytes(b"secret")
        (self.folder / "link").symlink_to(__file__)
        for name in ["%2eupload-test.tmp", "link", "..%2Ftest", "..%5Ctest", "%00"]:
            self.assertEqual(self.request("GET", name)[0], 404)
        self.assertEqual(self.request("PUT", ".upload-test.tmp", b"x")[0], 404)
        self.assertEqual(self.request("GET", "", key="wrong")[0], 404)

    def test_concurrent_servers(self):
        active = self.folder / ".upload-active.tmp"
        active.write_bytes(b"progress")
        with MyDropServer(self.settings) as second:
            self.assertNotEqual(second.server_port, self.server.server_port)
            self.assertEqual(active.read_bytes(), b"progress")

    def test_approval_and_expiration(self):
        self.server.settings = replace(self.settings, approve=True, verbose=True)
        with redirect_stdout(io.StringIO()) as log:
            self.assertEqual(self.request("GET", "_app/files")[0], 403)
            page = self.request("GET", "")[1]
            challenge, (code, _) = next(iter(self.server.pairings.items()))
            self.assertIn(challenge.encode(), page)
            self.assertNotIn(code.encode(), page)
            conn = HTTPConnection(*self.server.server_address, timeout=3)
            self.addCleanup(conn.close)
            form = f"id={challenge}&code={code}"
            conn.request("POST", f"/{self.server.key}/", form)
            with conn.getresponse() as response:
                self.assertEqual(response.status, 303)
                cookie = response.getheader("Set-Cookie").split(";")[0]
            self.assertEqual(self.request("POST", "", form)[0], 403)
            conn.request(
                "GET", f"/{self.server.key}/_app/files", headers={"Cookie": cookie}
            )
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
                response.read()
            self.server.last_active -= self.server.settings.expire
            self.assertEqual(self.request("GET", "")[0], 410)
        self.assertNotIn(self.server.key, log.getvalue())

    def test_mode_and_capacity(self):
        self.server.settings = replace(self.settings, mode="send")
        self.assertEqual(self.request("PUT", "public", b"a")[0], 403)
        self.server.settings = replace(self.settings, mode="receive")
        self.assertEqual(self.request("PUT", "public", b"a")[0], 201)
        self.assertEqual(self.request("GET", "public")[0], 403)
        self.assertEqual(json.loads(self.request("GET", "_app/files")[1])["files"], [])
        self.server.uploads = threading.BoundedSemaphore(1)
        with self.server.uploads:
            self.assertEqual(self.request("PUT", "busy", b"a")[0], 503)

    def test_hidden_files_are_private(self):
        (self.folder / ".hidden").write_bytes(b"secret")
        self.assertEqual(self.request("GET", ".hidden")[0], 404)
        self.assertEqual(self.request("PUT", ".hidden", b"secret")[0], 404)
        self.assertEqual(json.loads(self.request("GET", "_app/files")[1])["files"], [])

    def send_part(self, offset, data, total=6, name="movie", **extra):
        headers = {
            "Upload-Id": "a" * 32,
            "Upload-Length": str(total),
            "Upload-Offset": str(offset),
            "Upload-SHA256": hashlib.sha256(data).hexdigest(),
            **extra,
        }
        return self.request("PUT", name, data, headers=headers)[0]

    def test_verified_retry_and_duplicate_ack(self):
        self.assertEqual(self.send_part(0, b"abc"), 204)
        self.assertEqual(self.request("GET", "movie")[0], 404)
        self.assertEqual(self.send_part(0, b"abc"), 204)
        self.assertEqual(self.send_part(3, b"xyz", **{"Upload-SHA256": "bad"}), 422)
        self.assertEqual(self.send_part(3, b"def"), 201)
        self.assertEqual(self.send_part(3, b"def"), 201)
        self.assertEqual(self.request("GET", "movie"), (200, b"abcdef"))
        self.assertEqual(len(self.contents()), 1)

    def test_cancel_and_conflicts(self):
        self.assertEqual(self.send_part(0, b"a", total=11), 413)
        self.assertEqual(self.send_part(0, b"a", total=0), 400)
        self.assertEqual(self.send_part(0, b"a"), 204)
        self.assertEqual(self.send_part(2, b"a"), 409)
        self.assertEqual(self.send_part(1, b"a", name="other"), 409)
        self.assertEqual(
            self.request("DELETE", "_app/partial", headers={"Upload-Id": "a" * 32})[0],
            204,
        )
        self.assertEqual(self.contents(), [])
        self.assertEqual(self.send_part(0, b"", total=0), 201)

    def test_folder_privacy_zip_and_preview(self):
        self.assertEqual(self.request("PUT", "dir/pic.jpg", b"image")[0], 404)
        self.server.settings = replace(self.settings, folders=True)
        self.assertEqual(self.request("PUT", "dir/pic.jpg", b"image")[0], 201)
        self.assertEqual(self.request("GET", "dir/pic.jpg?preview"), (200, b"image"))
        self.assertEqual(self.request("PUT", "dir/../bad", b"x")[0], 404)
        (self.folder / "dir/.secret").touch()
        self.assertEqual(
            json.loads(self.request("GET", "_app/files")[1])["files"][0]["preview"],
            "image/jpeg",
        )
        status, data = self.request("GET", "_app/all.zip")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ["dir/pic.jpg"])
            self.assertEqual(archive.read("dir/pic.jpg"), b"image")

    def test_download_ranges(self):
        (self.folder / "file").write_bytes(b"abcdef")
        for header, data in [
            ("1-3", b"bcd"),
            ("3-", b"def"),
            ("-2", b"ef"),
            ("4-99", b"ef"),
        ]:
            self.assertEqual(
                self.request("GET", "file", headers={"Range": "bytes=" + header}),
                (206, data),
            )
        for header in ["bytes=99-", "bytes=2-1", "invalid"]:
            self.assertEqual(
                self.request("GET", "file", headers={"Range": header})[0], 416
            )

    def test_second_server_does_not_overcommit_space(self):
        with MyDropServer(self.settings) as second, second.transfers.writer:
            self.assertEqual(self.request("PUT", "file", b"abc")[0], 503)

    def test_live_updates(self):
        self.server.settings = replace(self.settings, refresh=0.1)
        conn = HTTPConnection(*self.server.server_address, timeout=4)
        self.addCleanup(conn.close)
        conn.request("GET", f"/{self.server.key}/_app/events")
        with conn.getresponse() as events:
            self.assertEqual(events.readline(), b"data: 0\n")
            self.assertEqual(events.readline(), b"\n")
            self.assertEqual(events.readline(), b": heartbeat\n")
            (self.folder / "change").touch()
            for _ in range(50):
                if events.readline().startswith(b"data: "):
                    break
            else:
                self.fail("missing update")
            self.assertGreater(
                json.loads(self.request("GET", "_app/files")[1])["version"], 0
            )

    def test_concurrent_large_transfers(self):
        from concurrent.futures import ThreadPoolExecutor

        content = bytes(range(256)) * 8192
        self.server.settings = replace(self.settings, max_bytes=len(content), timeout=5)
        notifications = []
        self.server.notify = notifications.append
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.request("PUT", "copy", content)[0], range(4)))
        self.assertEqual(results, [201] * 4)
        self.assertEqual(len(set(notifications)), 4)
        for file in self.contents():
            self.assertEqual(file.read_bytes(), content)

    def test_manual_refresh_and_single_connection(self):
        self.server.settings = replace(self.settings, connections=1)
        listing = json.loads(self.request("GET", "_app/files")[1])
        self.assertEqual(listing["parallel"], 1)
        self.assertEqual(self.request("GET", "_app/events")[0], 404)
        self.server.settings = replace(self.settings, refresh=0)
        self.assertEqual(self.request("GET", "_app/events")[0], 404)

    def test_invalid_chunk_metadata_and_cleanup_routes(self):
        self.assertEqual(self.request("PUT", "file", b"x", headers={"Upload-Id": "x"})[0], 400)
        self.assertEqual(self.request("DELETE", "file")[0], 404)
        self.assertEqual(self.request("DELETE", "_app/partial", key="wrong")[0], 404)
        self.assertEqual(self.request("POST", "", "wrong")[0], 404)
        self.assertEqual(self.contents(), [])

    def test_reject_invalid_pairing_and_limit_pending_requests(self):
        self.server.settings = replace(self.settings, approve=True, connections=1)
        with redirect_stdout(io.StringIO()):
            self.request("GET", "")
            first = next(iter(self.server.pairings))
            self.request("GET", "")
            self.assertNotIn(first, self.server.pairings)
            self.assertEqual(len(self.server.pairings), 1)
            self.assertEqual(self.request("POST", "", "x" * 1025)[0], 400)
            self.assertEqual(self.request("POST", "", "id=wrong&code=no")[0], 403)

    def test_send_only_server_does_not_create_lock_files(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with MyDropServer(replace(self.settings, folder=folder, mode="send")):
                self.assertEqual(list(folder.iterdir()), [])

    def test_limits(self):
        self.assertEqual(self.request("PUT", "large", bytes(11))[0], 413)
        with patch("mydrop.server.shutil.disk_usage", return_value=SimpleNamespace(free=15)):
            with self.server.reserve(7):
                self.assertEqual(self.request("PUT", "large", bytes(4))[0], 507)
            self.assertEqual(self.contents(), [])
            self.assertEqual(self.request("PUT", "fits", bytes(10))[0], 201)

    def test_interrupted_or_stalled(self):
        for shutdown, status in [(True, b"400"), (False, b"408")]:
            with socket.create_connection(
                self.server.server_address, timeout=3
            ) as conn:
                conn.sendall(
                    f"PUT /{self.server.key}/file HTTP/1.0\r\nContent-Length: 5\r\n\r\na".encode()
                )
                if shutdown:
                    conn.shutdown(socket.SHUT_WR)
                with conn.makefile("rb") as stream:
                    self.assertEqual(stream.read().split()[1], status)
            self.assertEqual(self.contents(), [])

    def test_invalid_upload_headers_leave_no_files(self):
        for lengths, expected in [
            ([], 411),
            (["-1"], 400),
            (["1", "2"], 400),
            (["abc"], 400),
        ]:
            with self.subTest(lengths=lengths):
                conn = HTTPConnection(*self.server.server_address, timeout=3)
                try:
                    conn.putrequest("PUT", f"/{self.server.key}/file")
                    for length in lengths:
                        conn.putheader("Content-Length", length)
                    conn.endheaders()
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, expected)
                        response.read()
                finally:
                    conn.close()
        self.assertEqual(self.request("PUT", "file", b"x", key="wrong")[0], 404)
        self.assertEqual(self.contents(), [])

    def test_fallback_preserves_existing_files_and_rolls_back_on_failure(self):
        original = self.folder / "notes.txt"
        original.write_bytes(b"original")
        with patch("mydrop.server.os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")):
            with patch("mydrop.server.os.replace", side_effect=PermissionError):
                self.assertEqual(self.request("PUT", "notes.txt", b"copy")[0], 500)
            self.assertEqual(self.contents(), [original])
            self.assertEqual(self.request("PUT", "notes.txt", b"copy")[0], 201)
        self.assertEqual(original.read_bytes(), b"original")
        self.assertEqual((self.folder / "notes (1).txt").read_bytes(), b"copy")

    def test_unreadable_files_and_assets(self):
        (self.folder / "file").write_bytes(b"data")
        with patch.object(Path, "open", side_effect=PermissionError):
            self.assertEqual(self.request("GET", "file")[0], 404)
            self.assertEqual(self.request("GET", "_app/style.css")[0], 500)
        with patch.object(Path, "iterdir", side_effect=PermissionError):
            self.assertEqual(self.request("GET", "_app/files")[0], 500)

    def test_download_headers_and_unicode(self):
        name = "%E7%8C%AB%20%23%25.txt"
        self.assertEqual(self.request("PUT", name, b"hello")[0], 201)
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request("GET", f"/{self.server.key}/{name}?download")
            with conn.getresponse() as response:
                self.assertEqual(
                    response.getheader("Content-Disposition"),
                    "attachment; filename*=UTF-8''" + name,
                )
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                self.assertEqual(response.getheader("Content-Length"), "5")
                self.assertEqual(response.read(), b"hello")
        finally:
            conn.close()


class Startup(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("mydrop.config.load_settings", return_value=Settings()))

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
        ):
            with self.assertRaisesRegex(SystemExit, "npm run build"):
                main()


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
        with patch.dict("sys.modules", {"pystray": None}):
            with self.assertRaisesRegex(SystemExit, "desktop extra"):
                run_tray(None, "")


class SecureSession(unittest.TestCase):
    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI is needed to create a test certificate")
    def test_tls_with_private_test_certificate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cert, key = root / "cert.pem", root / "key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                            "-keyout", str(key), "-out", str(cert), "-days", "1"],
                           check=True, capture_output=True)
            settings = Settings(folder=root / "files", host="127.0.0.1", cert=cert, key=key)
            with MyDropServer(settings) as server:
                worker = threading.Thread(target=server.handle_request)
                worker.start()
                conn = HTTPSConnection(*server.server_address, timeout=3,
                                       context=ssl.create_default_context(cafile=str(cert)))
                try:
                    conn.request("GET", f"/{server.key}/")
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        self.assertIn(b"MyDrop", response.read())
                finally:
                    conn.close()
                    worker.join(timeout=3)
