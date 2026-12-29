import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.publish_release import publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.files = [folder / "MyDrop-Linux.zip", folder / "checksums.txt"]
        for path in self.files:
            path.write_bytes(path.name.encode())
        self.lookup = self.enterContext(patch("scripts.publish_release.subprocess.check_output"))
        self.write = self.enterContext(patch("scripts.publish_release.subprocess.run"))
        self.command = ["gh", "release", "--repo", "owner/repo"]

    def publish(self, assets=None):
        pages = [[{"tag_name": "v0.1.0"}]]
        if assets is not None:
            pages.append([{"tag_name": "v0.1.1", "assets": assets}])
        self.lookup.side_effect = ["abc\n", json.dumps(pages)]
        publish("owner/repo", "v0.1.1", "abc", "notes.md", self.files)

    def asset(self, path):
        return {
            "name": path.name,
            "state": "uploaded",
            "digest": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    def test_create_release_with_verified_tag_and_notes(self):
        self.publish()
        self.write.assert_called_once_with(
            [
                *self.command,
                "create",
                "v0.1.1",
                "--verify-tag",
                "--notes-file",
                "notes.md",
                *self.files,
            ],
            check=True,
        )

    def test_empty_release_gets_all_files(self):
        self.publish([])
        self.write.assert_called_once_with(
            [*self.command, "upload", "v0.1.1", *self.files], check=True
        )

    def test_retry_uploads_only_missing_files(self):
        self.publish([self.asset(self.files[0])])
        self.write.assert_called_once_with(
            [*self.command, "upload", "v0.1.1", self.files[1]], check=True
        )

    def test_completed_release_needs_no_changes(self):
        self.publish([self.asset(path) for path in self.files])
        self.write.assert_not_called()

    def test_conflict_stops_upload_even_when_another_file_is_missing(self):
        for change in ({"digest": "sha256:other"}, {"digest": None}, {"state": "starter"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "checksums.txt"):
                self.publish([self.asset(self.files[1]) | change])
            self.write.assert_not_called()

    def test_moved_tag_or_failed_lookup_stops_publication(self):
        for results, error in [
            (["other"], ValueError),
            (["abc", subprocess.CalledProcessError(1, "gh")], subprocess.CalledProcessError),
        ]:
            self.lookup.side_effect = results
            with self.assertRaises(error):
                publish("owner/repo", "v0.1.1", "abc", "notes.md", self.files)
            self.write.assert_not_called()
