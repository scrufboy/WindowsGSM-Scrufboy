# LWC Game Server Manager development record

Start with the [feature history](FEATURE-HISTORY.md) for the earlier work on Apply All Updates, r2modman workflows, Discord commands and cards, and the LWC theme. That account draws on the owner’s development records. This technical log follows the C# changes that can be traced through the retained Windows source.

The December 29 changes coordinate restart backups, expose the scheduler’s loaded jobs, separate reported players from configured capacity and synchronize an optional Valheim mod setting. They also improve the Windows desktop controls. Preserving the existing custom manager required integrating those changes against its exact compiled interfaces.

This history identifies what the available C# files implement, what the earlier owner build already supplied, and what the release checks actually establish. The numbered checks below refer to [the recorded test run](../Verification/test-results.txt).

## Timeline and limits of the record

| Milestone | Evidence | What it establishes |
| --- | --- | --- |
| Earlier development | [Feature history](FEATURE-HISTORY.md) and historical packaging notes | An earlier Windows host provided the native shell, resource layout and dependency set. The notes record a 4,096-byte alignment for the historical packaging check. Earlier feature work is documented separately from the surviving source revisions. |
| December 1, 2026 | Owner module identity, packaging record and the [integration checks](../ReleaseCheck/OwnerLink.cs) | A customized LWC build already existed. Its compiled module is a required input. The original project tree and the sequence of earlier edits are incomplete. |
| December 29, 2026 | Scrufboy’s first retained Windows source commit, `b1ec3a0` in the owner’s development history | The checked-in change set covers the C# work, build and package checks, simulated controls and the 48 recorded passes. The commit groups this work together. It does not supply separate dates for each feature. |
| December 29, 2026, subsequent project work | Project inventory notes and the next development commit | A separate application was added alongside the manager. The Windows change files remained the same. Later experiments in that application are outside this Windows release. |
| Source release review | Hash comparisons and review of the text export | The six original inputs, release library and installed application matched the approved identities. No server was restarted, no application was deployed and the simulation suite was not rerun during the export. |

The commit identifier belongs to the owner’s original development repository. The public source snapshot has its own history. This record draws on the approved files and project notes. The unavailable application source has not been reconstructed from binaries.

## What the earlier manager already supplied

- **LWC identity and Valheim maintenance.** The integration check requires the existing `MahAppSwitch_LwcTheme` field and `ReportValheimMaintenanceResult` method. It rejects an input already carrying the new `scrufUi` field. This identifies an earlier custom host with LWC theme controls and a Valheim maintenance reporting entry point. The method name alone cannot establish which repairs, updates or mod operations it performed.
- **Server lifecycle and settings.** The [compile-time contract](Contract.cs) identifies the existing server table, server IDs, statuses, process references, configuration access, log, Edit Config controls and stop operation. The earlier manager supplies those implementations. Contract stubs supply signatures for compilation only.
- **Schedules and archives.** The previous manager already parsed crontab jobs, tracked restart settings, supplied the Backup on Stop switch and implemented the archive operation. The earlier ordinary-stop handler remains responsible for its own backup. The current change addresses the gap during restart.
- **Desktop behavior.** The Windows host already had a notification icon, Minimize on Start, a settings panel, exit confirmation and an existing shutdown path. The owner’s installation notes also record interactive-logon startup and single-instance activation. The retained change files do not establish when the activation mechanism first shipped. The source release installs no scheduled task or shortcut.
- **Game profiles.** The project’s release inventory records 46 built-in profile keys and nine bundled references. The latter cover Arma 3, Minecraft All the Mods 10, Enshrouded, Farming Simulator 22 and 25, Minecraft NeoForge, Project Zomboid, SCP Secret Laboratory and Valheim. Several profiles can represent variants of a game. These counts describe references in the earlier environment. They do not establish new game implementations, playable server counts or public distribution of those plugins.

The project’s separate plugin inventory found custom start and stop declarations across the sampled plugin sources. That explains why a manager-level restart change must respect the original stop result. A declaration count alone cannot verify a particular game’s shutdown or save behavior.

## Changes to server operation

### 1. Complete the restart backup before handing control back

[Operations.cs](Operations.cs) records whether the selected server is restarting before awaiting the original stop method. It then verifies that the server is still in that transition. This prevents an ordinary stop from acquiring a second archive operation.

| Condition | Result |
| --- | --- |
| Ordinary stop or restart state has changed | Return the owner’s stop result and leave existing handling in charge. |
| Backup on Stop disabled | Skip the additional archive. |
| Setting cannot be read | Log a warning and return the stop result. |
| Original stop reports failure | Preserve that result. Log a skipped backup when the option is enabled. |
| Original process missing, still running, or replaced by a different tracked process | Skip the archive and log that the original exit could not be confirmed. |
| Clean stop, same restart, enabled option and confirmed exit | Set the state required by the earlier archive routine, call it once and await completion. |
| Archive returns failure or throws | Record the failure and restore the restart state. The restart can continue without a new backup. |

The wrapper restores the internal and displayed restart status in a `finally` block. It stores the latest result and local time for the selected server when the UI is available. It does not start another server process itself. Relaunch remains the responsibility of the original workflow.

**Operational consequence.** Waiting for archive completion prevents an early relaunch during a successful archive. A restart can still proceed after an archive failure. Operators who require a successful restore point should check the result and verify the archive independently.

### 2. Make loaded jobs and backup timing visible

The schedule view is available from the server panel and tray. A wrapper around the existing scheduler’s `MainLoop` tracks its in-memory job list by server ID. It unregisters the list when the loop ends, provided that the same scheduler still owns the entry. An older loop finishing cannot remove a newer loop’s registration.

The view displays the selected server’s Backup on Stop and restart flags, its parseable restart expression, the loaded job types and their local times. It calculates the earliest upcoming restart among the loaded restart jobs. A projected backup requires both options and a known next restart. An inactive scheduler and an absent schedule are reported explicitly. The view reads already parsed jobs and leaves command files alone.

For archive history, the view starts with the manager’s backup directory. It honors a nonempty `backuplocation` override in `BackupConfig.cfg`, expands environment variables and considers ZIP names matching the selected server ID. It selects the newest by UTC modification time and displays local time. A missing ZIP or unavailable folder gets its own message. The view does not test whether the ZIP can be restored. No independent backup timer, retention policy or restore algorithm was added.

### 3. Separate players online from configured slots

[ScrufboyRules.cs](ScrufboyRules.cs) and [Operations.cs](Operations.cs) replace the grid’s original capacity binding with a one-way **Online / slots** display. The right side comes from the selected record’s saved `servermaxplayer` setting. The left side depends on server status and the query response.

| State and example input | Display | Reason |
| --- | --- | --- |
| Stopped, 21 configured | `0/21` | A stopped instance has no online players. |
| Started, response `3/10`, 20 configured | `3/20` | The query supplies the online count. The manager keeps its configured limit. |
| Started, response unavailable, 24 configured | `—/24` | An unreadable response cannot establish zero online. |
| Started, valid response `4/10`, invalid setting | `4/—` | The saved limit is unknown. |

The manager accepts whole slot counts from 1 through 100,000. A running server’s reported capacity can be shown separately in the tray editor. A configured value is an administrative setting. A game, network backend or mod can impose a different limit.

**Edit Config** enables the numeric control after the existing refresh succeeds, initializes it from the saved setting and checks the selected row against the editor’s server ID before saving. The original save handler stays in the flow. **Edit configured slots** in the tray reads the selected server and rechecks both the selection and the previous saved value after the prompt. Both paths reread the saved value, refresh the affected cached capacity and update the grid. A query refresh cannot silently substitute its own limit for the configured value.

### 4. Coordinate an optional Valheim capacity edit

[Capacity.cs](Capacity.cs) recognizes a specific Azumatt MaxPlayerCount installation under BepInEx. Both the expected plugin DLL and its configuration must be present. A leftover configuration alone is ignored. The manager limits this synchronized edit to **1 through 64**.

1. Prepare the change against strict UTF-8 text. Reject files larger than 1 MiB, read-only files, reparse-point files, a missing or duplicate setting, and invalid prior values.
2. Preserve the surrounding text and replace only the numeric span. If no change is needed, skip the mod write.
3. Ask the operator to confirm changing both settings. Recheck the selected server and saved manager value after confirmation.
4. Save and reread the manager setting first. Only a matching result allows the mod write.
5. Write and flush a unique temporary file beside the configuration. Compare the current text with the version read during preparation, replace the file, verify the result and clean up any pending file.

A concurrent edit detected before replacement aborts the mod write. The manager and the mod are two separate saves. If the second fails, the UI warns that the manager may already hold the new value. The operator needs to reconcile the settings before relying on them. Applying a mod change requires a game-server restart. Crossplay may impose an additional limit.

### 5. Restore, hide and exit predictably

[Tray.cs](Tray.cs) calls the original initialization, then attaches the extra controls once through the Windows dispatcher. The tray label identifies the fork as **Scrufboy | LWC Game Server Manager**.

- Left-click restores a hidden or minimized manager, requests activation of an inactive window and hides an already active window. The existing minimize callback can still hide the window without activating it. Right-click leaves visibility unchanged.
- The tray menu provides Show, Scheduled backups and cron jobs, Edit configured slots, Minimize to tray on X and Exit. Settings also includes the close preference and explicit exit.
- Closing with X hides the window by default. The code first cancels the WPF close, then queues the hide. A confirmed exit or shutdown in progress is allowed through. The per-user preference is written only when toggled. If saving fails, the change applies to that session.
- Explicit exit checks every server row for a start, stop, restart, update or backup in progress. It asks the operator to wait when one of those operations is active. Otherwise the existing confirmation and shutdown flow runs. That flow can stop servers. The added menu is disposed when the window closes.

Windows can restrict which window takes foreground focus. The simulated tests below establish which actions the application requests. Actual foreground behavior requires an interactive Windows session.

## How the existing application was preserved

### Interface and assembly checks

The change project targets `net8.0-windows8.0` with WPF and Windows Forms. [OwnerLink.cs](../ReleaseCheck/OwnerLink.cs) matches the original method signatures and checks for compatible method bodies. Six existing implementations remain callable through private `Prior_` methods. The tray click handler is replaced directly.

| Entry point | Integration |
| --- | --- |
| `Server_BeginStop` | Preserve the original result and await an eligible restart backup. |
| `CrontabManager.MainLoop` | Track loaded jobs for the lifetime of the existing scheduler. |
| `Refresh_EditConfig_Data` | Enable and initialize the selected capacity editor. |
| `Button_EditConfig_Save_Click` | Validate selection, confirm optional synchronization and verify the result. |
| `InitializeBackupOnStop` | Keep the original controls and attach the added UI. |
| `OnClosing` | Apply close-to-tray behavior while preserving explicit exit. |
| `NotifyIcon_MouseClick` | Handle show, hide and activation directly. |

The integration also adds three window helpers for schedule registration, cleanup and restoration. It retains async state-machine references and marks the assembly with the Scrufboy fork identity. The release checker verifies the original module ID, types, method and field signatures, the existing theme field and embedded resource hashes. The build record identifies **31 original embedded resources**. Additional runtime assembly references and unresolved new member references fail the check.

[Validation](../Validation/Program.cs) checks the approved library hash and asks the CLR to prepare the changed methods, including async state-machine methods. The threshold is at least 35 prepared methods. It does not invoke a manager constructor, entry point or event handler. This checks runtime resolution separately from the behavior simulations.

### Offline packaging and first-install boundaries

The original build requires PowerShell 7, Git, .NET SDK 8.0.428, Windows Desktop 8.0.34 and Python 3.11 or later. Package sources are cleared. The owner’s compiled December module, runtime template, ControlzEx, MahApps.Metro, Mono.Cecil and NCrontab.Signed are each pinned by SHA-256. Mono.Cecil is used during integration.

The runtime template has a data header, an empty application slot and no active bundle identity. The packaging check reconstructs the December identity in memory, then computes the Scrufboy identity from the reviewed module. In installed verification mode it compares the embedded DLL, the manifest and the bytes of the other **471 bundle entries**. Each entry represents a file. Several files may belong to a single third-party package. This procedure preserves the native resources and version fields while assigning a distinct bundle identity.

| Historical reference | Bytes | SHA-256 |
| --- | ---: | --- |
| December 1 owner module | 13,740,032 | `3F5440FD9F7E58D0DC519E75DBBE7D7E1BA0711A3725D861484823DD55045E4D` |
| December 1 application identity | 309,510,420 | `F9D3D985ED54CDA789305D6ADD3C8C27900CA874A433E3D9B6D415D667F31BB6` |
| Scrufboy release DLL | 13,758,976 | `4BFAE8EF5658D1A02500E4FAE9746DB9475D383E95FC925161C64F3561DBBE3B` |
| Scrufboy application | 309,529,363 | `911AF52E21F85EB5CD0F0F78DB8068486478775AA19BDE265E416EEB8B6E4D9D` |

The first-install reference describes staging into an unoccupied destination, refusing a linked destination, checking for the manager and Valheim processes, verifying staged bytes and checking the final read-only file. It refuses replacement of an existing manager. The reference is evidence of a guarded installation path. It cannot establish the date or method of an earlier deployment. The source snapshot contains no runnable installer, game data, private build inputs or live configuration.

## What the 48 recorded checks cover

[Probe.cs](../Verification/Probe.cs) supplies simulated controls, server records, a scheduler and an archive operation. It uses temporary files for the mod test and a short-lived SDK helper for a process that has exited. The active-process case uses the test process itself. No game process is needed.

| Recorded checks | Assertions |
| --- | --- |
| 1–6 | Ignore a dormant config, recognize the fixture plugin, change only the requested digits from 20 to 24, skip a same-value edit, detect concurrent edits and clean temporary files, reject duplicate keys. |
| 7–8 | Preserve the original initialization and attach the added menu and settings controls. |
| 9–14 | Ignore right-click for visibility, restore a hidden window, raise an inactive window, hide an active one, choose restoration for a minimized window and handle the minimize callback. |
| 15–18 | Cancel and hide on X, delegate explicit exit to the owner, respect the disabled preference and allow confirmed exit handling. |
| 19–23 | Display `0/21` and `3/20`, load 20 into the editor, update only the selected fixture to 24 and retain that setting on the next query as `4/24`. |
| 24–31 | Reject eight invalid capacity inputs. They cover null, empty text, zero, a negative number, a fraction, an excessive value, leading whitespace and an embedded line break. |
| 32–37 | Preserve unknown online status for six responses. They cover null, empty text, a lone number, a negative online count, a malformed limit and an extra separator. |
| 38–39 | From 5 p.m. on December 29, 2026, calculate the next daily 6 a.m. occurrence on December 30 and complete the scheduler wrapper when the fixture ends. |
| 40–42 | Wait for the simulated archive, restore restart state only after completion and invoke backup exactly once. |
| 43–46 | Honor the disabled setting, skip an unclean stop, leave ordinary stop to the original handler and skip an active process. |
| 47–48 | Recover restart status and record continued restart after both a thrown exception and a returned backup failure. |

These are 48 assertions with several input variations. They establish the recorded behavior of the fixtures. They do not verify a real world save, ZIP recovery, live mod compatibility, multiplayer capacity, every game profile or interactive Windows focus. The exact contents and redistribution terms of the historical bundle remain outside the public source review.
