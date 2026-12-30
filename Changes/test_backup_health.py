"""Synthetic fixtures only. Run with Python -B to suppress bytecode files."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile
import zlib

import backup_health as health


class NonSeeking(io.BytesIO):
    def seek(self, *args):
        raise io.UnsupportedOperation()


class HealthChecks(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).absolute().parent / "obj"
        parent.mkdir(exist_ok=True)
        health.ordinary(parent.lstat(), True)
        temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.folder = self.base / "private-folder"
        self.folder.mkdir()
        # Exercise public mode entirely inside the synthetic directory.
        location = self.base / "Changes"
        location.mkdir()
        self.enterContext(patch.object(health, "__file__", str(location / "backup_health.py")))

    def package(self, label="private-archive", entries=None, folder=None, method=zipfile.ZIP_DEFLATED,
                server=3, descriptor=False):
        path = (folder or self.folder) / f"WGSM-Backup-Server-{server}-{label}.zip"
        stream = NonSeeking() if descriptor else io.BytesIO()
        with warnings.catch_warnings(), zipfile.ZipFile(stream, "w", compression=method) as z:
            warnings.simplefilter("ignore", UserWarning)
            for info, data in entries if entries is not None else [("private-world/secret.db", b"private payload")]:
                z.writestr(info, data)
        path.write_bytes(stream.getvalue())
        return path

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = health.main(list(args) or ["--directory", str(self.folder), "--server", "3"])
        self.assertEqual(err.getvalue(), "")
        self.assertNotRegex(out.getvalue(), r"(?i)private|secret|\.zip|[\\/:]([\\/]|\w+[\\/])")
        return result, json.loads(out.getvalue())

    def outcome(self):
        return self.cli()[1]["newest"]["status"]

    def test_multiple_entries_descriptors_and_no_extraction(self):
        path = self.package(entries=[("worlds/", b""), ("worlds/one.db", os.urandom(600000)),
                                     ("config/game.json", b"{}")], descriptor=True)
        before = path.read_bytes()
        code, report = self.cli()
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "healthy")
        self.assertIs(type(report["server"]), int)
        self.assertEqual(report["server"], 3)
        self.assertEqual(report["newest"], report["last_readable"])
        self.assertEqual(report["newest"]["files"], 2)
        self.assertEqual(report["newest"]["bytes"], 600002)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [path])

    def test_crc_failure_falls_back_across_directories(self):
        other = self.base / "other"
        other.mkdir()
        good = self.package("newer-name", folder=other)
        bad = self.package("older-name", method=zipfile.ZIP_STORED)
        bad.write_bytes(bad.read_bytes().replace(b"private payload", b"private corrupt"))
        os.utime(good, (1700000000, 1700000000))
        os.utime(bad, (1700000100, 1700000100))
        self.package(server=30)
        code, report = self.cli("--directory", str(self.folder), "--directory", str(other), "--server", "3")
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "fallback")
        self.assertEqual(report["server"], 3)
        self.assertEqual(report["matched"], 2)
        self.assertEqual(report["newest"]["status"], "corrupt")
        self.assertEqual(report["last_readable"]["rank"], 2)
        self.assertEqual(report["last_readable"]["source"], 2)

    def test_nonmatching_names_and_nested_directories_ignored(self):
        self.package(server=31)
        nested = self.folder / "nested"
        nested.mkdir()
        self.package(folder=nested)
        (self.folder / "private.zip").write_bytes(b"other")
        code, report = self.cli()
        self.assertEqual(code, 2)
        self.assertEqual(report["status"], "no_matches")
        self.assertEqual(report["server"], 3)
        self.assertIsNone(report["newest"])

    def test_unsafe_member_paths_and_collisions(self):
        for names in (["../secret"], ["/private"], [r"C:\secret"], [r"..\secret"], ["a:stream"],
                      ["AUX.txt"], ["dir/."], ["folder//a"], ["ends "], ["x", "x"],
                      ["one/A", "One/a"], ["x", "X/y"], ["x/y", "x"], ["é", "e\u0301"]):
            with self.subTest(names=names):
                self.package(entries=[(name, b"payload") for name in names])
                self.assertEqual(self.outcome(), "unsafe")

    def test_archive_symlinks_devices_and_reparse_entries(self):
        for attr in ((stat.S_IFLNK | 0o777) << 16, stat.S_IFIFO << 16, stat.FILE_ATTRIBUTE_REPARSE_POINT):
            entry = zipfile.ZipInfo("private")
            entry.external_attr = attr
            self.package(entries=[(entry, b"target")])
            self.assertEqual(self.outcome(), "unsafe")

    def test_hidden_link_or_alternate_name_metadata(self):
        for kind in (0x000D, 0x756E, 0x7075):
            entry = zipfile.ZipInfo("safe")
            entry.extra = struct.pack("<HH4s", kind, 4, b"demo")
            self.package(entries=[(entry,b"value")])
            self.assertEqual(self.outcome(), "unsafe")

    def test_hardlinked_zip_never_opened(self):
        path = self.package()
        os.link(path, self.base / "second")
        with patch.object(health.os, "open", side_effect=AssertionError("unexpected read")):
            self.assertEqual(self.outcome(), "unsafe")

    def test_symbolic_directory_is_rejected_before_scan(self):
        alias = self.base / "private-link"
        try:
            alias.symlink_to(self.folder, target_is_directory=True)
        except OSError:
            # Windows accounts without symbolic link privilege still exercise
            # the reparse point check against the same read-only interface.
            alias.mkdir()
            original = Path.lstat

            def reparse(path):
                if path == alias:
                    return type("Junction", (), {"st_file_attributes": stat.FILE_ATTRIBUTE_REPARSE_POINT})()
                return original(path)
            self.enterContext(patch.object(Path, "lstat", reparse))
        code, report = self.cli("--directory", str(alias), "--server", "3")
        self.assertEqual((code,report["reason"]), (3,"unsafe"))

    def test_empty_truncated_unknown_compression_and_ratio(self):
        self.package(entries=[])
        self.assertEqual(self.outcome(), "empty")
        self.package(entries=[("file", b"")])
        self.assertEqual(self.outcome(), "empty")
        path = self.package()
        path.write_bytes(path.read_bytes()[:-1])
        self.assertEqual(self.outcome(), "corrupt")
        self.package(method=zipfile.ZIP_BZIP2)
        self.assertEqual(self.outcome(), "unsupported")
        self.package(entries=[("bomb", b"a" * 512000)])
        self.assertEqual(self.outcome(), "limit")

    def test_forged_uncompressed_length_and_matching_prefix_crc(self):
        path = self.package(entries=[("file", b"abcde" * 100)])
        data = bytearray(path.read_bytes())
        # A CRC check of the declared prefix alone would falsely pass.
        for offset in (14, data.index(b"PK\x01\x02") + 16):
            struct.pack_into("<I", data, offset, zlib.crc32(b"abcde"))
            struct.pack_into("<I", data, offset + 8, 5)
        path.write_bytes(data)
        self.assertEqual(self.outcome(), "corrupt")

    def test_metadata_and_total_limits(self):
        self.package(entries=[("a", b"one"), ("b", b"two")])
        for key in ("MAX_INPUT", "MAX_DIRECTORY", "MAX_ENTRIES", "MAX_COMPONENTS", "MAX_MEMBER", "MAX_OUTPUT"):
            with self.subTest(limit=key), patch.object(health, key, 1):
                self.assertEqual(self.outcome(), "limit")

    def test_history_bound_and_scan_deadline(self):
        for n in range(4):
            self.package(str(n)).write_bytes(b"incomplete")
        with patch.object(health, "MAX_CHECKS", 2):
            code, report = self.cli()
            self.assertEqual((code, report["status"], report["unchecked"]), (2, "no_readable", 2))
            self.assertEqual(report["server"], 3)
        with patch.object(health, "SECONDS", 0):
            code, report = self.cli()
            self.assertEqual((code, report["reason"]), (3, "limit"))

    def test_mutation_during_check_invalidates_readability(self):
        path = self.package()
        original = health.verify_payload

        def change(*args):
            original(*args)
            os.utime(path, (1700000000,1700000000))

        with patch.object(health, "verify_payload", side_effect=change):
            self.assertEqual(self.outcome(), "changed")

    def test_invalid_arguments_and_no_path_disclosure(self):
        for args in (["--server", "private"], ["--directory", str(self.folder), "--server", "03"],
                     ["--directory", str(self.base / "private-missing"), "--server", "3"],
                     ["--directory", "private-relative", "--server", "3"],
                     ["--directory", r"\\private\share", "--server", "3"],
                     ["--directory", str(self.folder), "--directory", str(self.folder), "--server", "3"]):
            code, report = self.cli(*args)
            self.assertEqual((code, report["status"]), (3, "error"))

    def test_owner_identity_is_required_before_enumeration(self):
        (self.base / "Build-Scrufboy.ps1").touch()
        (self.base / ".git").mkdir()
        (self.base / ".git/HEAD").write_text("ref: refs/heads/other")
        with patch.object(health.os, "scandir", side_effect=AssertionError("unexpected scan")):
            self.assertEqual(self.cli(), (3, {"status":"error", "reason":"identity"}))


if __name__ == "__main__":
    unittest.main()
