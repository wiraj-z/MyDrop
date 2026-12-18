import hashlib
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from mydrop import MyDropServer, Settings


class ServerCase(unittest.TestCase):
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

    def request(self, method, name, body=None, key=None, headers=None):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(method, f"/{key or self.server.key}/{name}", body, headers or {})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def send_part(self, offset, data, total=6, name="movie", **extra):
        headers = {
            "Upload-Id": "a" * 32,
            "Upload-Length": str(total),
            "Upload-Offset": str(offset),
            "Upload-SHA256": hashlib.sha256(data).hexdigest(),
            **extra,
        }
        return self.request("PUT", name, data, headers=headers)[0]
