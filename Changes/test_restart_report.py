"""B1–B6 acceptance fixtures. No game, live backup or configured profile access."""
import asyncio
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
import zipfile

sys.dont_write_bytecode = True
import restart_report as model

health = model.health
AT = datetime(2026, 12, 29, 10, tzinfo=timezone.utc)


class RestartCases(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        parent = Path(__file__).absolute().parent / "obj"
        parent.mkdir(exist_ok=True)
        health.ordinary(parent.lstat(), True)
        temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.folder = self.base / "private-archive"
        self.folder.mkdir()
        self.enterContext(patch.object(health, "__file__", str(self.base / "Changes/backup_health.py")))
        self.view = model.RestartView(1)

    def seed(self, hour, server=1, kind="valid", folder=None):
        name = f"WGSM-Backup-Server-{server}-private-{hour}.zip"
        path = (folder or self.folder) / name
        if kind == "corrupt":
            path.write_bytes(b"incomplete")
        else:
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("private/save.db", b"x" * 100000 if kind == "limit" else b"fixture")
        stamp = int(AT.replace(hour=hour).timestamp())
        os.utime(path, (stamp, stamp))
        return path

    async def scan(self, server):
        return await asyncio.to_thread(health.scan, [self.folder], server)

    async def test_b1_old_readable_after_returned_or_thrown_failure(self):
        path = self.seed(9)
        before = path.read_bytes()
        for error in (None, OSError("sensitive file detail")):
            with self.subTest(thrown=bool(error)):
                view = model.RestartView(1)
                backup = AsyncMock(return_value=False, side_effect=error)
                self.assertIs(await view.simulate_stop(AT, backup, stop_ok=True), True)
                backup.assert_awaited_once_with()
                await view.refresh(self.scan)
                result = view.display()
                current = result["attempt"]
                self.assertEqual(current["status"], "failed")
                self.assertEqual(current["state"], "Restarting")
                self.assertTrue(current["restart_may_continue"])
                self.assertEqual(current["at"], "2026-12-29T10:00:00Z")
                self.assertEqual(result["archive"]["exit_code"], 0)
                self.assertEqual(result["archive"]["status"], "healthy")
                self.assertEqual(result["archive"]["last_readable"]["modified_at"], "2026-12-29T09:00:00Z")
                self.assertEqual(result["fresh_restore_point"], "unverified")
                self.assertNotRegex(json.dumps(result), r"sensitive|private|save\.db")
                self.assertEqual(path.read_bytes(), before)

    async def test_b2_refresh_does_not_restart_pending_work(self):
        path = self.seed(9)
        before = path.read_bytes()
        calls = []
        gate = asyncio.Event()

        async def backup():
            calls.append("backup")
            await gate.wait()
            calls.append("complete")
            return True

        task = asyncio.create_task(self.view.simulate_stop(AT, backup, stop_ok=True))
        await asyncio.sleep(0)
        for _ in range(2):
            self.assertTrue(await self.view.refresh(self.scan))
            pending = self.view.display()["attempt"]
            self.assertEqual(pending["status"], "pending")
            self.assertFalse(pending["restart_may_continue"])
            self.assertFalse(task.done())
        self.assertEqual(calls, ["backup"])
        with self.assertRaises(RuntimeError):
            await self.view.simulate_stop(AT, backup, stop_ok=True)
        gate.set()
        self.assertTrue(await task)
        report = self.view.display()
        self.assertEqual(calls, ["backup", "complete"])
        self.assertEqual(report["attempt"]["status"], "succeeded")
        self.assertEqual(report["attempt"]["state"], "Restarting")
        self.assertEqual(report["archive"]["newest"]["modified_at"], "2026-12-29T09:00:00Z")
        self.assertEqual(report["fresh_restore_point"], "unverified")
        self.assertEqual(path.read_bytes(), before)

    async def test_b3_skip_reasons_and_ordinary_stop(self):
        for reason, options in [
            ("disabled", {"enabled": False}),
            ("unreadable_setting", {"enabled": None}),
            ("unclean_stop", {"stop_ok": False}),
            ("unconfirmed_exit", {"process": "missing"}),
            ("unconfirmed_exit", {"process": "live"}),
            ("unconfirmed_exit", {"process": "replaced"}),
            ("changed_state", {"still_restarting": False}),
            (None, {"restarting": False}),
            (None, {"restarting": False, "stop_ok": False}),
        ]:
            with self.subTest(options=options):
                backup, view = AsyncMock(), model.RestartView(1)
                options = {"stop_ok": True, **options}
                self.assertIs(await view.simulate_stop(AT, backup, **options), options["stop_ok"])
                backup.assert_not_called()
                current = view.display()["attempt"]
                self.assertEqual(current["status"], "skipped" if reason else "unknown")
                self.assertEqual(current.get("reason"), reason)

    async def test_b4_fallback_excludes_other_servers_and_nested_archives(self):
        first, second = self.seed(10, kind="corrupt"), self.seed(9)
        other = self.seed(11, server=2)
        nested = self.folder / "nested"
        nested.mkdir()
        decoy = self.seed(12, folder=nested)
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (first, second, other, decoy)}
        await self.view.refresh(self.scan)
        archive = self.view.display()["archive"]
        self.assertEqual((archive["matched"], archive["status"], archive["exit_code"]), (2, "fallback", 1))
        self.assertEqual((archive["newest"]["rank"], archive["newest"]["status"]), (1, "corrupt"))
        self.assertEqual(archive["last_readable"]["rank"], 2)
        self.assertEqual(before, {p:(p.read_bytes(), p.stat().st_mtime_ns) for p in before})

    async def test_b5_no_matches_limit_error_and_cleared_history(self):
        self.assertEqual(self.view.display()["archive"]["status"], "unknown")
        await self.view.refresh(self.scan)
        empty = self.view.display()["archive"]
        self.assertEqual((empty["status"], empty["exit_code"]), ("no_matches", 2))
        self.seed(1)
        for hour in range(2, 10):
            self.seed(hour, kind="limit")
        await self.view.refresh(self.scan)
        bounded = self.view.display()["archive"]
        self.assertEqual((bounded["status"], bounded["exit_code"]), ("no_readable", 2))
        self.assertEqual((bounded["matched"], bounded["unchecked"]), (9, 1))
        self.assertEqual(bounded["newest"]["status"], "limit")
        self.assertIsNone(bounded["last_readable"])
        await self.view.simulate_stop(AT, AsyncMock(return_value=True), stop_ok=True)
        await self.view.refresh(AsyncMock(side_effect=PermissionError("private")))
        self.view.clear_history()
        result = self.view.display()
        self.assertEqual(result["attempt"]["status"], "unknown")
        self.assertEqual((result["archive"]["status"], result["archive"]["exit_code"]), ("error", 3))
        self.assertIsNone(result["archive"]["newest"])
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(model.archive_summary({"status":"error", "reason":"unavailable"}, 1)["exit_code"], 3)
        self.assertEqual(model.archive_summary(None, 1)["status"], "unknown")

    async def test_b6_ignore_late_other_server_and_same_server_scans(self):
        self.seed(9)
        self.seed(11, server=2, kind="corrupt")
        for selected in (2, 1):
            self.view.select(1)
            started, release = asyncio.Event(), asyncio.Event()

            async def slow(key):
                self.assertEqual(key, 1)
                started.set()
                await release.wait()
                return {"status": "error"}

            old = asyncio.create_task(self.view.refresh(slow))
            await started.wait()
            self.assertEqual(self.view.display()["archive"]["status"], "pending")
            if selected != 1:
                self.view.select(selected)
            self.assertTrue(await self.view.refresh(self.scan))
            current = self.view.display()
            self.assertEqual(current["server"], selected)
            self.assertEqual(current["archive"]["status"], "healthy" if selected == 1 else "no_readable")
            release.set()
            self.assertFalse(await old)
            self.assertEqual(self.view.display(), current)

    async def test_pending_attempt_cannot_move_between_instances_or_revive_after_clear(self):
        event = asyncio.Event()
        task = asyncio.create_task(self.view.simulate_stop(AT, event.wait, stop_ok=True))
        await asyncio.sleep(0)
        self.view.select(2)
        self.assertEqual(self.view.display()["attempt"]["status"], "unknown")
        self.view.clear_history()
        event.set()
        self.assertTrue(await task)
        self.view.select(1)
        self.assertEqual(self.view.display()["attempt"]["status"], "unknown")

    async def test_cli_uses_health_json_and_strips_details(self):
        self.seed(9)
        report = await self.scan(1)
        report["newest"]["path"] = "private"
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "stdin", io.StringIO(json.dumps(report))), redirect_stdout(out), redirect_stderr(err):
            result = model.main(["--server", "1", "--attempt", "failed", "--at", AT.isoformat(), "--health-stdin"])
        self.assertEqual(result, 0)
        self.assertEqual(err.getvalue(), "")
        self.assertNotIn("private", out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["archive"]["exit_code"], 0)
        self.assertEqual(data["attempt"]["status"], "failed")
        self.assertTrue(data["attempt"]["restart_may_continue"])
        report["unchecked"] = 2
        self.assertEqual(model.archive_summary(report, 1)["status"], "unknown")

    async def test_reject_untagged_wrong_server_and_boolean_ids(self):
        self.seed(9)
        report = await self.scan(1)
        for tag in (None, "1", 2, True, 1.0):
            sample = dict(report, server=tag)
            if tag is None:
                del sample["server"]
            await self.view.refresh(AsyncMock(return_value=sample))
            archive = self.view.display()["archive"]
            self.assertEqual(archive["status"], "unknown")
            self.assertIsNone(archive["newest"])
            out = io.StringIO()
            with patch.object(sys, "stdin", io.StringIO(json.dumps(sample))), redirect_stdout(out):
                self.assertEqual(model.main(["--server","1","--health-stdin"]), 3)

    async def test_cli_rejects_unscoped_inputs_without_echoing_them(self):
        for value in ("private", "{" + " " * 66000, '{"server":2,"status":"healthy"}'):
            out, err = io.StringIO(), io.StringIO()
            with patch.object(sys,"stdin",io.StringIO(value)), redirect_stdout(out), redirect_stderr(err):
                rc = model.main(["--server","1","--health-stdin"])
            self.assertEqual(rc, 3)
            self.assertEqual(err.getvalue(), "")
            self.assertNotIn("private", out.getvalue())


if __name__ == "__main__":
    unittest.main()
