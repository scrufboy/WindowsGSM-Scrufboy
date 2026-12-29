# LWC Game Server Manager | Feature history

This record brings together the earlier Windows development logs and the [verified Scrufboy change set](DEVELOPMENT.md). The older manager survives as a pinned, compiled input. Earlier installation and test reports document the features below. Only the changes in the linked source record can be traced line by line in this release. Live services, host-specific settings, art and game files stay with their owners.

## Valheim administration

- **Manage Addons** connects a stopped Valheim instance to an r2modman profile. Profiles can be paired with different servers. r2modman downloads packages and the manager applies the selected packages to the server. A change in the download profile alone leaves the server untouched.
- **Apply All Updates** preselects updates to existing packages. New packages need an explicit selection. **Apply Approved** respects dependencies, keeps existing configuration and excludes pinned LWC packages from the batch. Earlier tests covered dependency order, configuration preservation and rollback after an induced failure.
- **Steam and Xbox roster tracking** handles a mixed crossplay session. A recorded session returned two players while both were present and an empty roster after both left. This fixed stale results in the manager's player query.
- **Crossplay readiness** reads the active PlayFab join code from fresh server output. The server can have a process and a provisional code before it is ready. Twenty authored invitation variants identify the realm and mark the active code with a key. A startup notice and a ready invitation were observed separately.
- The operational setup preserved crossplay-compatible plugin support, used explicit save directories and kept per-world launch parameters independent. The server start parameter field also supports Valheim's own world modifiers. These are deployment choices and game features.

## Discord operations and reporting

| Function | Work recorded | Verification in the original development logs |
| --- | --- | --- |
| Manager commands | Registered 13 `/wgsm` subcommands with server suggestions and console input fields where required. Retained the existing text-command workflow and per-server authorization. | Registration confirmed. Each command still needs a separate end-to-end test after installation. |
| In-game messages | Added `/munin players`, `/munin say` and `/munin tell` over the game-side Ravens bridge. Supported roster lookup, announcements and a private character target. Extended HUD display time to about eight seconds. | Local command and routing tests included missing and duplicate characters. Console display on Xbox was still a live test. |
| Lifecycle cards | Restored distinct notifications for startup, stop, crash, restart and successful update. Separated manager state from gameplay reporting. Omitted host addresses from the status payloads. | Local formatting and image selection verified. Full delivery through every transition remains unverified. |
| Sender identity | Resolved the sender override so manager events use the LWC badge and plain Munin name. Preserved the separate gameplay presentation. Fixed escaped line breaks in invitations. | Bot identity and local payload formatting checked. |
| Maintenance | Added Valheim backup success, backup failure and restore success cards. The in-progress label reads “Backing up”. The clean shutdown notice follows confirmed shutdown. | Local attachment selection and maintenance mapping verified. |
| Minecraft | Added four Minecraft lifecycle graphics and checked the event-to-image mappings. | Installed and reopened for verification. |

Ravens, Discord Connector, the in-game HUD bridge, gameplay events, raid commentary, dialogue generation and model hosting have their own components. The manager integrates with those systems. This source package does not contain the mods, a hosted bot, dialogue packs, or an AI runtime.

## Backups and scheduled operations

- Added an opt-in **Backup on Stop** control per server alongside Backup on Start. It uses the existing backup configuration after a clean stop.
- Repaired the stopped-server backup path shared by the desktop Backup button and the Discord backup command. Failed work leaves earlier archives intact and reports the error. Earlier local tests verified the repair and checked completed archives. Discord delivery requires its own test.
- The subsequent Scrufboy changes coordinate a clean restart with the existing backup and expose the current schedule, next restart and latest matching archive. They separate observed player counts from configured capacity, validate edits and coordinate a supported Valheim capacity mod. See [development and verification](DEVELOPMENT.md) for the exact scope, including what happens if a backup fails.

## Game library

The installation expanded by 42 plugins. The loader accepted 45 installed plugins in total. Its 55 included choices and 44 additional plugin choices yield **99 distinct profiles** after the duplicate Valheim entry is counted once. This count includes variants, such as different Minecraft server distributions. A loader check verifies recognition. It cannot prove that every vendor installer, network handshake, game save and graceful shutdown works.

## Windows experience

The earlier work renamed the application **LWC Game Server Manager**, added a dark teal title bar, a default-on Living World Core theme with a Settings toggle, dark panels, teal selections and gold accents. Metallic buttons distinguish Start, Stop, Restart and Kill. Disabled controls have a separate finish. The application identity includes a transparent 418 × 418 splash, multi-resolution icons from 16 through 256 pixels and coordinated shortcut, title bar and notification-area branding.

The approved branch preserves the existing resources and adds single-instance activation, tray visibility preferences and access to operational controls. The local installation uses an interactive logon task and a single executable. Machine-specific startup automation stays outside the source package.

## Work with limited evidence

- A Bedrock update repair was tested on a temporary installation. It validated the download and preserved the world, behavior packs, resource packs, settings and permissions, along with a previous installation for recovery. The available development record does not establish deployment of that repair into the approved binary.
- Per-mod enable switches and additional raid controls were proposed. There is no completion evidence for those proposals here.
- Runtime upgrades, protected Steam branches and installer changes from other forks require independent integration and validation. The approved build remains pinned to its verified .NET 8 inputs. The separate Node.js manager has its own compatibility matrix.

This history describes the work that the available records support. It does not recreate the missing historical source or certify every earlier integration against current third-party services.
