# LWC Game Server Manager · Windows fork R&D register

**30 December candidate.** The [offline review build](Upgrade/REVIEW.md) implements per-server stop reservations, restart ownership checks, separate archive and attempt reporting, and retry of partially saved slot changes. It has passed the linked offline checks. The installed release remains unchanged.

**Plan the runtime migration in parallel.** [Microsoft's lifecycle table](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core) lists November 10, 2026 as the end of support for .NET 8 and November 14, 2028 for .NET 10 LTS. The pinned Windows build still targets .NET 8. Changing the target of the extension library alone cannot upgrade the bundled runtime.

This register covers the Scrufboy Windows fork. The register tracks work and acceptance tests. It makes no change to the Windows release. Versioned release notes describe what maintainers report shipping. Pull requests and issue descriptions supply design leads. A fix elsewhere is a reason to test this fork before assigning a defect.

## Tools available in this branch

| Question | Check | Limits |
| --- | --- | --- |
| Can the selected server's directories be listed? Is there enough space? Does a saved process reference still match? | [Offline readiness check](READINESS.md) with 13 tests | The operator supplies the locations and optional process reference. The check does not read settings, establish write access or authorize a restart. |
| Is the newest backup readable? Is there an older usable candidate? | [Backup health check](BACKUP-HEALTH.md) with 15 tests | ZIP integrity and bounded fallback search only. A separate restore test must confirm the game can use the contents. |
| How will we verify the schedule display and Steam branch handling? | [Acceptance plan](FORK-TEST-PLAN.md) | Six backup cases and five Steam cases have offline decision models. Windows integration remains pending. |

The diagnostic tools and decision models run separately from the Windows manager. They leave the live application, settings and services unchanged.

## What carries over from the Electron preview

The Windows and Electron managers have separate process and data owners. The following comparisons use [Serves-U-Right dev.6](https://github.com/scrufboy/Serves-U-Right/releases/tag/v0.1.0-dev.6) as a working reference. A preview test does not certify the Windows executable.

| Area | Demonstrated in the preview | Decision for this Windows fork |
| --- | --- | --- |
| Backup failure | The [operation handler](https://github.com/scrufboy/Serves-U-Right/blob/v0.1.0-dev.6/engine/manager.js) waits for the stop snapshot before updating or relaunching. | Keep the current Windows restart policy visible. Show a failed backup separately from an older readable ZIP. Add an explicit policy for stopping after backup failure before enabling automatic updates. |
| Steam branches | The [installer](https://github.com/scrufboy/Serves-U-Right/blob/v0.1.0-dev.6/engine/installer.js) checks named public branches, the local manifest and prior build receipts. The preview fixes the branch at instance creation. | Require the installed variant, requested branch and verified content to agree before distribution. In-place switching still needs a staged Windows implementation. Test equal build IDs with different content. |
| Mods | [Valheim review](https://github.com/scrufboy/Serves-U-Right/blob/v0.1.0-dev.6/docs/Mods.md) reads Gale and r2modman profiles and compares package versions with Thunderstore. The importer handles YAML and JSON package lists, streams large assets and protects pinned content. | Retain the existing stopped-server approval flow. Add read-only alerts first. Record whether the package is already installed, staged locally or only published. Never infer dedicated-server compatibility from version order. |
| Discord and crossplay | [Session and command checks](https://github.com/scrufboy/Serves-U-Right/blob/v0.1.0-dev.6/docs/Integration-gaps.md) distinguish a PlayFab registration from a confirmed roster. | Preserve the owner's Munin and Ravens routing. Require a fresh roster for empty-server maintenance, and test revoked permission during a queued operation. |

## Existing behavior to preserve

| Area | Evidence in this fork | Remaining question |
| --- | --- | --- |
| Restart and recovery | [Operations](Operations.cs) waits for a clean stop and the original process to exit before awaiting an enabled restart backup. A failed archive is logged and restart can continue. Ordinary Stop owns its own backup. | Can the operator distinguish skipped, failed and completed work from a verified restore point? |
| Schedules and capacity | The schedule view shows loaded jobs, next restart and newest matching ZIP. [Player display rules](ScrufboyRules.cs) separate online counts from configured slots. [Capacity handling](Capacity.cs) confirms an optional Azumatt MaxPlayerCount edit and checks for concurrent changes. | A ZIP timestamp cannot prove recovery. The manager and mod settings are separate writes. Configured capacity cannot prove that a client can join. |
| Windows controls | [Tray handling](Tray.cs) supports show, hide, activation, close preferences, schedules, slots and guarded exit. The owner already has Minimize on Start, single-instance activation and a custom theme. | Verify actual foreground behavior, keyboard navigation, scaling and exit during busy transitions. |
| Valheim and addons | [Feature history](FEATURE-HISTORY.md) records stopped-server r2modman pairing, installed-package update selection, dependency order, pinned exclusions, configuration preservation and rollback. It also records mixed Steam/Xbox rosters and invitation timing from fresh PlayFab output. | Individual mod toggles and additional raid controls remain proposals. The 99 recognized profiles include variants and external plugins. Recognition establishes no multiplayer result. |
| Discord and Munin | The [Discord operations record](FEATURE-HISTORY.md#discord-operations-and-reporting) records 13 registered `/wgsm` subcommands, legacy text access, per-server authorization, separate lifecycle and gameplay cards, and `/munin players`, `/munin say` and `/munin tell` through Ravens. | Registration and local routing have evidence. End-to-end delivery, Xbox HUD display and the external bridge contract need separate verification. |

The [development record](DEVELOPMENT.md) distinguishes historical observations from 48 recorded checks using simulated controls and fixtures. The [current contract](Contract.cs) exposes selected members. The integration wraps six methods and replaces one tray handler. It cannot intercept every installer, scheduler, Discord or restore path.

## 1. Ranked work within the existing Changes project

These candidates use existing controls, settings and process references. Limit each implementation to the named surface in `Changes`. Keep the owner module, runtime, dependency set, resources and integration signatures fixed. The tests describe proposed fixture work.

| Rank | Change and implementation boundary | Acceptance test |
| --- | --- | --- |
| 1 | **Explain restart outcomes.** In the stop wrapper and schedule view, record the current attempt's time, stage and reason per server. Show ZIP discovery separately. Keep the current continue-on-error behavior visible. | Seed an old ZIP. Exercise disabled backup, unreadable option, failed stop, still-running or replaced process, thrown exception, false return and success. Show the right outcome for each, archive at most once and never label the old ZIP newly verified. |
| 2 | **Make partial capacity saves obvious.** Show the saved manager limit, detected mod limit and restart requirement after readback. Offer a fresh comparison before retry. | Change rows during confirmation, race a mod edit and fail the second write. Never change another row or overwrite the competing edit. Show both resulting values. Test synchronized limits 1, 64 and rejected 65. |
| 3 | **Improve the maintenance view.** Show loaded versus configured jobs, next local restart, backup eligibility and an unavailable destination. Use the existing scheduler registration. Keep directory enumeration off the UI thread and discard late results after selection changes. | Simulate a slow folder, missing override, daylight-saving change, stale scheduler and rapid A/B selections. Keep controls responsive. The older loop cannot erase the newer registration. No extra job runs. |
| 4 | **Add scoped readiness checks.** Use the selected server's known folders, backup destination, configuration and process reference. Label checks that need unavailable metadata. Offer guidance without changing permissions, services, network rules or files. | Simulate a missing directory, denied enumeration, low space and exited process. Show independent results, keep local controls available offline and avoid claiming write access from a read check. |
| 5 | **Polish existing desktop actions.** Add keyboard access and concise busy reasons to the tray and selected-server commands. Preserve the title, theme, activation behavior and exit confirmation. | Test hidden, inactive, active and minimized states, right-click, X, explicit Exit, two scale factors and repeated activation. A busy transition blocks Exit and a second activation creates no duplicate controls. |

The first three items address risks raised by [Shenniko 1.26.3](https://github.com/shenniko/WindowsGSM/releases/tag/1.26.3), [Raziel7893 v1.25.1.22](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.22) and [Timikana's recovery proposal](https://github.com/WindowsGSM/WindowsGSM/issues/223). Desktop references include [Raziel7893 v1.25.1.17](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.17) and [PR #151](https://github.com/WindowsGSM/WindowsGSM/pull/151). Existing LWC behavior takes precedence.

## 2. Ranked work requiring additional integration points

Design and test the rules independently with fixtures. Complete enforcement requires a reviewed contract for the relevant owner operations or the missing implementation source. A lock in a single window cannot protect paths that bypass it.

### 1. Coordinate lifecycle operations and surviving processes

[Shenniko 1.26.3](https://github.com/shenniko/WindowsGSM/releases/tag/1.26.3) describes 1.26.2 operation locking across desktop and Discord plus 1.26.3 emergency recovery. [Raziel7893 v1.25.2.2](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.2.2) addresses consoles reopened with servers still running. [Timikana v1.10.0-timikana](https://github.com/Timikana/WindowsGSM/releases/tag/v1.10.0-timikana) reports corrected reattachment status and mod-aware restarts.

- Give each server one operation owner across UI, tray, scheduler, updates, backup, restore, addons and bot actions. Record elapsed time, last error and cancellation. Show read-only status when console input cannot be recovered.
- **Pass when** three simultaneous restart requests during a dashboard refresh produce one stop and one launch. Another server remains usable. Reopen with a surviving process and with a reused PID. Require matching executable, creation time and instance before any control. A confirmed emergency stop cancels pending relaunch and targets only the verified child.

### 2. Prove backup recovery before adding automated updates

[Raziel7893 v1.25.1.12](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.12) and [PR #2](https://github.com/Raziel7893/WindowsGSM/pull/2) describe multiple save locations and manifest restore. [Shenniko's v1.26.4 history](https://github.com/shenniko/WindowsGSM/blob/v1.26.4/ChangesFromBase.md) adds direct ZIP streaming, files, path relocation and retention. [PR #188](https://github.com/WindowsGSM/WindowsGSM/pull/188) proposes exclusions.

- Preview exact inclusions, exclusions, external save roots and required space. Verify a staged archive before counting it toward retention. Support old archives. Restore into isolation, validate the contents and preserve the current world if switching fails.
- **Pass when** two save roots, one configuration file and a deliberate external path round-trip correctly. Reject corrupt, incomplete, locked, escaping or wrong-instance entries. Simulate a full disk. Preserve earlier usable archives. Test opt-in backup-before-update separately from today's restart policy. A failed required backup blocks that update.

### 3. Make Steam branch selection durable

[Shenniko 1.26.3](https://github.com/shenniko/WindowsGSM/releases/tag/1.26.3) documents public and protected branches, retries and build tracking. [PR #181](https://github.com/WindowsGSM/WindowsGSM/pull/181) reports missing remote build output. [Valve](https://partner.steamgames.com/doc/sdk/uploading/distributing_gs) explains publisher-controlled anonymous access. The current Windows contract lacks install, remote-build and validation entry points.

- Start with a read-only preview using recorded metadata. Track App ID, content variant, requested branch, installed branch and validated build separately. Use the same selection for install, manual update, automatic update, retry and validation. Commit installed state only after artifact checks. Defer protected branches until a reviewed secret-handling path exists.
- **Pass when** switching branches with identical build IDs still checks the requested content. Missing branches, denied access, malformed credentials, truncated output, a hung installer or a zero exit with missing files must preserve the working installation. Never fall back silently to public. Keep credentials out of process diagnostics, configuration exports and logs. Preview bulk updates per server and report each failure independently.

### 4. Extend the existing mod workflow and game editors

[Timikana's release](https://github.com/Timikana/WindowsGSM/releases/tag/v1.10.0-timikana) and [PR #224](https://github.com/WindowsGSM/WindowsGSM/pull/224) describe file mods, Workshop, guided editors and a plugin generator. [Shenniko v1.26.4](https://github.com/shenniko/WindowsGSM/releases/tag/v1.26.4) adds repository search. The [version history](https://github.com/shenniko/WindowsGSM/blob/v1.26.4/ChangesFromBase.md) also covers typed settings, defaults, choices and Windrose+.

- Add a stopped-server change preview and dependency-aware enable switches to the existing approval flow. Keep r2modman downloads separate from installed state. Verify Workshop entitlement, item identity, load order and target game. Treat repository search as metadata only. Review origin, rights and compatibility before installing any executable plugin.
- **Pass when** pinned packages stay untouched, disabling a required dependency is blocked, new packages remain opt-in and a failed apply preserves prior configuration. Round-trip XML, INI and properties with comments, unknown keys, explicit false and zero. Test a legacy plugin without a schema and a two-file Project Zomboid edit with a concurrent change.

### 5. Harden Discord and verify Munin through Ravens

[Raziel7893 v1.25.2.1](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.2.1) fixes ignored admins. [v1.25.2.2](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.2.2) adds join-code suppression. [PR #217](https://github.com/WindowsGSM/WindowsGSM/pull/217) filters server listings, [#185](https://github.com/WindowsGSM/WindowsGSM/pull/185) discusses slash commands and [#225](https://github.com/WindowsGSM/WindowsGSM/pull/225) describes persistent action, settings and backup panels. [Raziel7893's feature notes](https://github.com/Raziel7893/WindowsGSM/blob/v1.25.2.2/ChangesFromBase.md) cover response capture, identity and address alerts.

- Recheck server permissions for suggestions, lists, commands and button clicks. Preserve separate Munin and gameplay identities, suppressed host addresses and fresh ready invitations. Any captured console response must belong to the requesting server and operation. Make join-code suppression apply to every outbound path. Rate-limit repeated crash notifications while retaining local events, following [v1.23.1.3](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.23.1.3).
- Keep the existing Ravens boundary. The available record establishes command behavior only. Obtain the actual transport, authentication, request, response and timeout specification before changing it. Limit messaging to the three named actions. Never relay arbitrary console input or downgrade private delivery to a broadcast.
- **Pass when** a synthetic permission matrix covers all 13 manager subcommands, stale buttons and invalid IDs. Two worlds with duplicate names must remain isolated. Simulate missing, duplicate and disconnected characters, stale PlayFab codes, a repeated interaction and an unavailable bridge. Verify one intended recipient for a private message. Record Steam and Xbox HUD checks separately when authorized.

### 6. Improve scheduling, queries and performance

| Evidence | Design and acceptance test |
| --- | --- |
| [Raziel7893 v1.23.2.0](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.23.2.0) and [v1.25.1.16](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.16) | Test warning, save and restart jobs with a fake clock. Execute each once. Select one validated console or RCON channel. Dispose on success, rejection and timeout. RCON testing in the release covered Minecraft only. Keep arbitrary OS execution outside the proposed scheduler. |
| [Raziel7893 PR #3](https://github.com/Raziel7893/WindowsGSM/pull/3) and [Timikana's tagged guide](https://github.com/Timikana/WindowsGSM/blob/v1.10.0-timikana/README.md) | Select A2S, EOS or an authenticated game-specific query by capability. Match the intended session and declared ports. Simulate stale, null, malformed, wrong-session and zero-player results. Preserve unknown counts and configured slots. Block empty-only maintenance on uncertain readings. |
| [Dreadarm PR #218](https://github.com/WindowsGSM/WindowsGSM/pull/218), [Shenniko PR #1](https://github.com/shenniko/WindowsGSM/pull/1) and [issue #223](https://github.com/WindowsGSM/WindowsGSM/issues/223) | Compare targeted process lookup, cached settings with invalidation, bounded CPU/RAM charts, searchable grids and slower hidden-window refresh. Compare matched 1, 10 and 50 simulated rows for 60 minutes. Record manager CPU, private bytes, handles, disk I/O, polling rate and 95th-percentile UI delay separately from child usage. Confirm bounded history and no polling after disposal. No speed or memory gain is established here. |
| [Timikana's dashboard and watchdog proposal](https://github.com/WindowsGSM/WindowsGSM/issues/223) | Use warnings first. Simulate a brief RAM spike, sustained pressure and repeated crashes. Apply a retry limit and cooldown, retain one redacted incident timeline and suppress further restarts after the limit. A manual stop must stay stopped. |

## 3. Regression cases for the original engine

These reports concern other builds. Reproduce a symptom with isolated fixtures before changing Windows behavior.

| Report | Test to retain |
| --- | --- |
| [Starting state V1.25.1.7](https://github.com/Raziel7893/WindowsGSM/releases/tag/V1.25.1.7), [CS2 stop v1.25.1.20](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.20), [Factorio #201](https://github.com/WindowsGSM/WindowsGSM/pull/201) | Exercise a headless process without a GUI message loop and a plugin without a stop handler. Bound startup time, report timeout and require process exit before restart. |
| [Source console v1.25.1.13](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.13), [Empyrion v1.25.1.15](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.15), [query race #58](https://github.com/WindowsGSM/WindowsGSM/pull/58), [Rust #180](https://github.com/WindowsGSM/WindowsGSM/pull/180) | Reopen a console during process exit, drop a pending query, verify a distinct Rust query port and exercise an existing Oxide install during update. No stale row or duplicate process. |
| [Shenniko v1.26.0](https://github.com/shenniko/WindowsGSM/releases/tag/v1.26.0) and [1.26.3](https://github.com/shenniko/WindowsGSM/releases/tag/1.26.3) | Check 7 Days to Die name validation, startup flags and isolated data roots. Match Java to the Minecraft version, including pinned Fabric and Forge installations. A timed-out installer must exit before retry. Test missing downloads, malformed configuration and missing server executables. |
| [Bedrock #145](https://github.com/WindowsGSM/WindowsGSM/pull/145) and [owner test history](FEATURE-HISTORY.md) | Repeat the historical temporary-install repair against archives with missing optional directories. Preserve worlds, behavior packs, resource packs, permissions and settings. Deployment of the earlier repair is unconfirmed. |
| [Offline startup v1.25.1.18](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.18) and [obsolete updater v1.25.1.19](https://github.com/Raziel7893/WindowsGSM/releases/tag/v1.25.1.19) | Deny external services. Local controls and logs must remain usable. Resolve bundled paths correctly from a different working directory. Never offer a different fork as an update. |

## 4. Platform decisions blocked by pinned inputs

| Priority | Public precedent | Required evidence before implementation |
| --- | --- | --- |
| P0 · Supported runtime | [Shenniko 1.26.3](https://github.com/shenniko/WindowsGSM/releases/tag/1.26.3) describes .NET 10 self-contained x64. [Timikana v1.10.0-timikana](https://github.com/Timikana/WindowsGSM/releases/tag/v1.10.0-timikana) requires .NET 10 Desktop. | The [current project](Changes.csproj) links against the compiled December owner module and pinned Windows Desktop runtime. A migration needs a separately approved, reproducible owner toolchain and compatible inputs. Verify loader, WPF, tray, plugins, dependency identities, resource preservation and offline packaging together. |
| P1 · Core and services | [PR #218](https://github.com/WindowsGSM/WindowsGSM/pull/218) separates lifecycle state, events and Discord from the main window. [Shenniko PR #1](https://github.com/shenniko/WindowsGSM/pull/1) consolidates HTTP calls and updates build tooling. | Inventory every caller before moving lifecycle ownership. Require one state transition and one event per request, bounded HTTP timeouts, cancellation and redacted failures. Test unavailable analytics, release checks, plugin metadata and game downloads independently. The current wrappers cannot replace those internal services. |
| P2 · UI and dependencies | [PR #224](https://github.com/WindowsGSM/WindowsGSM/pull/224) describes WPF-UI, Roslyn, firewall changes and arbitrary App IDs. [Timikana's release](https://github.com/Timikana/WindowsGSM/releases/tag/v1.10.0-timikana) adds localization. | Replacing MahApps, the compiler, charts, Discord libraries or firewall interop changes the verified dependency or resource set. Require compatibility evidence for old plugins, translation fallback, owner artwork, keyboard access and DPI scaling. An App ID alone cannot enable server controls. |
| P3 · Optional external services | [Timikana's tagged guide](https://github.com/Timikana/WindowsGSM/blob/v1.10.0-timikana/README.md) describes per-user DPAPI, multi-channel alerts, port advice, UPnP, API and browser roles. | Start with local port guidance. Keep external probes, firewall or router changes, new listeners and additional notification channels disabled pending separate approval. Test credential migration, wrong-user access, revocation, audit redaction, cross-server denial and offline fallback before any exposure. |

## Verification boundary

Use synthetic processes, fake clocks, disposable saves and stubbed services for the first pass. Record which checks ran and which still need an authorized interactive or multiplayer session. For a future candidate, reproduce the current release first, review the exact change set and use only the approved offline build. Retain the existing hash checks, 31 resource comparisons and verification of the other 471 bundle entries. Review the candidate hash separately. Deployment requires a separate owner decision.
