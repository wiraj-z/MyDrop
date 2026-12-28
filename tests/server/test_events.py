import json
import threading
import time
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

            def wait_for_update(after):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    line = events.readline()
                    self.assertTrue(line, "event stream closed")
                    if line.startswith(b"data: ") and (version := int(line[6:])) > after:
                        return version
                self.fail(f"missing update after version {after}")

            ready_version = wait_for_update(0)
            (self.folder / "change").touch()
            changed_version = wait_for_update(ready_version)
            listing = json.loads(self.request("GET", "_app/files")[1])
            self.assertGreaterEqual(listing["version"], changed_version)
            self.assertEqual([item["name"] for item in listing["files"]], ["change"])

    def test_shutdown_drains_download_and_live_stream(self):
        from concurrent.futures import ThreadPoolExecutor

        from mydrop.http.downloads import send_file

        self.server.settings = replace(self.settings, refresh=60, timeout=5)
        (self.folder / "download").write_bytes(b"complete")
        entered, release = threading.Event(), threading.Event()

        def blocked(*args):
            entered.set()
            release.wait(5)
            return send_file(*args)

        conn = HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", f"/{self.server.key}/_app/events")
        with (
            conn.getresponse() as stream,
            patch("mydrop.http.downloads.send_file", blocked),
            ThreadPoolExecutor(2) as pool,
        ):
            self.assertTrue(stream.readline().startswith(b"data:"))
            download = pool.submit(self.request, "GET", "download")
            self.assertTrue(entered.wait(3))
            self.server.shutdown()
            close = pool.submit(self.server.server_close)
            try:
                self.assertTrue(self.server.stopping.wait(2))
                self.assertFalse(close.done())
                stream.read()
            finally:
                release.set()
            self.assertEqual(download.result(), (200, b"complete"))
            close.result(timeout=3)
            self.assertFalse(self.server.peers)
            self.assertFalse(self.server.watcher.is_alive())

    def test_first_watch_poll_refreshes_without_file_events(self):
        with patch("watchfiles.watch", return_value=iter([set(), set()])) as watch:
            self.server.watch_folder()
        self.assertTrue(watch.call_args.kwargs["yield_on_timeout"])
        self.assertEqual(self.server.version, 1)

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
