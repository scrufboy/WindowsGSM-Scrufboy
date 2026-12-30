"""Read-only owner runtime inventory. Run with the build Python and -B.

Exit 0 means all checked .NET 10 prerequisites were found, 2 means gaps, 3 means
the input metadata could not be verified. No exit code approves a migration.
"""
from __future__ import annotations

import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter


ROOT = Path(__file__).resolve().parents[2]
RUNTIME_SHA = "61C57FCD60C3F4FB956DBC8BD94CEB3C838D0DCC9650A1FC501A97B335AFAB18"
SIGNATURE = b"Scrufboy LWC runtime v1\0"
MARKER = bytes.fromhex("8b1202b96a612038727b930214d7a03213f5b9e6efae3318ee3b2dce24b36aae")
FRAMEWORKS = ("Microsoft.NETCore.App", "Microsoft.WindowsDesktop.App")
RID = "win-x64"
PACK_SHA512 = {
    "microsoft.netcore.app.runtime.win-x64.10.0.16.nupkg":
        "827548A84EFCC434130D8BE0B4F997783DF862F3133AC344DF53059A76130370BE5AD7D6F3D64E75A35A4AC038E2AE5D289C3112DC72D562A0561250985C56F4",
    "microsoft.windowsdesktop.app.runtime.win-x64.10.0.16.nupkg":
        "CA9794A2501CC6ECC2F5BC99EC0AB7BB9FCF91801F29999C177B3FE9AC1BF83EE7DE67CFBEC6392193A89DF1AEF37BD258D5472EB3B515B8F004EB924F67131D",
}


def require(condition):
    if not condition:
        raise ValueError("Unexpected metadata.")


def present(file):
    return file.is_file() and file.resolve() == file and file.stat().st_size > 0


def metadata(file):
    require(present(file) and file.stat().st_size <= 8 << 20)
    return json.loads(file.read_text(encoding="utf-8-sig"))


def entry_names(data, start, count):
    """Skip each fixed entry header and read only its length-prefixed path."""
    data.seek(start)
    names = set()
    for _ in range(count):
        data.seek(25, 1)
        length = 0
        for shift in range(0, 35, 7):
            digit = data.read_byte()
            length |= (digit & 127) << shift
            if digit < 128:
                break
        require(digit < 128 and 0 < length < 8192)
        name = data.read(length).decode("utf-8").replace("\\", "/")
        require(safe_relative(name))
        names.add(name)
    require(data.tell() == len(data) and len({s.casefold() for s in names}) == count)
    return names


def bundle():
    # Read the two JSON locations in the v6 header. The template has its
    # own data prefix and an empty app slot. Never reconstruct the image.
    path = ROOT / "Base" / "Scrufboy.runtime"
    require(present(path))
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        require(hashlib.sha256(data).hexdigest().upper() == RUNTIME_SHA)
        offset = len(SIGNATURE)
        require(data[:offset] == SIGNATURE)
        marker = data.find(MARKER) - 8
        require(marker > offset)
        header = offset + struct.unpack_from("<Q", data, marker)[0]
        version, minor, count = struct.unpack_from("<iii", data, header)
        require((version, minor, count) == (6, 0, 472))
        require(data[header + 12] == 0)  # empty template identity
        dep, dep_size, cfg, cfg_size, _ = struct.unpack_from("<5Q", data, header + 13)

        def read_json(start, size):
            begin = offset + start
            require(marker < begin and 0 < size <= 8 << 20 and begin + size <= header)
            return json.loads(data[begin:begin + size])

        deps = read_json(dep, dep_size)
        options = read_json(cfg, cfg_size)["runtimeOptions"]
        target = deps["runtimeTarget"]["name"]
        require(options["tfm"] == "net8.0" and target == ".NETCoreApp,Version=v8.0/win-x64")
        included = {row["name"]: row["version"] for row in options["includedFrameworks"]}
        require(included == {name: "8.0.34" for name in FRAMEWORKS})
        print("Owner template: net8.0 / win-x64, 472 entries, empty application slot.")
        for fx in FRAMEWORKS:
            pack = deps["targets"][target][f"runtimepack.{fx}.Runtime.{RID}/{included[fx]}"]
            print(f"  {fx} {included[fx]}: {len(pack['runtime'])} managed, "
                  f"{len(pack.get('native', {}))} native entries in the pack manifest.")
        return entry_names(data, header + 53, count), deps, target


def offline_pack(tools, fx, patch, publish):
    """Check an authenticated local feed on the same handle, without extraction."""
    package = f"{fx}.Runtime.{RID}"
    name = f"{package}.{patch}.nupkg".lower()
    file = tools / "RuntimePacks" / patch / name
    if name not in PACK_SHA512 or not os.path.lexists(file):
        return None
    require(present(file))
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha512").hexdigest().upper() != PACK_SHA512[name]:
            print(f"Rejected {package} {patch}: SHA-512 mismatch.", file=sys.stderr)
            raise ValueError("Unexpected archive.")
        with zipfile.ZipFile(stream) as archive:
            names = archive.namelist()
            require(len({n.casefold() for n in names}) == len(names))
            manifest = ET.fromstring(archive.read(package + ".nuspec"))
            require(manifest.findtext("./{*}metadata/{*}id") == package)
            require(manifest.findtext("./{*}metadata/{*}version") == patch)
            catalog = ET.fromstring(archive.read("data/RuntimeList.xml"))
            framework = patch.rsplit(".", 1)[0]
            require(catalog.tag == "FileList" and catalog.get("FrameworkName") == fx and
                    catalog.get("TargetFrameworkIdentifier") == ".NETCoreApp" and
                    catalog.get("TargetFrameworkVersion") == framework)
            managed = f"runtimes/{RID}/lib/net{framework}/"
            native = f"runtimes/{RID}/native/"
            assets, counts, dropped = set(), Counter(), 0
            for entry in catalog:
                kind, path = entry.attrib["Type"], entry.attrib["Path"]
                require(entry.tag == "File" and kind in ("Managed", "Native", "Resources"))
                require(safe_relative(path) and path not in assets and
                        path.startswith(native if kind == "Native" else managed))
                require(archive.getinfo(path).file_size > 0)
                assets.add(path)
                counts[kind] += 1
                dropped += entry.get("DropFromSingleFile") == "true"
            extra = {managed + fx + suffix for suffix in (".deps.json", ".runtimeconfig.json")}
            require(assets | extra == {p for p in names if p.startswith("runtimes/")})
            require(counts["Managed"] and counts["Native"] and archive.testzip() is None)
            publish[fx] = {Path(entry.attrib["Path"]).name.casefold() for entry in catalog
                           if entry.get("Type") in ("Managed", "Native") and entry.get("DropFromSingleFile") != "true"}
            return (f"pinned offline package, {counts['Managed']} managed, {counts['Native']} native, "
                    f"{counts['Resources']} resources, {dropped} marked DropFromSingleFile")


def sdk(folder, version, patch):
    base = Path(os.environ["LOCALAPPDATA"]) / "<OWNER_TOOL_DIRECTORY>" / folder
    tfm = "net" + patch.rsplit(".", 1)[0]
    packs = base / "packs"
    host = packs / f"Microsoft.NETCore.App.Host.{RID}" / patch / "runtimes" / RID / "native"
    checks = {
        f"SDK {version}": present(base / "sdk" / version / "dotnet.dll"),
        f"hostfxr {patch}": present(base / "host" / "fxr" / patch / "hostfxr.dll"),
        "apphost.exe": present(host / "apphost.exe"),
        "singlefilehost.exe": present(host / "singlefilehost.exe"),
    }
    shared, publish, references = {}, {}, set()
    for fx in FRAMEWORKS:
        ref = packs / f"{fx}.Ref" / patch / "ref" / tfm
        reference = "System.Runtime.dll" if fx == FRAMEWORKS[0] else "PresentationFramework.dll"
        checks[f"{fx}.Ref"] = present(ref / reference)
        references.update(path.name for path in ref.glob("*.dll") if present(path))
        directory = base / "shared" / fx / patch
        manifest = directory / f"{fx}.deps.json"
        package = f"{fx}.Runtime.{RID}"
        checks[f"{fx} shared runtime"] = False
        if present(manifest):
            data = metadata(manifest)
            target = data["runtimeTarget"]["name"]
            require(target == f".NETCoreApp,Version=v{tfm[3:]}/{RID}")
            entries = data["targets"][target][f"{package}/{patch}"]
            entries = {item: info for section in ("runtime", "native", "resources")
                       for item, info in entries.get(section, {}).items()}
            require(entries and all(safe_relative(item) for item in entries))
            checks[f"{fx} shared runtime"] = all(present(directory / item) for item in entries)
            shared[fx] = entries
        # Shared installation metadata does not describe a self-contained
        # publish. Count only the matching SDK runtime pack and its own list.
        pack = packs / package / patch
        catalog = pack / "data" / "RuntimeList.xml"
        offline = offline_pack(base.parent, fx, patch, publish)
        if offline:
            checks[f"{package} ({offline})"] = True
        elif present(catalog):
            require(catalog.stat().st_size <= 8 << 20)
            paths = [entry.attrib["Path"] for entry in ET.parse(catalog).iter("File")]
            require(paths and all(safe_relative(name) for name in paths))
            checks[package] = all(present(pack / name) for name in paths)
        else:
            checks[package] = False
    print(f"Local SDK and packs for {patch} ({RID})" +
          (" (reference only):" if folder == "dotnet" else " (target):"))
    for label, ok in checks.items():
        print("  " + ("present" if ok else "missing or incomplete") + "  " + label)
    return shared, all(checks.values()), publish, references


def decisions(names, deps, target, publish, references):
    """Resolve provenance by dependency section, never by a System.* name."""
    root = {p.casefold(): p for p in names if "/" not in p and p.lower().endswith(".dll")}
    refs = {p[5:].casefold(): p[5:] for p in names if p.startswith("refs/")}
    sdk = {name.casefold(): name for name in references}
    sources, compile_paths = {}, {}
    for owner, entry in deps["targets"][target].items():
        if deps["libraries"][owner]["type"] == "package":
            for section in ("runtime", "native"):
                for path in entry.get(section, {}):
                    sources.setdefault(Path(path).name.casefold(), set()).add(owner)
    for owner, entry in deps["targets"][target.split("/")[0]].items():
        for path in entry.get("compile", {}):
            compile_paths.setdefault(Path(path).name.casefold(), set()).add((owner, path))
    print("Manual packaging decisions. Matching names do not prove assembly compatibility.")
    if len(publish) == len(FRAMEWORKS):
        collisions = root.keys() & sources.keys() & set.union(*publish.values())
        print(f"  Package runtime DLLs also supplied by the pinned target packs: {len(collisions)}")
        for key in sorted(collisions):
            frameworks = ", ".join(fx for fx in publish if key in publish[fx])
            print(f"    {root[key]} from {', '.join(sorted(sources[key]))} overlaps {frameworks}")
    else:
        print("  Runtime collisions unknown. Both authenticated offline packs are required.")
    matched = len(refs.keys() & sdk.keys())
    exceptions = refs.keys() - sdk.keys()
    print(f"  Plugin refs: {len(refs)} packaged, {matched} matching .NET 10 Ref names, "
          f"{len(exceptions)} outside the framework, {len(refs.keys() & compile_paths.keys())} in compile metadata.")
    for key in sorted(exceptions):
        kind = "also a root DLL" if key in root else "reference only"
        for owner, path in sorted(compile_paths.get(key, {("unresolved", refs[key])})):
            print(f"    refs/{refs[key]} ({kind}) from {owner} at {path}")
    extra = sorted(sdk[key] for key in sdk.keys() - refs.keys())
    print(f"  .NET 10 Ref names absent from refs/ ({len(extra)}): " + ", ".join(extra))
    print("  Keep package and plugin choices pending explicit review. No files changed.")


def safe_relative(name):
    return bool(re.fullmatch(r"[A-Za-z0-9_./\\-]+", name)) and not Path(name).anchor and ".." not in Path(name).parts


def check_products():
    # Presence alone cannot prove that a build completed or passed its tests.
    work = ROOT / "Changes" / "obj"
    probes = overlays = 0
    for run in work.glob("DotNet10Check-*"):
        if not re.fullmatch(r"DotNet10Check-[a-f0-9]{32}", run.name) or run.resolve() != run:
            continue
        if all(present(run / name / (name + ".runtimeconfig.json")) for name in ("Verification", "Validation")):
            probes += 1
        overlays += sum(1 for item in run.glob("WindowsGSM.overlay10-*.dll")
                        if re.fullmatch(r"WindowsGSM\.overlay10-[0-9A-F]{64}\.dll", item.name) and present(item))
    print(f"Owner check output: {probes} probe pairs, {overlays} linked overlay files. Presence only.")


def main():
    require(len(sys.argv) == 1 and os.name == "nt")
    require((ROOT / ".git" / "HEAD").read_text().strip() == "ref: refs/heads/Scrufboy")
    owner = bundle()
    old, _, _, _ = sdk("dotnet", "8.0.428", "8.0.34")
    new, complete, publish, references = sdk("dotnet10", "10.0.405", "10.0.16")
    decisions(*owner, publish, references)
    print("Shared framework metadata differences only. The publish graph must be resolved separately.")
    for name in FRAMEWORKS:
        if name in old and name in new:
            left, right = old[name], new[name]
            changed = sum(left[key] != right[key] for key in left.keys() & right.keys())
            print(f"  {name} changed declarations: {changed}")
            print("    Added: " + (", ".join(sorted(right.keys() - left.keys())) or "none"))
            print("    Removed: " + (", ".join(sorted(left.keys() - right.keys())) or "none"))
    check_products()
    print("Required separately: approved .NET 10 owner host and resources, matching runtimeconfig, "
          "resolved dependencies, reproducible bundle and end-to-end verification.")
    return 0 if complete else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, IndexError, KeyError, TypeError, struct.error, ET.ParseError, zipfile.BadZipFile):
        print("Owner metadata unavailable or unrecognized. No readiness result.", file=sys.stderr)
        sys.exit(3)
