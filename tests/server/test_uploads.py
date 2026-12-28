import errno
import socket
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mydrop import MyDropServer

from .support import ServerCase


class UploadTests(ServerCase):
    def test_uploads_and_duplicates(self):
        for data in [b"hello", b"world"]:
            self.assertEqual(self.request("PUT", "a%20b", data)[0], 201)
        self.assertEqual(self.request("GET", "a%20b"), (200, b"hello"))
        self.assertEqual(self.request("GET", "a%20b%20%281%29"), (200, b"world"))
        self.assertEqual(self.request("PUT", "empty", b"")[0], 201)
        self.assertEqual(self.request("GET", "empty"), (200, b""))

    def test_write_failure_and_retry(self):
        with patch("mydrop.http.uploads.commit_upload", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.request("PUT", "retry", b"data")[0], 507)
        self.assertEqual(self.contents(), [])
        self.assertEqual(self.request("PUT", "retry", b"data")[0], 201)
        self.assertEqual(self.request("GET", "retry"), (200, b"data"))

    def test_no_hard_links(self):
        with patch("mydrop.storage.os.link", side_effect=OSError(errno.EPERM, "unsupported")):
            self.assertEqual(self.request("PUT", "test", b"data")[0], 201)
        self.assertEqual(self.request("GET", "test"), (200, b"data"))

    def test_fallback_has_no_empty_placeholder_for_readers(self):
        from mydrop.storage import rename_exclusive

        def check(source, destination):
            self.assertFalse(destination.exists())
            self.assertEqual(self.request("GET", "incoming")[0], 404)
            rename_exclusive(source, destination)

        with (
            patch("mydrop.storage.os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")),
            patch("mydrop.storage.rename_exclusive", side_effect=check) as publish,
        ):
            self.assertEqual(self.request("PUT", "incoming", b"ready")[0], 201)
            publish.assert_called_once()
        self.assertEqual(self.request("GET", "incoming"), (200, b"ready"))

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

    def test_concurrent_servers(self):
        active = self.folder / ".upload-active.tmp"
        active.write_bytes(b"progress")
        with MyDropServer(self.settings) as second:
            self.assertNotEqual(second.server_port, self.server.server_port)
            self.assertEqual(active.read_bytes(), b"progress")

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

    def test_receipts_after_duplicate_name_and_dismissal_in_either_mode(self):
        for mode, uid in [("both", "b" * 32), ("receive", "c" * 32)]:
            self.server.settings = replace(self.settings, mode=mode)
            name = f"{mode}.txt"
            (self.folder / name).write_bytes(b"original")
            headers = {"Upload-Id": uid}
            self.assertEqual(self.send_part(0, b"", total=0, name=name, **headers), 201)
            self.assertEqual(self.request("DELETE", "_app/partial", headers=headers)[0], 204)
            for _ in range(2):
                self.assertEqual(self.send_part(0, b"", total=0, name=name, **headers), 201)
            self.assertEqual((self.folder / name).read_bytes(), b"original")
            self.assertEqual((self.folder / f"{mode} (1).txt").read_bytes(), b"")
            self.assertFalse((self.folder / f"{mode} (2).txt").exists())

    def test_low_space_recovery_on_the_last_full_chunk(self):
        size = 4 * 1024 * 1024
        self.server.settings = replace(self.settings, max_bytes=size * 2, timeout=5)
        chunk = b"x" * size
        self.assertEqual(self.send_part(0, chunk, total=size * 2), 204)
        with patch("mydrop.server.shutil.disk_usage", return_value=SimpleNamespace(free=1)):
            # Admission can reject a request before the client finishes sending.
            conn = HTTPConnection(*self.server.server_address, timeout=5)
            self.addCleanup(conn.close)
            conn.request(
                "PUT",
                f"/{self.server.key}/movie",
                headers={
                    "Upload-Id": "a" * 32,
                    "Upload-Length": str(size * 2),
                    "Upload-Offset": str(size),
                    "Content-Length": str(size),
                },
            )
            with conn.getresponse() as response:
                self.assertEqual(response.status, 507)
        self.assertEqual(self.server._reserved, 0)
        self.assertEqual(self.send_part(size, chunk, total=size * 2), 201)
        self.assertEqual((self.folder / "movie").read_bytes(), chunk * 2)
        self.assertEqual(self.server._reserved, 0)

    def test_idle_and_expired_partials_and_receipts(self):
        store = self.server.transfers
        store.limit = 2
        self.assertEqual(self.send_part(0, b"abc"), 204)
        uid = "b" * 32
        self.assertEqual(self.send_part(0, b"saved!", **{"Upload-Id": uid}), 201)
        self.assertEqual(self.send_part(0, b"denied", **{"Upload-Id": "c" * 32}), 503)
        partial = store.items["a" * 32]
        partial.touched -= store.idle_seconds
        store.next_sweep = 0
        store.sweep()
        self.assertFalse(partial.path.exists())
        self.assertEqual(self.send_part(3, b"def"), 409)
        self.assertEqual(self.send_part(0, b"saved!", **{"Upload-Id": uid}), 201)
        self.assertEqual(self.send_part(0, b"abc"), 204)
        self.server.last_active -= self.settings.expire
        self.server.service_actions()
        self.assertEqual(list(store.items), [uid])
        self.assertEqual([p.read_bytes() for p in self.contents()], [b"saved!"])

    def test_busy_discard_and_expiry(self):
        import threading
        from concurrent.futures import Future, ThreadPoolExecutor

        from mydrop.storage import receive_chunk

        for cancel, data, expected in [
            (True, b"abcdef", 409),
            (False, b"abc", 204),
            (False, b"abcdef", 201),
        ]:
            entered, resume = Future(), threading.Event()

            def blocked(*args, entered=entered, resume=resume):
                entered.set_result(threading.current_thread())
                resume.wait(5)
                return receive_chunk(*args)

            with patch("mydrop.http.uploads.receive_chunk", blocked), ThreadPoolExecutor(1) as pool:
                response = pool.submit(self.send_part, 0, data)
                worker = entered.result(timeout=2)
                store = self.server.transfers
                if cancel:
                    self.assertEqual(
                        self.request("DELETE", "_app/partial", headers={"Upload-Id": "a" * 32})[0],
                        202,
                    )
                else:
                    store.next_sweep = 0
                    store.sweep(expired=True)
                self.assertTrue(store.items["a" * 32].path.exists())
                resume.set()
                self.assertEqual(response.result(), expected)
                # The client can receive headers before Transfers.use finishes cleanup.
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive())
                self.assertEqual(self.server._reserved, 0)
                self.assertFalse(list(self.folder.glob("*.tmp")))
        self.assertEqual((self.folder / "movie").read_bytes(), b"abcdef")

    def test_cancel_racing_publication_preserves_receipt(self):
        from mydrop.storage import commit_upload

        def publish(*args):
            saved = commit_upload(*args)
            self.assertFalse(self.server.transfers.discard("a" * 32))
            return saved

        with patch("mydrop.http.uploads.commit_upload", publish):
            self.assertEqual(self.send_part(0, b"abcdef"), 201)
        self.assertEqual(self.send_part(0, b"abcdef"), 201)
        self.assertEqual([p.read_bytes() for p in self.contents()], [b"abcdef"])

    def test_committed_upload_retains_receipt_when_cleanup_fails(self):
        store = self.server.transfers
        unlink = Path.unlink

        def fail_upload_cleanup(path, *, missing_ok=False):
            # FileLock also unlinks a probe while acquiring the writer on macOS.
            if path.parent == self.folder and path.match(f".upload-{store.owner}-*.tmp"):
                raise PermissionError
            return unlink(path, missing_ok=missing_ok)

        with patch.object(Path, "unlink", fail_upload_cleanup):
            self.assertEqual(self.send_part(0, b"abcdef"), 201)
        self.assertEqual(len(store.pending_cleanup), 1)
        store.next_sweep = 0
        store.sweep()
        self.assertFalse(store.pending_cleanup)
        self.assertEqual(self.send_part(0, b"abcdef"), 201)
        self.assertEqual(self.contents(), [self.folder / "movie"])
        self.assertEqual((self.folder / "movie").read_bytes(), b"abcdef")

    def test_failed_unlink_retried(self):
        self.assertEqual(self.send_part(0, b"abc"), 204)
        store = self.server.transfers
        with patch("pathlib.Path.unlink", side_effect=PermissionError):
            self.assertFalse(store.discard("a" * 32))
        store.next_sweep = 0
        store.sweep()
        self.assertEqual(self.contents(), [])

    def test_second_server_does_not_overcommit_space(self):
        with MyDropServer(self.settings) as second, second.transfers.writer:
            self.assertEqual(self.request("PUT", "file", b"abc")[0], 503)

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

    def test_invalid_chunk_metadata_and_cleanup_routes(self):
        self.assertEqual(self.request("PUT", "file", b"x", headers={"Upload-Id": "x"})[0], 400)
        self.assertEqual(self.request("DELETE", "file")[0], 404)
        self.assertEqual(self.request("DELETE", "_app/partial", key="wrong")[0], 404)
        self.assertEqual(self.request("POST", "", "wrong")[0], 404)
        self.assertEqual(self.contents(), [])

    def test_limits(self):
        self.assertEqual(self.request("PUT", "large", bytes(11))[0], 413)
        with patch("mydrop.server.shutil.disk_usage", return_value=SimpleNamespace(free=15)):
            with self.server.reserve(7):
                self.assertEqual(self.request("PUT", "large", bytes(4))[0], 507)
            self.assertEqual(self.contents(), [])
            self.assertEqual(self.request("PUT", "fits", bytes(10))[0], 201)

    def test_interrupted_or_stalled(self):
        for shutdown, status in [(True, b"400"), (False, b"408")]:
            with socket.create_connection(self.server.server_address, timeout=3) as conn:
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
        with patch("mydrop.storage.os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")):
            with patch("mydrop.storage.rename_exclusive", side_effect=PermissionError):
                self.assertEqual(self.request("PUT", "notes.txt", b"copy")[0], 500)
            self.assertEqual(self.contents(), [original])
            self.assertEqual(self.request("PUT", "notes.txt", b"copy")[0], 201)
        self.assertEqual(original.read_bytes(), b"original")
        self.assertEqual((self.folder / "notes (1).txt").read_bytes(), b"copy")
