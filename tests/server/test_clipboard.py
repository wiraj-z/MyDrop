import json
from dataclasses import replace

from .support import ServerCase


class ClipboardTests(ServerCase):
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
        for options in [{"mode": "send"}, {"mode": "receive"}, {"text_bytes": 0}]:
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
