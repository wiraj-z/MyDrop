import hashlib
import io
import tarfile
import unittest

from scripts.package_source import library_files


class SourceTests(unittest.TestCase):
    def archive(self, names, kind=tarfile.REGTYPE):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            for name in names:
                member = tarfile.TarInfo(name)
                member.type = kind
                member.size = 4
                tar.addfile(member, io.BytesIO(b"code"))
        data = stream.getvalue()
        return data, hashlib.sha256(data).hexdigest()

    def test_only_verified_sources_are_unpacked(self):
        data, digest = self.archive(["upstream/lib/example.py"])
        self.assertEqual(
            library_files("example", data, digest), {"example/lib/example.py": b"code"}
        )
        with self.assertRaisesRegex(ValueError, "checksum"):
            library_files("example", data + b"changed", digest)

    def test_ambiguous_or_unsafe_entries_are_rejected(self):
        for path in ("top/../outside", "/top/file", "top/C:/file", r"top/..\file", "flat"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Unexpected"):
                library_files("example", *self.archive([path]))
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            library_files("example", *self.archive(["top/link"], tarfile.SYMTYPE))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            library_files("example", *self.archive(["top/file", "other/file"]))
