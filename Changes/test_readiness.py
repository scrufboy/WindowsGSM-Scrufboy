"""Only synthetic directories, volumes and process references."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import readiness as ready


@unittest.skipUnless(os.name == "nt", "Windows process API")
class ProcessFixture(unittest.TestCase):
    def test_query_only_the_test_interpreter(self):
        state, stamp, image = ready.windows_reference(os.getpid(), True)
        self.assertEqual(state, "running")
        self.assertGreater(stamp, 0)
        self.assertTrue(image and os.path.isabs(image))


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).absolute().parent / "obj"
        parent.mkdir(exist_ok=True)
        ready.guard.ordinary(parent.lstat(), True)
        temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.game = self.base / "private-game"
        self.save = self.base / "private-save"
        self.backup = self.base / "private-backup"
        for folder in (self.game, self.save, self.backup, self.base / "Changes"):
            folder.mkdir()
        self.exe = self.game / "private-process.exe"
        self.exe.write_bytes(b"non-executable fixture")
        self.cfg = self.game / "private-settings.cfg"
        self.cfg.write_bytes(b"secret marker")
        self.args = ["--server", "7", "--game-directory", str(self.game)]
        self.folders = ["--save-directory", str(self.save), "--backup-directory", str(self.backup),
                        "--config-file", str(self.cfg)]
        self.reference = ["--pid", "90271", "--created-filetime", "99112233", "--executable", str(self.exe)]
        self.enterContext(patch.object(ready.guard, "__file__", str(self.base / "Changes/backup_health.py")))
        self.enterContext(patch.object(ready, "WINDOWS", True))
        self.probe = self.enterContext(patch.object(ready, "windows_reference",
                                       return_value=("running", 99112233, str(self.exe))))
        self.usage = self.enterContext(patch.object(ready.shutil, "disk_usage",
                                       return_value=SimpleNamespace(free=1024 * ready.guard.MIB)))

    def cli(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = ready.main([*self.args, *extra])
        self.assertEqual(err.getvalue(), "")
        self.assertNotRegex(out.getvalue(), r"(?i)private|secret|\.cfg|\.exe|90271|99112233|[\\/]")
        return rc, json.loads(out.getvalue())

    def test_scoped_probe_never_reads_configuration_or_mutates_files(self):
        before = self.cfg.stat()
        with patch("builtins.open", side_effect=AssertionError()), patch("io.open", side_effect=AssertionError()), \
             patch.object(ready.os, "open", side_effect=AssertionError()), \
             patch.object(ready.os, "access", side_effect=AssertionError()):
            rc, report = self.cli(*self.folders, *self.reference)
        self.assertEqual((rc, report["status"]), (0, "checked"))
        self.assertEqual(report["process"], "reference_match")
        self.assertEqual(report["configuration"], ["present"])
        self.assertEqual(report["game"]["listing"], "listable")
        self.assertEqual(report["backups"][0]["listing"], "empty")
        self.assertEqual(report["write_access"], "not_tested")
        self.assertEqual(report["instance_ownership"], "not_verified")
        self.probe.assert_called_once_with(90271, True)
        self.assertEqual(self.cfg.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(self.cfg.read_bytes(), b"secret marker")
        self.assertEqual(set(self.game.iterdir()), {self.cfg, self.exe})
        self.assertFalse(list(self.backup.iterdir()))

    def test_missing_reference_data_is_explicit(self):
        rc, report = self.cli()
        self.assertEqual((rc, report["status"]), (2, "partial"))
        for field in ("saves", "backups", "configuration"):
            self.assertIsNone(report[field])
        self.assertEqual(report["process"], "not_supplied")
        self.probe.assert_not_called()

    def test_independent_paths_missing_directory_and_low_space(self):
        self.usage.side_effect = lambda folder: SimpleNamespace(
            free=(1023 if folder == self.save else 1024) * ready.guard.MIB)
        rc, report = self.cli(*self.folders, "--backup-directory", str(self.base / "missing"))
        self.assertEqual(rc, 1)
        self.assertEqual(report["game"]["space"], "enough")
        self.assertEqual(report["saves"][0]["space"], "low")
        self.assertEqual(report["backups"][0]["space"], "enough")
        self.assertEqual(report["backups"][1]["listing"], "missing")
        self.assertIsNone(report["backups"][1]["free_mib"])

    def test_denied_enumeration_does_not_hide_space_results(self):
        original = os.scandir

        def listing(folder):
            if folder == self.game:
                raise PermissionError("private details")
            return original(folder)
        with patch.object(ready.os, "scandir", side_effect=listing):
            rc, report = self.cli(*self.folders)
        self.assertEqual(rc, 1)
        self.assertEqual(report["game"]["listing"], "denied")
        self.assertEqual(report["game"]["space"], "enough")
        self.assertEqual(report["backups"][0]["listing"], "empty")

    def test_unknown_disk_and_empty_game(self):
        self.usage.side_effect = OSError("private details")
        self.args[-1] = str(self.save)
        rc, report = self.cli()
        self.assertEqual(rc, 1)
        self.assertEqual(report["game"]["listing"], "empty")
        self.assertEqual(report["game"]["space"], "unavailable")

    def test_reject_network_paths_parent_traversal_and_duplicates_of_config_files(self):
        os.link(self.cfg, self.base / "hardlink")
        self.args[-1] = r"\\private\share"
        rc, report = self.cli(*self.folders, "--save-directory", str(self.save / ".." / self.game.name))
        self.assertEqual(rc, 1)
        self.assertEqual(report["game"]["listing"], "unsafe")
        self.assertEqual(report["saves"][1]["listing"], "unsafe")
        self.assertEqual(report["configuration"], ["unsafe"])
        self.assertEqual(self.usage.call_count, 2)

    def test_linked_parent_stops_child_check(self):
        original = Path.lstat

        def reparse(path):
            if path == self.game:
                return SimpleNamespace(st_file_attributes=ready.guard.stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, "lstat", reparse):
            rc, report = self.cli(*self.folders, *self.reference)
        self.assertEqual(rc, 1)
        self.assertEqual(report["game"]["listing"], "unsafe")
        self.assertEqual(report["configuration"], ["unsafe"])
        self.probe.assert_not_called()

    def test_config_status_is_metadata_only(self):
        self.cfg.write_bytes(b"")
        rc, report = self.cli(*self.folders, "--config-file", str(self.game / "missing"))
        self.assertEqual(rc, 1)
        self.assertEqual(report["configuration"], ["empty", "missing"])

    def test_exited_denied_missing_and_reused_process(self):
        for reply, expected in [
            (("exited", None, None), "exited"),
            (("not_found", None, None), "not_found"),
            (("denied", None, None), "denied"),
            (("running", 22, str(self.exe)), "mismatch"),
            (("running", 99112233, str(self.base / "other.exe")), "mismatch"),
        ]:
            with self.subTest(expected=expected):
                self.probe.return_value = reply
                rc, report = self.cli(*self.folders, *self.reference)
                self.assertEqual(rc, 1)
                self.assertEqual(report["process"], expected)
                self.assertEqual(report["game"]["space"], "enough")

    def test_pid_alone_cannot_establish_ownership(self):
        rc, report = self.cli(*self.folders, "--pid", "90271")
        self.assertEqual((rc, report["process"]), (2, "running_unverified"))
        self.probe.assert_called_once_with(90271, False)
        with patch.object(ready, "WINDOWS", False):
            rc, report = self.cli(*self.reference)
        self.assertEqual((rc, report["process"]), (2, "unsupported"))

    def test_invalid_arguments_do_not_probe_processes_or_volumes(self):
        for args in (["--pid", "0"], ["--created-filetime", "1"], ["--minimum-free-mib", "-1"],
                     ["--config-file", "private"] * 5, ["--private", "secret"]):
            rc, report = self.cli(*args)
            self.assertEqual((rc, report), (3, {"status": "error", "reason": "invalid_arguments"}))
        self.probe.assert_not_called()
        self.usage.assert_not_called()

    def test_owner_identity_guard_precedes_target_checks(self):
        (self.base / "Build-Scrufboy.ps1").touch()
        rc, report = self.cli(*self.folders, *self.reference)
        self.assertEqual((rc, report["reason"]), (3, "identity"))
        self.probe.assert_not_called()
        self.usage.assert_not_called()


if __name__ == "__main__":
    unittest.main()
