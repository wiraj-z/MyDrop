import errno
import hashlib
import io
import json
import zipfile
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mydrop.http.downloads import identity

from .support import ServerCase


class FileTests(ServerCase):
    def request_archive(self, url="_app/all.zip"):
        response = self.request("GET", url)
        # The client can finish reading before the handler closes the ZIP and releases its slot.
        slot = self.server.archive_slot
        self.assertTrue(slot.acquire(timeout=2), "ZIP handler did not release the archive slot")
        slot.release()
        return response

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

    def test_private_files(self):
        (self.folder / ".upload-test.tmp").write_bytes(b"secret")
        (self.folder / "link").symlink_to(__file__)
        for name in ["%2eupload-test.tmp", "link", "..%2Ftest", "..%5Ctest", "%00"]:
            self.assertEqual(self.request("GET", name)[0], 404)
        self.assertEqual(self.request("PUT", ".upload-test.tmp", b"x")[0], 404)
        self.assertEqual(self.request("GET", "", key="wrong")[0], 404)

    def test_hidden_files_are_private(self):
        (self.folder / ".hidden").write_bytes(b"secret")
        self.assertEqual(self.request("GET", ".hidden")[0], 404)
        self.assertEqual(self.request("PUT", ".hidden", b"secret")[0], 404)
        self.assertEqual(json.loads(self.request("GET", "_app/files")[1])["files"], [])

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
        status, data = self.request_archive()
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
            self.assertEqual(self.request("GET", "file", headers={"Range": header})[0], 416)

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

    def test_archive_manifest_and_stale_listing(self):
        expected = {"猫.txt": b"abc", "empty": b"", "large": bytes(range(256)) * 4096}
        for name, content in expected.items():
            (self.folder / name).write_bytes(content)
        listing = json.loads(self.request("GET", "_app/files")[1])
        url = "_app/all.zip?listing=" + listing["archive"]
        status, data = self.request_archive(url)
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertCountEqual(archive.namelist(), expected)
            for name, content in expected.items():
                self.assertEqual(
                    hashlib.sha256(archive.read(name)).digest(), hashlib.sha256(content).digest()
                )
        (self.folder / "empty").unlink()
        self.assertEqual(self.request_archive(url)[0], 409)
        self.server.settings = replace(self.settings, mode="receive")
        self.assertEqual(self.request_archive(url)[0], 403)

    def test_archive_never_serves_a_partial_zip(self):
        import tempfile

        for name in ("a", "b"):
            (self.folder / name).write_bytes(b"data")
        for failure, status in [
            (PermissionError, 500),
            (FileNotFoundError, 409),
            (OSError(errno.ENOSPC, "full"), 507),
        ]:
            with (
                tempfile.TemporaryFile() as output,
                patch("mydrop.http.downloads.tempfile.TemporaryFile", return_value=output),
                patch.object(Path, "open", side_effect=[(self.folder / "a").open("rb"), failure]),
                patch(
                    "mydrop.http.downloads.shared_files",
                    return_value=[(n, self.folder / n) for n in ("a", "b")],
                ),
            ):
                code, data = self.request_archive()
                self.assertEqual(code, status)
                self.assertFalse(zipfile.is_zipfile(io.BytesIO(data)))
            self.assertTrue(output.closed)

    def test_zip_rechecks_read_source_and_completed_manifest(self):
        path = self.folder / "file"
        path.write_bytes(b"before")
        with patch("os.fstat", side_effect=[path.stat(), self.folder.stat()]):
            self.assertEqual(self.request_archive()[0], 409)
        with patch.object(zipfile.ZipFile, "infolist", return_value=[]):
            self.assertEqual(self.request_archive()[0], 409)
        with patch("mydrop.http.downloads.safe_path", side_effect=[path, None]):
            self.assertEqual(self.request_archive()[0], 409)
        self.assertEqual(self.request_archive()[0], 200)

    def test_windows_archive_identity_uses_consistent_timestamps(self):
        attrs = {"st_dev": 1, "st_ino": 2, "st_size": 3, "st_mtime_ns": 4, "st_birthtime_ns": 5}
        listed = SimpleNamespace(**attrs, st_ctime_ns=5)
        opened = SimpleNamespace(**attrs, st_ctime_ns=6)
        with patch("mydrop.http.downloads.sys", platform="win32"):
            self.assertEqual(identity(listed), identity(opened))
            opened.st_birthtime_ns += 1
            self.assertNotEqual(identity(listed), identity(opened))

    def test_zip_rejects_descriptor_change_during_copy(self):
        path = self.folder / "file"
        path.write_bytes(b"data")
        before = path.stat()
        after = SimpleNamespace(
            st_dev=before.st_dev,
            st_ino=before.st_ino,
            st_size=before.st_size,
            st_mtime_ns=before.st_mtime_ns,
            st_birthtime_ns=getattr(before, "st_birthtime_ns", None),
            st_ctime_ns=before.st_ctime_ns + 1,
        )
        with patch("os.fstat", side_effect=[before, after]):
            self.assertEqual(self.request_archive()[0], 409)

    def test_archive_checks_space_changes_and_busy_state(self):
        path = self.folder / "sample"
        path.write_bytes(b"complete")
        with self.server.archive_slot:
            self.assertEqual(self.request("GET", "_app/all.zip")[0], 503)
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free = 0
            self.assertEqual(self.request_archive()[0], 507)
        with patch("mydrop.http.downloads.safe_path", return_value=None):
            self.assertEqual(self.request_archive()[0], 409)
        with patch("mydrop.http.downloads.tempfile.gettempdir", return_value=str(self.folder)):
            self.assertEqual(self.request_archive()[0], 503)
        with path.open("rb") as src, patch.object(Path, "open", return_value=src):
            src.seek(0, 2)
            self.assertEqual(self.request_archive()[0], 409)
        with patch("os.fstat", return_value=self.folder.stat()):
            self.assertEqual(self.request_archive()[0], 409)
        self.assertEqual(self.request_archive()[0], 200)
