# Windows Desktop compatibility on .NET 10

The installed manager and its bundled runtime remain on the approved release. The .NET 10 check runs a separate test process against the verified candidate. It never starts the manager or a game server.

## Run the check

The [owner build](../../README.md#reading-the-source) is required. The reviewed [script reference](../../Build-Scrufboy.ps1.txt) contains placeholders. Keep the approved .NET 8 SDK in place. Install the verified Microsoft Windows x64 SDK 10.0.405 with .NET and Windows Desktop 10.0.16 alongside it in a separate owner tools directory.

```powershell
.\Build-Scrufboy.ps1 -DotNet10Check
```

The command runs the release and [candidate](REVIEW.md) checks with SDK 8.0.428 first. Only the .NET 8 linker produces the candidate. The additional check uses [Microsoft’s Windows-specific target framework](https://learn.microsoft.com/en-us/dotnet/standard/frameworks) `net10.0-windows` for the change library, fixtures and validator. Restore uses local framework packs with package sources cleared. The extra compiler outputs, CLI home and intermediate files stay under a unique ignored `Changes/obj/DotNet10Check-*` directory. The ordinary build and `-Candidate` still target .NET 8.

## Evidence from the local Windows x64 run

| Stage | Observed |
| --- | --- |
| Approved .NET 8 release | 48 checks passed, 46 linked methods prepared. The complete executable, release DLL, native resources and all 471 other packaged files matched. |
| .NET 8 candidate | 60 counted checks passed. The linker resolved 66 new member references and preserved 950 original types, 3,852 methods, 6,394 fields and all 31 embedded resources. The CLR prepared 73 linked methods. |
| .NET 10 change library | The upgrade sources compiled with zero warnings and zero errors. The standalone library SHA-256 was `BDF89157970EC810E3C9DD4C1BB1B304E8360DB85048E2B80D5501E62CD95E5E`. |
| .NET 10 verification | 60 counted checks passed using simulated manager controls and private fixtures. The fixture reported Windows Desktop on .NET 10.0.16. |
| .NET 10 validation | CLR 10.0.16 x64 prepared the same 73 linked methods. The metadata check matched the owner module ID, all 74 assembly reference names and all 31 resource hashes. |

The candidate SHA-256 was `9CBD8813EE11CCBEA03591F2403481DD196168CFD9F5C216A5E5938FABDF1755` before and after the additional check. The .NET 10 change library remained separate. The check neither linked it into the owner module nor replaced any bundled file. The original release DLL and installed executable matched the approved hashes.

## Before migrating the manager

1. Obtain owner-approved, rebuildable host inputs and a matching offline .NET 10 Windows Desktop packaging toolchain. Keep the existing host and its runtime together until a separate candidate has been reviewed.
2. Check every dependency, including native files and WPF resource loading. Preserve the owner’s artwork and plugin contracts. Compare actual dependency identities and file hashes. A reference-name match alone cannot establish compatibility.
3. Test a separate authorized candidate with synthetic settings. Exercise startup, tray activation, UI, plugin loading, scheduler timing, stop, backup, restore and relaunch. Preparing methods exercises the CLR loader and compiler without running manager logic.
4. Review a reproducible package and its manifest with the owner. Deployment requires separate authorization.
