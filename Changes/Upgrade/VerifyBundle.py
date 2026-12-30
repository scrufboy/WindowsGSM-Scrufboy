"""Verify the checked v8 candidate against the exact installed Scrufboy host in memory.

Only invoked after the normal offline package and candidate checks. No executable
is emitted. The separate v10 overlay cannot be inserted into this v8 host.
"""
import mmap
import re
import runpy
import sys
from pathlib import Path


def verify(sha):
    root = Path(__file__).resolve().parents[2]
    p = runpy.run_path(str(root / "Scrufboy-Package.py"))
    require, digest, parse, package = (p[k] for k in ("require", "digest", "parse", "package"))
    require(re.fullmatch("[0-9A-F]{64}", sha) is not None, "Invalid candidate identity")
    candidate = root / "Changes" / "obj" / "Candidate" / ("WindowsGSM.candidate-" + sha + ".dll")
    require(candidate.resolve() == candidate and candidate.is_file(), "Missing or linked candidate")
    module = candidate.read_bytes()
    require(digest(module) == sha and sha != p["approvedModule"], "Unverified candidate")
    with p["installed"].open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as src:
        require(digest(src) == p["approvedRelease"], "Host changed")
        original = parse(src)
        marker, offset, _, _, entries, identity = original
        owned = (root / "Release" / "WindowsGSM.dll").read_bytes()
        require(digest(owned) == p["approvedModule"], "Release module changed")
        require(identity == ("Scrufboy_" + p["approvedModule"][:32]).encode("ascii"), "Wrong host ID")
        require(package(src, original, owned, "Scrufboy_") == p["approvedRelease"], "Reproduction failed")
        with mmap.mmap(-1, len(src) - len(owned) + len(module)) as buf:
            expected = package(src, original, module, "Scrufboy_", buf)
            require(buf.tell() == len(buf) and digest(buf) == expected, "Incomplete candidate")
            updated = parse(buf)
            require(original[:4] == updated[:4], "Host metadata changed")
            require(updated[5] == ("Scrufboy_" + sha[:32]).encode("ascii"), "Wrong bundle ID")
            require(buf[:marker] == src[:marker], "Native host changed")
            for pos in range(marker + 8, offset, 1048576):
                end = min(pos + 1048576, offset)
                require(buf[pos:end] == src[pos:end], "Dependency or padding changed")
            count = 0
            for old, new in zip(entries, updated[4], strict=True):
                if old[0] == b"WindowsGSM.dll":
                    require(new == (old[0], offset, len(module), 0, *old[4:]), "Wrong module location")
                    require(buf[offset:offset + len(module)] == module, "Module readback failed")
                else:
                    require(old == new, "Dependency manifest changed")
                    count += 1
            require(count == 471, "Dependency count changed")
            require(package(buf, updated, owned, "Scrufboy_") == p["approvedRelease"], "Round trip failed")
            print("In-memory .NET 8 candidate bundle SHA256", expected)
            print("All 471 other entries and native resources unchanged. Exact round trip verified.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the checked candidate digest")
    verify(sys.argv[1])
