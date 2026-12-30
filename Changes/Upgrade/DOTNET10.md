# Scrufboy Windows Desktop package on .NET 10

The owner build now produces an offline win-x64 application package. The December module remains the base. This package contains the owner’s changes, Windows Desktop and the self-contained Microsoft .NET 10 host. The owner deployed the verified package on December 30, 2026.

## Build and verification

The [owner build](../../README.md#reading-the-source) is required. The [build reference](../../Build-Scrufboy.ps1.txt) contains placeholders. Keep the approved .NET 8 SDK in place. Install the verified Microsoft Windows x64 SDK 10.0.405 with .NET and Windows Desktop 10.0.16 alongside it in a separate owner tools directory.

```powershell
.\Build-Scrufboy.ps1 -Package10
```

The SDK also needs the signed win-x64 runtime packs for Microsoft.NETCore.App, Microsoft.WindowsDesktop.App and Microsoft.AspNetCore.App at 10.0.16 in a separate offline RuntimePacks/10.0.16 folder beside the two SDK folders. The script uses only local sources. The ASP.NET pack satisfies an SDK restore dependency for the fixture. The desktop application does not acquire an HTTP server.

## What the build checks

The ordinary build reproduces the approved .NET 8 reference first. The optional build compiles the upgrade sources on .NET 8 and then targets the same changes at net10.0-windows. Both link against the owner’s December module. The original module stays untouched. All .NET 10 output is isolated under an ignored build directory.

| Check | Verified result |
| --- | --- |
| Approved release | 48 checks passed. The CLR prepared 46 methods. Both installed and release hashes matched. |
| .NET 8 core update | 73 checks passed. A memory-only package preserved 471 other entries and reproduced the approved release byte for byte on round trip. |
| .NET 10 link | 17 exact framework identity changes matched both runtime sets. The remaining 57 identity rows were unchanged. The verifier resolved 70 new members and 1,541 existing references in the upgraded scopes. |
| .NET 10 runtime | All 73 fixture checks passed. The CLR bound all 17 selected references and prepared 75 linked methods. The owner module ID, all 74 reference names and all 31 embedded resources matched. |
| Self-contained win-x64 test | The published WPF fixture loaded its own Core, Windows Forms and WPF assemblies from the offline runtime packs and passed 73 checks. The application host remains separate. |
| Linked .NET 10 DLL SHA-256 | `4A86C987A14D328E8834EB501879F848FD06B316FEE0DBCC9DF27F0F723405E5` |

The [inventory](RuntimeInventory.py) validates the release metadata and Microsoft pack manifests. Eight files from existing dependency packages overlap the newer runtime. They cover CodeDom, configuration, event logging and its messages, data protection, pipelines, text encoding and JSON. Of the 205 packaged compile references, 202 match SDK reference filenames. Interop.NetFwTypeLib, System.Linq.Async and System.Management need individual handling. Names alone cannot establish binary or plugin compatibility.

## Single-file package

The packaging step resolves each of the eight implementation overlaps in favor of the signed runtime pack, checks the three competing Windows Desktop implementations against the SDK fixture, retains the three nonframework compiler references, and preserves the original single-language layout. The runtime and dependency manifests both target .NET 10. The old BinaryFormatter switch is omitted. The existing Valheim configuration was checked after startup.

| Verified item | Result |
| --- | --- |
| Package SHA-256 | `F618503D6798C8E85453214222A6794D0644498F474EF173E79B31D7980792B7` |
| Size | 217,032,776 bytes |
| Bundle | 491 entries, 271 runtime implementations, 42 unchanged owner assets |
| Resources | All 13 native resource payloads and 31 managed resources matched |
| Runtime test | 73 checks passed in a separate single-file WPF fixture with its own .NET 10.0.16 host |

The fixture runs the owner’s test doubles. It never starts the live manager or a game. The [packaging script](Package10.ps1) invokes the SDK host writer and the [bundle checker](Package10.py). No user settings, saves, credentials or live plugins are included in the source release.

## Live validation on December 30, 2026

The existing Windows logon task started the reviewed self-contained package after a saved shutdown. The executable matched the package SHA-256, the extracted application matched the linked DLL SHA-256, and the loaded runtime files identified Windows Desktop 10.0.16. The read-only file attribute was preserved.

One Valheim process returned under the original manager. The existing world produced a fresh roster. BepInEx initialized the ServersideQoL patcher and loaded 15 plugins with zero failures. PlayFab registered the server and issued a crossplay join code. The same 15 Unity graphics and intro-video errors appeared before and after this upgrade. No client joined as part of this check. This validates one live configuration. Other games, remote client joins and a transfer to Node GSC remain separate tests.

## Follow-up candidate, pending deployment

The owner-link update replaces a standalone TatLead Patreon hyperlink with the Scrufboy GitHub profile when both its destination and its label match. It preserves the upstream credits. The actual control type still needs a visual check. The offline build passed 73 checks and retained all 31 managed and 13 native resource payloads. The new package SHA-256 is `4453A77F9BCAD096C369C1CE6B4796A1F46F88718FE0E9A7FE205E1661CBFEB8`. This package has not been installed.

Use `-Package10` to check this candidate. The `-Reproduce10` comparison below refers to the deployed revision before this link change. It should reject changed application bytes.

## Reproducing the deployment

Run `.\Build-Scrufboy.ps1 -Reproduce10` in the owner repository. The build reconstructs the historical .NET 8 host in memory from the pinned template, without needing an old executable. It compares the rebuilt .NET 10 application DLL and single-file package with the recorded release and rechecks the running installation on disk. The post-deployment build reproduced the installed 217,032,776-byte executable byte for byte. This command never starts or stops a server.

## Attended handoff

Use the [fresh roster check](Fresh-Roster.ps1.txt) against the selected server and world before stopping anything. Require two advancing zero-player samples, the same manager and game process, and independent connection evidence. A stale or missing reading blocks shutdown. Recheck immediately before confirmation. Exit through the manager’s own menu. Wait for the completed save, closed game and released manager. Verify the exact installed hash and the new package before activation. Keep the original task and shortcuts, then confirm the new manager, world revision, plugin loader, player count and crossplay registration. Stop if the expected installation or roster differs.
