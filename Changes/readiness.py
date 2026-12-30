"""Read-only, scoped checks for one operator-selected WindowsGSM instance."""
import argparse
import json
import ntpath
import os
from pathlib import Path
import re
import shutil
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import backup_health as guard

WINDOWS = os.name == "nt"


def reason(error):
    if isinstance(error, guard.Refused):
        return "unsafe"
    if isinstance(error, FileNotFoundError):
        return "missing"
    if isinstance(error, PermissionError):
        return "denied"
    if isinstance(error, NotADirectoryError):
        return "wrong_type"
    return "unavailable"


def folder_check(value, minimum):
    result = {"listing": "unknown", "space": "unknown", "free_mib": None}
    try:
        folder = guard.local_folder(value)
    except (guard.Refused, OSError, ValueError) as error:
        result["listing"] = reason(error)
        return result
    # Probe only the first directory entry. A listing failure need not prevent
    # a disk-space result. Neither result establishes permission to write.
    try:
        with os.scandir(folder) as entries:
            result["listing"] = "empty" if next(entries, None) is None else "listable"
    except OSError as error:
        result["listing"] = reason(error)
    try:
        free = shutil.disk_usage(folder).free // guard.MIB
        result.update(space="low" if free < minimum else "enough", free_mib=free)
    except OSError as error:
        result["space"] = reason(error)
    return result


def regular_file(value):
    file = Path(value)
    guard.require(file.name and not guard.DEVICE.match(file.name)
                  and file.name[-1] not in ". " and ":" not in file.name, "unsafe")
    guard.local_folder(file.parent)
    info = file.lstat()
    guard.ordinary(info)
    return file, info


def config_check(value):
    # Only examine file metadata. Never open or parse settings.
    try:
        _, info = regular_file(value)
        return "present" if info.st_size else "empty"
    except (guard.Refused, OSError, ValueError) as error:
        return reason(error)


def windows_reference(pid, need_image):
    """Check one handle with a zero-timeout wait. Never signal or enumerate."""
    import ctypes as ct
    from ctypes import wintypes as win

    kernel = ct.WinDLL("kernel32", use_last_error=True)

    def function(name, result, *args):
        fn = getattr(kernel, name)
        fn.argtypes, fn.restype = args, result
        return fn

    ptr = ct.POINTER(win.FILETIME)
    open_process = function("OpenProcess", win.HANDLE, win.DWORD, win.BOOL, win.DWORD)
    wait = function("WaitForSingleObject", win.DWORD, win.HANDLE, win.DWORD)
    times = function("GetProcessTimes", win.BOOL, win.HANDLE, ptr, ptr, ptr, ptr)
    image = function("QueryFullProcessImageNameW", win.BOOL, win.HANDLE, win.DWORD,
                     win.LPWSTR, ct.POINTER(win.DWORD))
    close = function("CloseHandle", win.BOOL, win.HANDLE)
    # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    handle = open_process(0x00101000, False, pid)
    if not handle:
        return {87: "not_found", 5: "denied"}.get(ct.get_last_error(), "unavailable"), None, None
    try:
        created, ended, system, user = (win.FILETIME() for _ in range(4))
        exe = None
        stamp = None
        if times(handle, ct.byref(created), ct.byref(ended), ct.byref(system), ct.byref(user)):
            stamp = (created.dwHighDateTime << 32) | created.dwLowDateTime
        if need_image:
            capacity = win.DWORD(32768)
            buf = ct.create_unicode_buffer(capacity.value)
            if image(handle, 0, buf, ct.byref(capacity)):
                exe = buf.value
        state = {0: "exited", 258: "running"}.get(wait(handle, 0), "unavailable")
        return state, stamp, exe
    finally:
        close(handle)


def process_check(pid, expected_time, expected_file):
    if pid is None:
        return "not_supplied"
    if not WINDOWS:
        return "unsupported"
    try:
        if expected_file:
            regular_file(expected_file)
        state, observed_time, observed_file = windows_reference(pid, bool(expected_file))
        if state != "running":
            return state
        if expected_time and observed_time and expected_time != observed_time:
            return "mismatch"
        if expected_file and observed_file:
            canonical = lambda p: ntpath.normcase(ntpath.normpath(p))
            if canonical(expected_file) != canonical(observed_file):
                return "mismatch"
        if not (expected_time and observed_time and expected_file and observed_file):
            return "running_unverified"
        return "reference_match"
    except (guard.Refused, ValueError, OSError, AttributeError) as error:
        return reason(error)


def number(raw, limit, allow_zero=False):
    guard.require(re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", raw) and
                  (allow_zero or raw != "0") and int(raw) <= limit, "invalid_arguments")
    return int(raw)


def assess(args):
    guard.owner_guard()
    server = number(args.server, 999999999)
    minimum = number(args.minimum_free_mib, 2**40, allow_zero=True)
    pid = number(args.pid, 2**32 - 1) if args.pid is not None else None
    created = number(args.created_filetime, 2**64 - 1) if args.created_filetime is not None else None
    guard.require(pid is not None or (created is None and args.executable is None), "invalid_arguments")
    guard.require(args.executable != "", "invalid_arguments")
    guard.require(all(len(x) <= 4 for x in (args.save_directory, args.backup_directory, args.config_file)),
                  "invalid_arguments")

    game = folder_check(args.game_directory, minimum)
    saves = [folder_check(d, minimum) for d in args.save_directory]
    backups = [folder_check(d, minimum) for d in args.backup_directory]
    config = [config_check(f) for f in args.config_file]
    process = process_check(pid, created, args.executable)
    attention = (game["listing"] == "empty" or
                 any(f["listing"] not in ("empty", "listable") or f["space"] != "enough"
                     for f in [game, *saves, *backups]) or
                 any(c != "present" for c in config) or
                 process not in ("reference_match", "not_supplied", "running_unverified", "unsupported"))
    partial = not saves or not backups or not config or process != "reference_match"
    return {
        "status": "attention" if attention else "partial" if partial else "checked",
        "server": server, "minimum_free_mib": minimum,
        "game": game, "saves": saves or None, "backups": backups or None,
        "configuration": config or None, "process": process,
        "write_access": "not_tested", "instance_ownership": "not_verified",
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise guard.Refused("invalid_arguments")


def main(argv=None):
    parser = Parser(prog="readiness.py", allow_abbrev=False)
    parser.add_argument("--server", required=True)
    parser.add_argument("--game-directory", required=True)
    for option in ("save-directory", "backup-directory", "config-file"):
        parser.add_argument("--" + option, action="append", default=[])
    parser.add_argument("--minimum-free-mib", default="1024")
    parser.add_argument("--pid")
    parser.add_argument("--created-filetime")
    parser.add_argument("--executable")
    try:
        result = assess(parser.parse_args(argv))
    except guard.Refused as error:
        result = {"status": "error", "reason": error.args[0]}
    except Exception:
        result = {"status": "error", "reason": "unavailable"}
    print(json.dumps(result, separators=(",", ":")))
    return {"checked": 0, "attention": 1, "partial": 2, "error": 3}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
