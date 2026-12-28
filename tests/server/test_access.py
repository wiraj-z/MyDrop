import io
import json
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path

from mydrop import MyDropServer, Settings

from .support import ServerCase


class AccessTests(ServerCase):
    def test_approval_and_expiration(self):
        self.server.settings = replace(self.settings, approve=True, verbose=True)
        with redirect_stdout(io.StringIO()) as log, redirect_stderr(log):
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
                self.assertIn("HttpOnly; SameSite=Strict", response.getheader("Set-Cookie"))
                self.assertNotIn("Secure", response.getheader("Set-Cookie"))
                cookie = response.getheader("Set-Cookie").split(";")[0]
            self.assertEqual(self.request("POST", "", form)[0], 403)
            conn.request("GET", f"/{self.server.key}/_app/files", headers={"Cookie": cookie})
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
                response.read()
            self.server.last_active -= self.server.settings.expire
            self.assertEqual(self.request("GET", "")[0], 410)
        self.assertNotIn(self.server.key, log.getvalue())

    def test_protected_routes_follow_approval_and_expiry_in_all_modes(self):
        for mode in ("both", "send", "receive"):
            self.server.settings = replace(self.settings, mode=mode, approve=True)
            for method, route in [
                ("GET", "_app/events"),
                ("GET", "_app/files"),
                ("GET", "_app/app.js"),
                ("GET", "_app/style.css"),
                ("GET", "_app/all.zip"),
                ("GET", "file?preview"),
                ("GET", "file"),
                ("PUT", "file"),
                ("DELETE", "_app/partial"),
                ("PUT", "_app/clipboard"),
                ("DELETE", "_app/clipboard"),
            ]:
                with self.subTest(mode=mode, method=method, route=route):
                    self.assertEqual(self.request(method, route)[0], 403)
                    self.server.last_active -= self.settings.expire
                    self.assertEqual(self.request(method, route)[0], 410)
                    self.server.last_active += self.settings.expire
        self.assertEqual(self.contents(), [])

    def test_failed_code_consumed_and_new_session_rejects_old_link(self):
        self.server.settings = replace(self.settings, approve=True)
        with redirect_stdout(io.StringIO()):
            self.request("GET", "")
        challenge, (code, _) = next(iter(self.server.pairings.items()))
        for attempt in ("wrong", code):
            self.assertEqual(self.request("POST", "", f"id={challenge}&code={attempt}")[0], 403)
        with MyDropServer(self.settings) as fresh:
            self.assertNotEqual(fresh.key, self.server.key)
            self.assertFalse(fresh.devices)
            self.assertEqual(self.request("GET", "_app/files", key=fresh.key)[0], 404)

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


class SecureSession(unittest.TestCase):
    @unittest.skipUnless(
        shutil.which("openssl"), "OpenSSL CLI is needed to create a test certificate"
    )
    def test_tls_with_private_test_certificate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cert, key = root / "cert.pem", root / "key.pem"
            subprocess.run(
                [
                    "openssl",
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-subj",
                    "/CN=localhost",
                    "-addext",
                    "subjectAltName=IP:127.0.0.1",
                    "-keyout",
                    str(key),
                    "-out",
                    str(cert),
                    "-days",
                    "1",
                ],
                check=True,
                capture_output=True,
            )
            settings = Settings(folder=root / "files", host="127.0.0.1", cert=cert, key=key)
            with MyDropServer(settings) as server:
                worker = threading.Thread(target=server.handle_request)
                worker.start()
                conn = HTTPSConnection(
                    *server.server_address,
                    timeout=3,
                    context=ssl.create_default_context(cafile=str(cert)),
                )
                try:
                    conn.request("GET", f"/{server.key}/")
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        self.assertIn(b"MyDrop", response.read())
                    worker.join(timeout=3)
                    server.settings = replace(settings, approve=True)
                    server.pairings["test"] = ("test", time.monotonic())
                    worker = threading.Thread(target=server.handle_request)
                    worker.start()
                    conn.request("POST", f"/{server.key}/", "id=test&code=test")
                    with conn.getresponse() as approved:
                        self.assertEqual(approved.status, 303)
                        self.assertIn(
                            "HttpOnly; SameSite=Strict; Secure", approved.getheader("Set-Cookie")
                        )
                finally:
                    conn.close()
                    worker.join(timeout=3)
