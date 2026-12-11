import errno
import json
import socket
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mydrop import MyDropServer, Settings, parse_args


class Transfers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.settings = Settings(folder=self.folder, host="127.0.0.1", max_bytes=10,
                                 reserve_bytes=5, timeout=0.5)
        self.server = MyDropServer(self.settings)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, name, body=None, key=None):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(method, f"/{key or self.server.key}/{name}", body)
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
        with patch("mydrop.commit_upload", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.request("PUT", "retry", b"data")[0], 507)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual(self.request("PUT", "retry", b"data")[0], 201)
        self.assertEqual(self.request("GET", "retry"), (200, b"data"))

    def test_no_hard_links(self):
        with patch("mydrop.os.link", side_effect=OSError(errno.EPERM, "unsupported")):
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

    def test_limits(self):
        self.assertEqual(self.request("PUT", "large", bytes(11))[0], 413)
        with patch("mydrop.shutil.disk_usage", return_value=SimpleNamespace(free=15)):
            with self.server.reserve(7):
                self.assertEqual(self.request("PUT", "large", bytes(4))[0], 507)
            self.assertEqual(list(self.folder.iterdir()), [])
            self.assertEqual(self.request("PUT", "fits", bytes(10))[0], 201)

    def test_interrupted_or_stalled(self):
        for shutdown, status in [(True, b"400"), (False, b"408")]:
            with socket.create_connection(self.server.server_address, timeout=3) as conn:
                conn.sendall(f"PUT /{self.server.key}/file HTTP/1.0\r\nContent-Length: 5\r\n\r\na".encode())
                if shutdown:
                    conn.shutdown(socket.SHUT_WR)
                with conn.makefile("rb") as stream:
                    self.assertEqual(stream.read().split()[1], status)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_configuration(self):
        args = parse_args(["--folder", str(self.folder), "--host", self.settings.host,
                           "--timeout", "0.5", "--max-bytes", "10", "--reserve-bytes", "5"])
        self.assertEqual(args, self.settings)
