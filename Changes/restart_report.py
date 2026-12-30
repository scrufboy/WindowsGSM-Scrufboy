"""Offline restart display model. No restart, backup or scan is started by the CLI.

Example with a caller-supplied attempt and a backup_health.py report on stdin:
  python -B restart_report.py --server 3 --attempt failed --at 2026-12-29T10:00:00Z --health-stdin
"""
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import backup_health as health


SKIPS = ("disabled", "unreadable_setting", "unclean_stop", "unconfirmed_exit", "changed_state")
OUTCOMES = ("pending", "succeeded", "failed", *SKIPS)
EXIT = {"healthy": 0, "fallback": 1, "no_matches": 2, "no_readable": 2, "error": 3}
ZIP_STATES = {"readable", "unsafe", "corrupt", "unreadable", "unsupported", "changed", "empty", "limit"}


def utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timezone required")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def server_id(value):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", str(value)):
        raise ValueError("Invalid server")
    return int(value)


def attempt(at, outcome, stop_result=None):
    if outcome not in OUTCOMES:
        raise ValueError("Unknown outcome")
    pending = outcome == "pending"
    return {
        "at": utc(at),
        "status": "skipped" if outcome in SKIPS else outcome,
        "reason": outcome if outcome in SKIPS else None,
        "state": "Backuping" if pending else "changed" if outcome == "changed_state" else "Restarting",
        "stop_result": stop_result,
        "restart_may_continue": None if outcome == "changed_state" else False if pending else stop_result,
    }


def unavailable(status="unknown"):
    return {"status": status, "exit_code": EXIT.get(status), "matched": None,
            "unchecked": None, "newest": None, "last_readable": None}


def archive_summary(report, server):
    """Accept only coherent backup_health reports. Never expose free-form fields."""
    if not isinstance(report, dict):
        return unavailable()
    status = report.get("status")
    if ("server" in report or status != "error") and (
            type(report.get("server")) is not int or report["server"] != server_id(server)):
        return unavailable()
    if status == "error":
        return unavailable("error")
    rows, matched, unchecked = (report.get(k) for k in ("checked", "matched", "unchecked"))
    if not (isinstance(rows, list) and len(rows) <= health.MAX_CHECKS and
            type(matched) is int and type(unchecked) is int and
            0 <= unchecked <= matched <= health.MAX_SCAN and matched == len(rows) + unchecked):
        return unavailable()
    if not rows and matched:
        return unavailable()

    projected = []
    for rank, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            return unavailable()
        stamp, source, code = (row.get(k) for k in ("mtime_ns", "source", "status"))
        if not (type(row.get("rank")) is int and row["rank"] == rank and
                type(source) is int and 1 <= source <= 4 and
                type(stamp) is int and (rank == 1 or stamp <= projected[-1]["mtime_ns"]) and
                isinstance(code, str) and code in ZIP_STATES):
            return unavailable()
        if code == "readable" and (rank != len(rows) or
                not all(type(row.get(k)) is int and row[k] > 0 for k in ("files", "bytes"))):
            return unavailable()
        try:
            modified = utc(datetime.fromtimestamp(stamp // 1_000_000_000, timezone.utc))
        except (OSError, OverflowError, ValueError):
            return unavailable()
        projected.append({"rank": rank, "source": source, "mtime_ns": stamp,
                          "modified_at": modified, "status": code})

    newest = rows[0] if rows else None
    readable = rows[-1] if rows and rows[-1]["status"] == "readable" else None
    expected = ("no_matches" if not rows else "no_readable" if readable is None
                else "healthy" if len(rows) == 1 else "fallback")
    if (status != expected or report.get("newest") != newest or
            report.get("last_readable") != readable):
        return unavailable()
    return {"status": status, "exit_code": EXIT[status], "matched": matched,
            "unchecked": unchecked, "newest": projected[0] if projected else None,
            "last_readable": projected[-1] if readable else None}


class RestartView:
    """Session-only decisions. Callers supply a stop result and simulated operations."""

    def __init__(self, server):
        self._history = {}
        self._pending = set()
        self.select(server)

    def select(self, server):
        self.server = server_id(server)
        self._request = None
        self._archive = unavailable()

    def clear_history(self):
        self._history.clear()

    def display(self):
        return {"server": self.server,
                "attempt": deepcopy(self._history.get(self.server, {"status": "unknown"})),
                "archive": deepcopy(self._archive),
                "fresh_restore_point": "unverified"}

    async def refresh(self, read_report):
        """Await an injected async reader. A superseded result cannot change the view."""
        key, token = self.server, object()
        self._request = token
        self._archive = unavailable("pending")
        try:
            summary = archive_summary(await read_report(key), key)
        except asyncio.CancelledError:
            if self._request is token:
                self._archive = unavailable()
            raise
        except Exception:
            summary = unavailable("error")
        if self.server != key or self._request is not token:
            return False
        self._archive = summary
        return True

    async def simulate_stop(self, at, backup, *, stop_ok, restarting=True,
                            still_restarting=True, enabled=True, process="exited"):
        """Model the stop wrapper. The injected async backup is a test double."""
        key = self.server
        if type(stop_ok) is not bool or type(restarting) is not bool:
            raise ValueError("Expected a boolean stop result and restart flag")
        if not restarting:
            return stop_ok
        if key in self._pending:
            raise RuntimeError("Restart already pending")
        reason = None
        if still_restarting is not True:
            reason = "changed_state"
        elif enabled is False:
            reason = "disabled"
        elif enabled is not True:
            reason = "unreadable_setting"
        elif not stop_ok:
            reason = "unclean_stop"
        elif process != "exited":
            reason = "unconfirmed_exit"
        if reason:
            self._history[key] = attempt(at, reason, stop_ok)
            return stop_ok

        record = attempt(at, "pending", stop_ok)
        self._history[key] = record
        self._pending.add(key)
        outcome = "failed"
        try:
            if await backup() is True:
                outcome = "succeeded"
        except Exception:
            # The caller retains its original stop result on an archive failure.
            pass
        finally:
            self._pending.remove(key)
            if self._history.get(key) is record:
                self._history[key] = attempt(at, outcome, stop_ok)
        return stop_ok


def main(argv=None):
    parser = health.Parser(prog="restart_report.py", allow_abbrev=False)
    parser.add_argument("--server", required=True)
    parser.add_argument("--attempt", choices=OUTCOMES)
    parser.add_argument("--at", help="Attempt time with UTC offset")
    parser.add_argument("--health-stdin", action="store_true", help="Read one same-server health JSON report")
    try:
        args = parser.parse_args(argv)
        health.owner_guard()
        view = RestartView(args.server)
        result = view.display()
        if (args.at is None) != (args.attempt is None):
            raise ValueError()
        if args.attempt:
            stop = True if args.attempt in ("pending", "failed", "succeeded") else (
                False if args.attempt == "unclean_stop" else None)
            result["attempt"] = attempt(datetime.fromisoformat(args.at), args.attempt, stop)
        if args.health_stdin:
            raw = sys.stdin.read(65537)
            if len(raw) > 65536:
                raise ValueError()
            report = json.loads(raw.lstrip("\ufeff"))
            if not isinstance(report, dict):
                raise ValueError()
            result["archive"] = archive_summary(report, view.server)
            if result["archive"]["status"] == "unknown":
                raise ValueError()
    except Exception:
        print('{"status":"error","reason":"invalid_input_or_identity"}')
        return 3
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
