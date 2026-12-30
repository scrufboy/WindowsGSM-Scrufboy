# WindowsGSC

**Windows Game Server Control** is Scrufboy’s WindowsGSM fork. The installed Windows application keeps its original title, **LWC Game Server Manager**. It brings together **Valheim mod updates through r2modman, Steam and Xbox roster tracking, Discord commands and status cards, restart backups** and the Living World Core desktop theme. The documented installation recognized **99 distinct server profiles**, including game variants.

**[Feature history](Changes/FEATURE-HISTORY.md)** follows the work recorded during development, including what was proposed, staged or tested. **[Development log](Changes/DEVELOPMENT.md)** traces the retained C# changes through the source, integration checks and all 48 recorded test assertions.

## Downloads

- [WindowsGSC tools 0.1.0](https://github.com/scrufboy/WindowsGSM-Scrufboy/releases/tag/windowsgsc-tools-v0.1.0) includes read-only checks for server readiness and archive health, plus offline models for restart reporting and Steam branch selection. The tools require Python 3.11 or later. All 50 tests passed from the extracted tool archive.
- [Node GSC](https://github.com/scrufboy/Serves-U-Right/releases) is the separate Electron desktop manager for Windows x64. Its portable download runs independently of WindowsGSC.

This repository contains **the available C# changes and validation files**. The original Windows build combines those changes with an earlier compiled WindowsGSM application module. The owner retains that module locally. Its original C# source is unavailable. This repository alone cannot build the complete Windows application.

## Scrufboy on .NET 10

The owner’s Windows installation is running the December 30 self-contained .NET 10.0.16 build. One production Valheim world returned with all 15 plugins loaded and a registered PlayFab session. Client joins and other game profiles remain unverified by this deployment.

The [30 December review](Changes/Upgrade/REVIEW.md) covers one stop per instance, restart backup ownership, ZIP index checks with an earlier fallback, and recovery from a partially saved Valheim slot change. The core update passed 73 checks. The CLR prepared 75 linked methods.

The [.NET 10 win-x64 package](Changes/Upgrade/DOTNET10.md) includes the linked Scrufboy changes and the .NET 10.0.16 Windows Desktop runtime. The bundled test fixture passed 73 checks. The verifier compared 491 entries and all 13 native resource payloads. This source update includes an [attended deployment reference](Changes/Upgrade/Install-Reviewed10.ps1.txt) with installation paths removed. The application binary, live configuration, plugins and saves stay private.

## Engineering priorities

The [fork R&D register](Changes/FORK-RD.md) compares release notes, issues and proposals with the owner’s existing work. It covers backup reporting, process ownership, Steam branches, mod updates, Discord, diagnostics and .NET 10. Microsoft ended support for [.NET 8](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core) on November 10, 2026. The historical .NET 8 runtime remains an offline reproduction input. The December 29 offline reproduction matched the release DLL and verified all 31 original resources and 471 other bundle entries.

The [offline acceptance models](Changes/FORK-TEST-PLAN.md) cover six backup reporting scenarios and five Steam branch scenarios. The restart report separates the operator’s last attempt from archive health. The branch model tests updates, retries, validation, distribution and downgrade prevention with simulated files. All 50 diagnostic and model tests passed on Windows. The models do not modify the desktop application.

## Backup health

The [offline readiness check](Changes/READINESS.md) tests access to selected folders, measures available disk space and checks the saved Windows process reference when provided. It reports configuration file presence without reading the settings. Both diagnostic tools run separately from the desktop application.

The [read-only backup checker](Changes/BACKUP-HEALTH.md) reports whether the newest matching ZIP passes structural and payload checks. When it fails, the checker can identify an older readable candidate across up to four directories. It runs independently of the Windows application using Python 3.11 or later. A game restore still needs separate verification.

## What operators can review

| Workflow | What the project records show |
| --- | --- |
| Valheim mods | Pair a stopped server with an r2modman profile. Apply All Updates preselects updates to existing packages. Apply Approved respects dependencies, preserves existing configuration and excludes pinned LWC packages. |
| Crossplay | The earlier manager tracks Steam and Xbox players together and distinguishes a provisional PlayFab code from a ready invitation. |
| Discord | The development record covers 13 registered `/wgsm` subcommands, in-game messaging through `/munin`, lifecycle cards and Valheim maintenance reports. The [feature history](Changes/FEATURE-HISTORY.md) distinguishes local checks from live delivery tests. |
| Desktop | The [desktop controls](Changes/Tray.cs) add explicit exit, foreground restoration and a per-user close preference. The existing LWC theme, artwork and startup arrangement are preserved. |
| Restart backups | With Backup on Stop enabled, a clean restart waits for the existing backup operation after the original server process exits. If the archive fails, the manager logs the failure and the restart can continue. |
| Scheduling | The selected server’s view shows loaded cron jobs, the next restart, projected backup timing and the latest matching ZIP. It reads the existing scheduler and respects the configured backup location. |
| Players and capacity | The grid keeps the online count separate from saved capacity. A query reporting `3/10` with 20 configured slots displays `3/20`. Missing readings use a dash. Edit Config and the tray both target the selected server. |
| Optional Valheim synchronization | When the supported Azumatt MaxPlayerCount plugin and configuration are present, the manager asks before changing both settings. It limits synchronized edits to 1–64, checks for concurrent edits and verifies what was saved. Restart the game server to apply a mod change. Crossplay may impose another limit. |

## Reading the source

- [Changes](Changes/) contains the WPF and Windows Forms project with .NET 8 reproduction and .NET 10 targets, the contract for the existing host and the owner’s C# changes.
- [Verification](Verification/) contains the simulated controls and processes, test fixtures and [recorded results](Verification/test-results.txt). [Validation](Validation/) and [ReleaseCheck](ReleaseCheck/) cover the compiled output checks.
- The build, first-install, packaging and release identity scripts appear as plain-text references. The machine-specific ReleaseCheck entry point is also a text reference. Placeholders replace private locations. Hash pins and operation guards are unchanged.
- The complete historical C# tree is unavailable. The original offline build requires the December 1, 2026 owner module, its matching runtime and four pinned libraries. Those inputs, executables, Git history and local server data are excluded.
- The recorded toolchain uses .NET SDK 8.0.428, Windows Desktop 8.0.34, PowerShell 7, Git and Python 3.11 or later. The C# changes target `net8.0-windows8.0`.

## Verification

The [48 passing simulated checks](Verification/test-results.txt) cover mod configuration, tray behavior, selected-server edits, unknown player counts, scheduling and restart ordering. They include a concurrent edit, a still-running process, an archive exception and a failed archive result. Real-world saves, restored worlds, multiplayer capacity and Windows foreground behavior require separate tests.

The offline build procedure checks the original assembly resources and the other 471 bundle entries, and asks the CLR to prepare the changed methods without launching the manager. The release audit compared all six input hashes and both output hashes to their recorded values. It did not rerun the build, start a server or perform a deployment.

| Historical .NET 8 reference | Bytes | SHA-256 |
| --- | ---: | --- |
| `WindowsGSM.exe` | 309,529,363 | `911AF52E21F85EB5CD0F0F78DB8068486478775AA19BDE265E416EEB8B6E4D9D` |
| `WindowsGSM.dll` | 13,758,976 | `4BFAE8EF5658D1A02500E4FAE9746DB9475D383E95FC925161C64F3561DBBE3B` |

These hashes identify the owner’s reference build. Compare the tools ZIP with SHA256SUMS.txt from the matching tools release. The single-file executable already embeds its application DLL. A matching filename or version label alone cannot establish the same build.

## Attribution

WindowsGSM credits TatLead (2019) in its [upstream MIT license](https://github.com/WindowsGSM/WindowsGSM/blob/master/LICENSE). Scrufboy maintains the changes described here independently.

The four named build dependencies have public package records for [ControlzEx](https://www.nuget.org/packages/ControlzEx), [MahApps.Metro](https://www.nuget.org/packages/MahApps.Metro), [Mono.Cecil](https://www.nuget.org/packages/Mono.Cecil) and [NCrontab.Signed](https://www.nuget.org/packages/NCrontab.Signed). These references identify the projects. The exact dependency versions and complete notices for the original compiled bundle were outside this audit. This record does not grant additional redistribution rights.

The [WindowsGSM MIT notice](THIRD-PARTY-NOTICES.txt) accompanies these materials.
