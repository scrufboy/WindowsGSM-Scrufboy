# Windows Desktop compatibility on .NET 10

The installed manager and its bundled runtime remain on the approved release. The .NET 10 check runs a separate test process against the verified candidate. It never starts the manager or a game server.

## Run the check

The [owner build](../../README.md#reading-the-source) is required. The reviewed [script reference](../../Build-Scrufboy.ps1.txt) contains placeholders. Keep the approved .NET 8 SDK in place. Install the verified Microsoft Windows x64 SDK 10.0.405 with .NET and Windows Desktop 10.0.16 alongside it in a separate owner tools directory.

```powershell
.\Build-Scrufboy.ps1 -DotNet10Check
```

The SDK also needs the signed win-x64 runtime packs for Microsoft.NETCore.App, Microsoft.WindowsDesktop.App and Microsoft.AspNetCore.App at 10.0.16 in a separate offline RuntimePacks/10.0.16 folder beside the two SDK folders. The script uses only local sources. The ASP.NET pack satisfies an SDK restore dependency for the fixture. The desktop application does not acquire an HTTP server.

## What the build checks

The ordinary build reproduces the approved release first. The optional build compiles the upgrade sources on .NET 8 and then targets the same changes at net10.0-windows. Both link against the owner’s December module. The original module stays untouched. All .NET 10 output is isolated under an ignored build directory.

| Check | Verified result |
| --- | --- |
| Approved release | 48 checks passed. The CLR prepared 46 methods. Both installed and release hashes matched. |
| .NET 8 core update | 73 checks passed. A memory-only package preserved 471 other entries and reproduced the approved release byte for byte on round trip. |
| .NET 10 link | 17 exact framework identity changes matched both runtime sets. The remaining 57 identity rows were unchanged. The verifier resolved 70 new members and 1,541 existing references in the upgraded scopes. |
| .NET 10 runtime | All 73 fixture checks passed. The CLR bound all 17 selected references and prepared 75 linked methods. The owner module ID, all 74 reference names and all 31 embedded resources matched. |
| Self-contained win-x64 test | The published WPF fixture loaded its own Core, Windows Forms and WPF assemblies from the offline runtime packs and passed 73 checks. The application host remains separate. |
| Linked .NET 10 DLL SHA-256 | `4A86C987A14D328E8834EB501879F848FD06B316FEE0DBCC9DF27F0F723405E5` |

The [inventory](RuntimeInventory.py) validates the release metadata and Microsoft pack manifests. Eight files from existing dependency packages overlap the newer runtime. They cover CodeDom, configuration, event logging and its messages, data protection, pipelines, text encoding and JSON. Of the 205 packaged compile references, 202 match SDK reference filenames. Interop.NetFwTypeLib, System.Linq.Async and System.Management need individual handling. Names alone cannot establish binary or plugin compatibility.

## Remaining release checks

1. Preserve the owner’s native resources when preparing a new approved host. Resolve the eight conflicts deliberately, preserve plugin compiler references, regenerate dependency and runtime metadata, and compare every output to a reviewed manifest.
2. The old runtime configuration enables a [serialization switch removed in modern .NET](https://learn.microsoft.com/en-us/dotnet/core/compatibility/serialization/9.0/binaryformatter-removal). Exercise settings and plugins with supported serializers. Do not enable unsafe deserialization.
3. Test a separately authorized application with isolated settings, including WPF, tray activation, plugin compilation, backup and restore, scheduler, controlled stop and relaunch. The fixtures never launch the manager.
4. Review final hashes and get deployment approval. The current release remains pinned to its embedded .NET 8 runtime.
