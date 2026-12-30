"""Verify the checked v8 candidate against the reproduced Scrufboy reference host in memory.

Only invoked after the normal offline package and candidate checks. No executable
is emitted. The separate v10 overlay cannot be inserted into this v8 host.
"""
from contextlib import contextmanager
import mmap
import re
import runpy
import sys
from pathlib import Path


@contextmanager
def reference_host(root, p):
    """Reconstruct the pinned .NET 8 host in memory from the offline owner inputs."""
    require = p["require"]
    template = root / "Base" / "Scrufboy.runtime"
    signature = b"Scrufboy LWC runtime v1\0"
    require(p["filehash"](template) == "61C57FCD60C3F4FB956DBC8BD94CEB3C838D0DCC9650A1FC501A97B335AFAB18",
            "Owner runtime changed")
    owned = (root / "Release" / "WindowsGSM.dll").read_bytes()
    require(p["digest"](owned) == p["approvedModule"], "Release module changed")
    with template.open("rb") as stream, mmap.mmap(-1, template.stat().st_size - len(signature)) as data:
        require(stream.read(len(signature)) == signature, "Invalid template signature")
        while block := stream.read(1048576):
            data.write(block)
        parts = p["parse"](data)
        require(parts[5] == b"" and [e[2] for e in parts[4] if e[0] == b"WindowsGSM.dll"] == [0],
                "Owner template is not empty")
        size = len(data) + len(owned) + len("Scrufboy_") + 32
        with mmap.mmap(-1, size) as host:
            actual = p["package"](data, parts, owned, "Scrufboy_", host)
            require(actual == p["approvedRelease"] and host.tell() == size, "Reference host mismatch")
            yield host


def verify(sha):
    root = Path(__file__).resolve().parents[2]
    p = runpy.run_path(str(root / "Scrufboy-Package.py"))
    require, digest, parse, package = (p[k] for k in ("require", "digest", "parse", "package"))
    require(re.fullmatch("[0-9A-F]{64}", sha) is not None, "Invalid candidate identity")
    candidate = root / "Changes" / "obj" / "Candidate" / ("WindowsGSM.candidate-" + sha + ".dll")
    require(candidate.resolve() == candidate and candidate.is_file(), "Missing or linked candidate")
    module = candidate.read_bytes()
    require(digest(module) == sha and sha != p["approvedModule"], "Unverified candidate")
    with reference_host(root, p) as src:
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
