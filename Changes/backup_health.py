"""Bounded, offline WindowsGSM backup checks. Never extracts or changes a ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import time
import unicodedata
import zipfile
import zlib

MIB = 1024 * 1024
CHUNK = 256 * 1024
MAX_INPUT = 2048 * MIB
MAX_MEMBER = 2048 * MIB
MAX_OUTPUT = 4096 * MIB
MAX_ENTRIES = 12000
MAX_COMPONENTS = 60000
MAX_DIRECTORY = 8 * MIB
MAX_SCAN = 10000
MAX_CHECKS = 8
SECONDS = 45
EOCD = struct.Struct("<4s4H2IH")
LOCAL = struct.Struct("<4s5H3I2H")
DEVICE = re.compile(r"^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³]) *(?:\.|$)", re.I)


class Refused(Exception):
    """Only fixed, non-sensitive outcome codes cross the CLI boundary."""


def require(ok, code="corrupt"):
    if not ok:
        raise Refused(code)


def ordinary(s, folder=False):
    require(not (getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT), "unsafe")
    require(stat.S_ISDIR(s.st_mode) if folder else stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "unsafe")


def owner_guard():
    # An owner checkout verifies branch and local pins. A text-only release has
    # no compiled inputs. Neither mode searches for or opens a running manager.
    repo = Path(__file__).absolute().parent.parent
    if not any((repo / marker).exists() for marker in ("Build-Scrufboy.ps1", "Base/Scrufboy.runtime")):
        return
    try:
        head = repo / ".git/HEAD"
        ordinary(head.lstat())
        require(head.read_bytes().strip() == b"ref: refs/heads/Scrufboy", "identity")
        pins = {
            "Base/Scrufboy-20261201.module": "3F5440FD9F7E58D0DC519E75DBBE7D7E1BA0711A3725D861484823DD55045E4D",
            "Release/WindowsGSM.dll": "4BFAE8EF5658D1A02500E4FAE9746DB9475D383E95FC925161C64F3561DBBE3B",
        }
        for name, pin in pins.items():
            file = repo / name
            ordinary(file.parent.lstat(), True)
            ordinary(file.lstat())
            with file.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest().upper() == pin, "identity")
    except (OSError, Refused):
        raise Refused("identity") from None


def local_folder(value):
    raw = os.fspath(value)
    require(not raw.startswith(("\\\\", "//")) and "\0" not in raw, "invalid_directory")
    path = Path(raw)
    require(path.is_absolute() and path.parent != path and ".." not in path.parts, "invalid_directory")
    if os.name == "nt":
        import ctypes
        require(re.fullmatch(r"[a-zA-Z]:", path.drive) and ":" not in raw[2:], "invalid_directory")
        require(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3, 5, 6), "invalid_directory")
    for parent in reversed(path.parents):
        ordinary(parent.lstat(), True)
    ordinary(path.lstat(), True)
    return path


def central_guard(fp, size):
    """Bound allocations before ZipFile reads its central directory."""
    require(size <= MAX_INPUT, "limit")
    fp.seek(max(0, size - EOCD.size - 65535))
    tail = fp.read(EOCD.size + 65535)
    at = tail.rfind(b"PK\x05\x06")
    require(0 <= at <= len(tail) - EOCD.size)
    _, disk, start_disk, here, total, length, offset, comment = EOCD.unpack_from(tail, at)
    require(disk == start_disk == 0 and here == total, "unsupported")
    require(at + EOCD.size + comment == len(tail))
    require(total <= MAX_ENTRIES and length <= MAX_DIRECTORY, "limit")
    require(total, "empty")
    end = size - len(tail) + at
    if end >= 20:
        fp.seek(end - 20)
        require(fp.read(4) != b"PK\x06\x07", "unsupported")
    require(offset + length == end)
    # A forged entry count must not defeat the allocation limit.
    fp.seek(offset)
    for _ in range(total):
        record = fp.read(46)
        require(len(record) == 46 and record.startswith(b"PK\x01\x02"))
        name_len, extra_len, note_len = struct.unpack_from("<3H", record, 28)
        require(name_len <= 4096 and extra_len <= 4096, "limit")
        fp.seek(name_len, os.SEEK_CUR)
        check_extra(fp.read(extra_len))
        fp.seek(note_len, os.SEEK_CUR)
        require(fp.tell() <= end)
    require(fp.tell() == end)
    return offset


def check_extra(extra):
    require(len(extra) <= 4096, "limit")
    extra = memoryview(extra)
    while extra:
        require(len(extra) >= 4)
        kind, length = struct.unpack_from("<HH", extra)
        require(4 + length <= len(extra))
        # Alternate path and Unix link metadata require a separate review.
        require(kind not in (0x000D, 0x756E, 0x7075), "unsafe")
        require(kind not in (0x0001, 0x9901), "unsupported")
        extra = extra[4 + length:]


def check_name(info, files, folders, seen):
    raw = info.orig_filename
    require("\0" not in raw and "\\" not in raw and len(raw) <= 1024, "unsafe")
    parts = (raw[:-1] if info.is_dir() else raw).split("/")
    require(len(parts) <= 64, "unsafe")
    for p in parts:
        require(p and len(p) <= 255 and p[-1] not in " ." and not DEVICE.match(p)
                and not re.search(r'[<>:"|?*\x00-\x1f]', p), "unsafe")
    mode = stat.S_IFMT(info.external_attr >> 16)
    require(mode in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG)
            and not info.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT, "unsafe")
    key = tuple(unicodedata.normalize("NFC", p).casefold() for p in parts)
    require(key not in seen and (info.is_dir() or key not in folders), "unsafe")
    seen.add(key)
    for i in range(1, len(key)):
        require(key[:i] not in files, "unsafe")
        folders.add(key[:i])
    (folders if info.is_dir() else files).add(key)
    return len(parts)


def verify_payload(fp, item, end, deadline):
    """Decode in bounded blocks and verify the true end of the stream."""
    fp.seek(item.header_offset)
    header = fp.read(LOCAL.size)
    require(len(header) == LOCAL.size)
    tag, _, flags, method, _, _, crc, packed, unpacked, name_len, extra_len = LOCAL.unpack(header)
    require(tag == b"PK\x03\x04" and method == item.compress_type and flags == item.flag_bits)
    require(flags & ~0x80E == 0 and method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "unsupported")
    require(name_len <= 4096 and extra_len <= 4096, "limit")
    require(fp.read(name_len).decode("utf-8" if flags & 0x800 else "cp437") == item.orig_filename)
    check_extra(fp.read(extra_len))
    require(fp.tell() + item.compress_size <= end)
    expected = item.CRC, item.compress_size, item.file_size
    if not flags & 8:
        require((crc, packed, unpacked) == expected)
    inflater = zlib.decompressobj(-15) if method == zipfile.ZIP_DEFLATED else None
    left, count, checksum = item.compress_size, 0, 0
    pending = b""
    while left or pending:
        require(time.monotonic() < deadline, "limit")
        if not pending:
            pending = fp.read(min(left, CHUNK))
            require(pending)
            left -= len(pending)
        block = inflater.decompress(pending, CHUNK) if inflater else pending
        pending = inflater.unconsumed_tail if inflater else b""
        count += len(block)
        require(count <= item.file_size and not (inflater and inflater.unused_data))
        checksum = zlib.crc32(block, checksum)
    require((not inflater or inflater.eof) and count == item.file_size and checksum == item.CRC)
    if flags & 8:
        descriptor = fp.read(end - fp.tell()) if end - fp.tell() in (12, 16) else b""
        require(descriptor in (struct.pack("<3I", *expected), struct.pack("<4I", 0x08074B50, *expected)))
    require(fp.tell() == end)


def identity(s):
    # On Windows lstat and fstat may expose different meanings for ctime.
    stamp = getattr(s, "st_birthtime_ns", None) if os.name == "nt" else s.st_ctime_ns
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, stamp, s.st_nlink


def inspect_archive(path, before, deadline, budget):
    ordinary(before)
    require(before.st_size <= MAX_INPUT, "limit")
    require(identity(path.lstat()) == identity(before), "changed")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as fp:
        require(identity(os.fstat(fp.fileno())) == identity(before), "changed")
        central = central_guard(fp, before.st_size)
        with zipfile.ZipFile(fp) as archive:
            entries = sorted(archive.infolist(), key=lambda i: i.header_offset)
            require(entries and entries[0].header_offset == 0)
            files, folders, seen = set(), set(), set()
            total = components = 0
            for item in entries:
                require(time.monotonic() < deadline, "limit")
                components += check_name(item, files, folders, seen)
                require(components <= MAX_COMPONENTS, "limit")
                require(not item.is_dir() or item.file_size == 0)
                total += item.file_size
                require(item.file_size <= MAX_MEMBER and total <= MAX_OUTPUT
                        and item.file_size <= 200 * max(item.compress_size, 1), "limit")
            require(files and total, "empty")
            for index, item in enumerate(entries):
                require(time.monotonic() < deadline, "limit")
                budget[0] -= item.file_size + item.compress_size
                require(budget[0] >= 0, "limit")
                end = central if index + 1 == len(entries) else entries[index + 1].header_offset
                verify_payload(fp, item, end, deadline)
        require(identity(os.fstat(fp.fileno())) == identity(before) == identity(path.lstat()), "changed")
    return {"status": "readable", "files": len(files), "bytes": total}


def scan(directories, server):
    owner_guard()
    require(re.fullmatch(r"[1-9][0-9]{0,8}", str(server)), "invalid_server")
    require(1 <= len(directories) <= 4, "invalid_directory")
    pattern = re.compile(r"WGSM-Backup-Server-" + str(server) + r"-.*\.zip", re.I)
    deadline = time.monotonic() + SECONDS
    sources, matches = set(), []
    remaining = MAX_SCAN
    for number, value in enumerate(directories, 1):
        folder = local_folder(value)
        ident = identity(folder.lstat())[:2]
        require(ident not in sources, "invalid_directory")
        sources.add(ident)
        with os.scandir(folder) as entries:
            for entry in entries:
                remaining -= 1
                require(remaining >= 0 and time.monotonic() < deadline, "limit")
                if pattern.fullmatch(entry.name):
                    # Windows DirEntry.stat can report zero file IDs and link
                    # counts. Request independent metadata for the identity check.
                    s = os.lstat(entry.path)
                    matches.append((s.st_mtime_ns, number, entry.name, Path(entry.path), s))
    matches.sort(key=lambda row: (-row[0], row[1], row[2].casefold(), row[2]))
    checked, readable = [], None
    budget = [MAX_OUTPUT + MAX_INPUT]
    for mtime, source, _, path, before in matches[:MAX_CHECKS]:
        row = {"rank": len(checked) + 1, "source": source, "mtime_ns": mtime}
        try:
            require(time.monotonic() < deadline, "limit")
            row.update(inspect_archive(path, before, deadline, budget))
        except Refused as error:
            row["status"] = error.args[0]
        except OSError:
            row["status"] = "unreadable"
        except (zipfile.BadZipFile, ValueError, EOFError, struct.error, zlib.error, OverflowError):
            row["status"] = "corrupt"
        except NotImplementedError:
            row["status"] = "unsupported"
        checked.append(row)
        if row["status"] == "readable":
            readable = row
            break
        if budget[0] < 0 or time.monotonic() >= deadline:
            break
    status = "no_matches" if not matches else "no_readable"
    if readable:
        status = "healthy" if readable["rank"] == 1 else "fallback"
    return {"server": int(server), "status": status, "matched": len(matches), "unchecked": len(matches) - len(checked),
            "newest": checked[0] if checked else None, "last_readable": readable, "checked": checked}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused("invalid_arguments")


def main(argv=None):
    parser = Parser(prog="backup_health.py", allow_abbrev=False)
    parser.add_argument("--directory", action="append", required=True)
    parser.add_argument("--server", required=True)
    try:
        args = parser.parse_args(argv)
        report = scan(args.directory, args.server)
    except Refused as error:
        report = {"status": "error", "reason": error.args[0]}
    except Exception:
        report = {"status": "error", "reason": "unavailable"}
    print(json.dumps(report, separators=(",", ":")))
    return {"healthy": 0, "fallback": 1, "error": 3}.get(report["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
