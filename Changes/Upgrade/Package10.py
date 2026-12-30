"""Build the owner's .NET 10 layout from authenticated inputs. No network or install."""
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import runpy
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile

import RuntimeInventory as inv

ROOT = inv.ROOT
TOOLS = Path(os.environ["LOCALAPPDATA"]) / "<OWNER_TOOL_DIRECTORY>"
SDK = TOOLS / "dotnet10"
PATCH = "10.0.16"
P = runpy.run_path(str(ROOT / "Scrufboy-Package.py"))
require, digest = P["require"], P["digest"]
OLD = ".NETCoreApp,Version=v8.0"
NEW = ".NETCoreApp,Version=v10.0"
RID = "/win-x64"
APP = "WindowsGSM"
OVERLAPS = {"System.CodeDom.dll", "System.Configuration.ConfigurationManager.dll",
            "System.Diagnostics.EventLog.dll", "System.Diagnostics.EventLog.Messages.dll",
            "System.IO.Pipelines.dll", "System.Security.Cryptography.ProtectedData.dll",
            "System.Text.Encodings.Web.dll", "System.Text.Json.dll"}
EXTRAS = {"Interop.NetFwTypeLib.dll", "System.Linq.Async.dll", "System.Management.dll"}


def put(file, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    require(file.parent.resolve() == file.parent, "Redirected output")
    with file.open("xb") as stream:
        stream.write(data)


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def assets():
    files, frameworks, refs = {}, {}, {}
    for fx in inv.FRAMEWORKS:
        key = fx + ".Runtime.win-x64"
        name = (key + "." + PATCH + ".nupkg").lower()
        with (TOOLS / "RuntimePacks" / PATCH / name).open("rb") as stream:
            require(hashlib.file_digest(stream, "sha512").hexdigest().upper() == inv.PACK_SHA512[name],
                    "Runtime pack changed")
            with zipfile.ZipFile(stream) as z:
                group = {}
                for v in ET.fromstring(z.read("data/RuntimeList.xml")):
                    # Keep the owner's single-language deployment. Native CoreCLR is in singlefilehost.
                    if v.get("Type") == "Resources" or v.get("DropFromSingleFile") == "true":
                        continue
                    src = v.attrib["Path"]
                    leaf = Path(src).name
                    if leaf in files:
                        require(fx == "Microsoft.WindowsDesktop.App" and leaf in
                                {"Microsoft.VisualBasic.dll", "System.Drawing.dll", "WindowsBase.dll"},
                                "Unexpected duplicate runtime member")
                        del frameworks["runtimepack.Microsoft.NETCore.App.Runtime.win-x64"]["runtime"][leaf]
                    files[leaf] = z.read(src)
                    info = {"fileVersion": v.attrib["FileVersion"]}
                    if v.get("Type") == "Managed":
                        info["assemblyVersion"] = v.attrib["AssemblyVersion"]
                        section = "runtime"
                    else:
                        require(v.get("Type") == "Native", "Unexpected pack asset")
                        section = "native"
                    group.setdefault(section, {})[leaf] = info
                frameworks["runtimepack." + key] = group
        refdir = SDK / "packs" / (fx + ".Ref") / PATCH
        for v in ET.parse(refdir / "data" / "FrameworkList.xml").getroot():
            if v.get("Type") != "Managed":
                continue
            src = refdir / v.attrib["Path"]
            require(src.parent == refdir / "ref" / "net10.0" and (src.name not in refs or (fx == "Microsoft.WindowsDesktop.App" and
                    src.name in {"Microsoft.VisualBasic.dll", "System.Drawing.dll", "WindowsBase.dll"})) and
                    inv.present(src), "Ambiguous framework reference "+src.name)
            refs[src.name] = v.attrib["AssemblyVersion"]
            files["refs/" + src.name] = src.read_bytes()
    require(len(refs) == 214 and len(files) == 446, "Runtime pack inventory changed")
    return files, frameworks, refs


def remap(deps, frameworks, refs):
    compile_map = deps["targets"].pop(OLD)
    runtime = deps["targets"].pop(OLD + RID)
    libs = deps["libraries"]
    app = next(k for k in runtime if k.startswith(APP + "/"))
    require(not deps["targets"] and set(libs) == set(compile_map) | set(runtime), "Unrecognized dependency graph")
    config = compile_map[app]["dependencies"]
    previous = set()
    for name, group in frameworks.items():
        old = name + "/8.0.34"
        new = name + "/" + PATCH
        prior = runtime.pop(old)
        for kind in ("runtime", "native"):
            previous.update(prior.get(kind, {}))
        runtime[new] = group
        libs[new] = libs.pop(old)
        require(runtime[app]["dependencies"][name] == "8.0.34", "Unexpected framework version")
        runtime[app]["dependencies"][name] = PATCH
    # Preserve the original package graph for transitive dependencies but let the
    # reviewed 10.0.16 runtime pack provide each overlapping implementation once.
    changed = set()
    for key, entry in runtime.items():
        if key.startswith("runtimepack."):
            continue
        for kind in ("runtime", "native"):
            for path in list(entry.get(kind, {})):
                leaf = Path(path).name
                if leaf in OVERLAPS:
                    require(leaf not in changed, "Duplicate package asset")
                    del entry[kind][path]
                    changed.add(leaf)
            if kind in entry and not entry[kind]:
                del entry[kind]
    require(changed == OVERLAPS and len(previous) == 217, "Changed overlap or pack inventory")
    # Keep the public reference names, including .Reference aliases, for Roslyn.
    used = set()
    for key in list(compile_map):
        if libs[key]["type"] != "referenceassembly":
            continue
        entry = compile_map[key]
        leaf, = entry["compile"]
        if leaf in EXTRAS:
            continue
        require(leaf in refs and leaf not in used, "Unknown reference " + leaf)
        used.add(leaf)
        name, oldver = key.split("/")
        replacement = name + "/" + refs[leaf]
        if key != replacement:
            require(replacement not in libs and config.get(name) == oldver, "Unexpected reference identity")
            libs[replacement] = libs.pop(key)
            compile_map[replacement] = compile_map.pop(key)
            config[name] = refs[leaf]
    for leaf in sorted(refs.keys() - used):
        # An existing package may already supply the compiler-facing library identity.
        if any(any(Path(p).name == leaf for p in e.get("compile", {})) for e in compile_map.values()):
            continue
        name = leaf[:-4] + ".Reference"
        key = name + "/" + refs[leaf]
        require(name not in config and key not in libs, "Reference alias collision")
        config[name] = refs[leaf]
        compile_map[key] = {"compile": {leaf: {}}}
        libs[key] = {"type": "referenceassembly", "serviceable": False, "sha512": ""}
    deps["runtimeTarget"]["name"] = NEW + RID
    deps["targets"] = {NEW: compile_map, NEW + RID: runtime}
    require(set(libs) == set(compile_map) | set(runtime), "Lost dependency metadata")
    return previous


def prepare(work, sha):
    binary = work / ("WindowsGSM.overlay10-" + sha + ".dll")
    require(inv.present(binary) and P["filehash"](binary) == sha, "Linked library changed")
    files, frameworks, refs = assets()
    for leaf in ["Microsoft.VisualBasic.dll","System.Drawing.dll","WindowsBase.dll"]:
        require(P["filehash"](work/"Fixture"/leaf) == digest(files[leaf]), "SDK overlap differs: "+leaf)
    src = ROOT / "Base" / "Scrufboy.runtime"
    with src.open("rb") as stream, mmap.mmap(-1, src.stat().st_size - len(inv.SIGNATURE)) as template:
        require(hashlib.file_digest(stream, "sha256").hexdigest().upper() == inv.RUNTIME_SHA, "Wrong owner runtime")
        stream.seek(0)
        require(stream.read(len(inv.SIGNATURE)) == inv.SIGNATURE, "Missing owner signature")
        while block := stream.read(1 << 20):
            template.write(block)
        entries = P["parse"](template)[4]
        require(len(entries) == 472 and not any(e[3] for e in entries), "Unexpected owner compression")
        host = template[:min(e[1] for e in entries)]
        original = {n.decode(): template[a:a+s] for n, a, s, _, _, _ in entries}
        require(original[APP + ".dll"] == b"", "Owner template slot occupied")
    deps = json.loads(original.pop(APP + ".deps.json"))
    cfg = json.loads(original.pop(APP + ".runtimeconfig.json"))
    opts = cfg["runtimeOptions"]
    require(opts["tfm"] == "net8.0" and len(opts["includedFrameworks"]) == 2, "Unknown owner configuration")
    opts["tfm"] = "net10.0"
    for row in opts["includedFrameworks"]:
        require(row["name"] in inv.FRAMEWORKS and row["version"] == "8.0.34", "Unexpected source runtime")
        row["version"] = PATCH
    opts["configProperties"].pop("System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization", None)
    old = remap(deps, frameworks, refs)
    original.pop(APP + ".dll")
    keep = {}
    for n, entry in original.items():
        if n in old or n in OVERLAPS or n.startswith("refs/") and n[5:] in refs:
            continue
        require(n not in files and inv.safe_relative(n), "Conflict with preserved owner entry " + n)
        files[n] = entry
        keep[n] = digest(entry)
    require({n[5:] for n in keep if n.startswith("refs/")} == EXTRAS, "Missing plugin references")
    runtime = deps["targets"][NEW + RID]
    deployed = [Path(p).name for e in runtime.values() for kind in ("runtime", "native") for p in e.get(kind, {})]
    require(len(set(deployed)) == len(deployed), "Duplicate runtime binding")
    require(set(deployed) == {n for n in files if "/" not in n and n.endswith(".dll")} | {APP+".dll"},
            "Runtime dependency closure changed")
    files[APP + ".dll"] = binary.read_bytes()
    files[APP + ".runtimeconfig.json"] = encoded(cfg)
    files[APP + ".deps.json"] = encoded(deps)
    put(work / "owner.resources", host)
    for n in sorted(files):
        put(work / "layout" / n, files[n])
    put(work / "layout-manifest.json", encoded({"preserved": keep, "sha256": {n: digest(files[n]) for n in sorted(files)}}))
    print("Runtime closure checked:", len(deployed), "implementations,", len(keep),
          "unchanged owner assets including 3 nonframework compiler references.")

def resources(data):
    # Win32 resource payloads are unchanged even though the new host has different RVAs.
    pe = struct.unpack_from("<I", data, 60)[0]
    require(data[pe:pe+4] == b"PE\0\0" and struct.unpack_from("<H",data,pe+4)[0] == 0x8664, "Wrong host")
    opt = pe+24
    require(struct.unpack_from("<H",data,opt+68)[0] == 2, "Expected GUI subsystem")
    sections = opt + struct.unpack_from("<H",data,pe+20)[0]
    mappings = [struct.unpack_from("<IIII",data,sections+40*i+8) for i in range(struct.unpack_from("<H",data,pe+6)[0])]
    def position(rva, size):
        return next(raw+rva-base for _,base,length,raw in mappings if base <= rva and rva+size <= base+length)
    resource, size = struct.unpack_from("<II",data,opt+112+16)
    root = position(resource,size)
    result = {}
    def visit(at, key):
        require(len(key) < 4, "Invalid resource directory")
        count = sum(struct.unpack_from("<HH",data,at+12))
        for i in range(count):
            name, child = struct.unpack_from("<II",data,at+16+8*i)
            if name >> 31:
                off = root+(name&0x7fffffff)
                name = data[off+2:off+2+struct.unpack_from("<H",data,off)[0]*2].decode("utf-16le")
            path = key+(name,)
            off = root+(child&0x7fffffff)
            if child >> 31:
                visit(off,path)
            else:
                start,n,_,_ = struct.unpack_from("<IIII",data,off)
                pos = position(start,n)
                require(path not in result, "Duplicate native resource")
                result[path] = digest(data[pos:pos+n])
    visit(root,())
    require(result and {3,14,16,24}.issubset({k[0] for k in result}), "Missing icon, version or manifest")
    return result


def packed_string(b):
    require(len(b)<128, "Unexpected bundle entry length")
    return bytes([len(b)])+b


def bundle(work, layout, test=False):
    name = "Verification" if test else APP
    host = bytearray((work/(name+".host")).read_bytes())
    marker = host.find(inv.MARKER)-8
    require(marker>0 and host.count(inv.MARKER)==1 and host[marker:marker+8]==bytes(8), "Missing .NET 10 host slot")
    require((name+".dll").encode()+b"\0" in host,"Wrong host entrypoint")
    out = work / ("test-bundle/Verification.exe" if test else "Scrufboy10.package")
    out.parent.mkdir(exist_ok=True)
    items, slots = [], {}
    identity = hashlib.sha256(host)
    with out.open("xb") as dest:
        dest.write(host)
        for key, src in sorted(layout.items()):
            body = src.read_bytes()
            if key.endswith(".deps.json"):
                kind = 3
            elif key.endswith(".runtimeconfig.json"):
                kind = 4
            elif key.endswith(".config"):
                kind = 0
            elif key in NATIVE:
                kind = 2
            else:
                kind = 1
            if kind == 1:
                dest.write(bytes((-dest.tell()) % 4096))
            pos = dest.tell()
            dest.write(body)
            if kind in (3,4):
                slots[kind] = (pos,len(body))
            items.append(struct.pack("<QQQB",pos,len(body),0,kind)+packed_string(key.encode()))
            identity.update(key.encode()+hashlib.sha256(body).digest())
        header = dest.tell()
        dest.write(struct.pack("<iii",6,0,len(items)))
        dest.write(packed_string(("Scrufboy_"+identity.hexdigest().upper()[:32]).encode()))
        dest.write(struct.pack("<QQQQQ",*slots[3],*slots[4],1))
        dest.writelines(items)
        dest.seek(marker)
        dest.write(struct.pack("<Q",header))


NATIVE = {"D3DCompiler_47_cor3.dll","PenImc_cor3.dll","PresentationNative_cor3.dll",
          "vcruntime140_cor3.dll","wpfgfx_cor3.dll"}


def pack(work, sha, verify):
    folder = work/"layout"
    manifest = json.loads((work/"layout-manifest.json").read_bytes())
    hashes = manifest["sha256"]
    require(hashes[APP+".dll"] == sha, "Owner link changed")
    layout = {key: folder/key for key in hashes}
    for key, src in layout.items():
        require(inv.safe_relative(key) and inv.present(src) and P["filehash"](src)==hashes[key],
                "Layout changed: "+key)
    if not verify:
        fixture = {k: v for k,v in layout.items() if not k.startswith(APP+".")}
        for ext in ("dll","deps.json","runtimeconfig.json"):
            n = "Verification."+ext
            fixture[n] = work/"Fixture"/n
        bundle(work,fixture,True)
        bundle(work,layout)
    with (work/"Scrufboy10.package").open("rb") as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as blob:
        before = resources((work/"owner.resources").read_bytes())
        require(resources(blob) == before,"Native resource drift")
        marker = blob.find(inv.MARKER)-8
        header = struct.unpack_from("<Q",blob,marker)[0]
        base = (work/(APP+".host")).read_bytes()
        require(marker>0 and blob[:marker]==base[:marker] and blob[marker+8:len(base)]==base[marker+8:], "Host changed")
        blob.seek(header)
        require(struct.unpack("<iii",blob.read(12))==(6,0,len(layout)), "Invalid bundle version")
        require(P["readstr"](blob).startswith(b"Scrufboy_"), "Wrong identity")
        dep,ds,config,cs,flags = struct.unpack("<QQQQQ",blob.read(40))
        require(flags==1 and digest(blob[dep:dep+ds])==hashes[APP+".deps.json"] and
                digest(blob[config:config+cs])==hashes[APP+".runtimeconfig.json"],"Runtime metadata mismatch")
        actual = {}
        last = len(base)
        for i in range(len(layout)):
            at,n,compressed,kind = struct.unpack("<QQQB",blob.read(25))
            key = P["readstr"](blob).decode()
            require(not compressed and last<=at and at+n<=header and
                    (kind!=1 or at%4096==0) and key not in actual, "Bad bundle range")
            actual[key] = digest(blob[at:at+n])
            last=at+n
        require(blob.tell()==len(blob) and actual==hashes and
                all(actual[n]==h for n,h in manifest["preserved"].items()), "Bundle inventory mismatch")
        print("Verified",len(actual),"bundle files and",len(before),"unchanged native resource payloads.")
        print("Scrufboy .NET 10 package SHA256",digest(blob),"bytes",len(blob))


if __name__ == "__main__":
    mode, job, verified = sys.argv[1:]
    root = Path(job).resolve()
    require(mode in ("prepare","pack","verify") and root.parent == ROOT/"Changes"/"obj" and
            re.fullmatch(r"DotNet10Check-[0-9a-f]{32}",root.name) and
            re.fullmatch("[A-F0-9]{64}",verified), "Unexpected build context")
    if mode=="prepare":
        prepare(root,verified)
    else:
        pack(root,verified,mode=="verify")
