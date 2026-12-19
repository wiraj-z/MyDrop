import json
import threading
from dataclasses import replace
from http.client import HTTPConnection
from unittest.mock import patch

from .support import ServerCase


class EventTests(ServerCase):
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
            self.assertGreater(json.loads(self.request("GET", "_app/files")[1])["version"], 0)

    def test_manual_refresh_and_single_connection(self):
        self.server.settings = replace(self.settings, connections=1)
        listing = json.loads(self.request("GET", "_app/files")[1])
        self.assertEqual(listing["parallel"], 1)
        self.assertEqual(self.request("GET", "_app/events")[0], 404)
        self.server.settings = replace(self.settings, refresh=0)
        self.assertEqual(self.request("GET", "_app/events")[0], 404)

    def test_stream_capacity_leaves_room_for_requests(self):
        self.server.stream_slots = threading.BoundedSemaphore(1)
        with self.server.stream_slots:
            self.assertEqual(self.request("GET", "_app/events")[0], 503)
            self.assertEqual(self.request("GET", "_app/files")[0], 200)

    def test_watcher_failure_still_allows_manual_refresh(self):
        with patch("watchfiles.watch", side_effect=OSError):
            self.server.watch_folder()
        self.assertTrue(self.server.watch_failed)
        (self.folder / "example.txt").touch()
        listing = json.loads(self.request("GET", "_app/files")[1])
        self.assertEqual(listing["files"][0]["name"], "example.txt")
