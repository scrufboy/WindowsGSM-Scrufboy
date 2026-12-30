# Scrufboy core candidate · 30 December 2026

This is an offline review build of the owner's Windows manager. The installed application, approved release library, scheduled tasks and shortcuts still point to the prior release. The new library has no installer. The single-file application loads its embedded library.

## What changed

| Operator action | Candidate behavior | Test boundary |
| --- | --- | --- |
| Stop or restart repeatedly | Only one call per server can enter the existing stop handler at a time. A second call returns false. Another server has an independent reservation. The reservation is released in a finally block. | Three concurrent calls reached one stop and one backup in the fixture. The caller above the hook still owns relaunch. |
| Complete an existing restart | The original process must have exited. A disposed handle, mismatched owner or unclean stop cannot authorize the additional archive. The continuation checks metadata, process, request and state again before restoring Restarting. | Simulated replacement during an archive and an intervening request both prevent a stale state write. |
| Review a schedule | The latest restart outcome is independent of the newest backup. The background check reads up to four matching ZIP indexes. It flags an empty, locked or broken latest file and shows the nearest earlier readable index with data. A changed selection, scheduler or later review discards the prior result. | The outcome is session-only. The index check never extracts files or verifies payloads. The existing [archive check](../BACKUP-HEALTH.md) covers a separate integrity test. |
| Retry a partial Valheim slot save | Re-entering the saved limit triggers a fresh manager and Azumatt comparison. Changing just the installed mod requires explicit approval. The code rechecks selection, values and file contents, preserves unrelated settings and reads back both sources. | Temporary fixtures exercise drift, ambiguous settings, missing DLL, read-only data and boundaries. Effective player capacity still requires a game test. |

Ordinary Stop continues through the owner's existing handler. The restart hook retains the owner's policy of logging a backup failure and allowing the restart to continue. Node GSC leaves the instance stopped on a required backup failure. The two policies remain distinct.

## Reproduce the checks

Only the owner build can reproduce this candidate. The published [build reference](../../Build-Scrufboy.ps1.txt) has placeholders. The compiled inputs and machine configuration remain private.

```powershell
.\Build-Scrufboy.ps1 -Candidate
```

The script first runs the complete pinned release build, including package verification. The second build defines SCRUFBOY_UPGRADE only in separate intermediate and output directories. Its link step verifies the original members, dependencies and artwork before writing the library with its SHA-256 in its filename under `Changes/obj/Candidate`. PowerShell and the CLR preflight independently check that digest. The default build excludes these sources. Both builds use the same pinned December owner module.

| Evidence | Result |
| --- | --- |
| Approved release | 48 checks. The release and installed digests matched. The verifier confirmed the native resources and 471 other bundled files. |
| Candidate | 73 counted checks, including 13 ZIP selection checks, plus the capacity recovery fixture. 75 linked methods prepared. 70 new member references resolved. |
| Preserved | 950 original types, 3,852 methods, 6,394 fields, 31 byte-matched resources and the existing dependency set. |
| Candidate SHA-256 | `354DBC04DE5AC1609F4D77C7A1C22788A7F6F142F1AA5C84E70EA85BB2036883` |
| In-memory .NET 8 bundle SHA-256 | `BA1B1637CBCD56C4D0470EF29FA0801F7060405BC08BCEBCE0A5535EF7420AA8` |

## What remains

The [Discord branch discussion](https://discord.com/channels/590590698907107340/664847699765362718/1498446056432599111) refers to a different fork. The approved SDK is 8.0.428. The runtime, WPF runtime and desktop targeting pack in the owner toolchain are all 8.0.34. [Microsoft lists the support dates](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core) for .NET 8 and 10. Retargeting a changes library would leave the single-file host and its bundled runtime untouched.

The [.NET 10 check](DOTNET10.md) now links the upgraded changes to the owner module and exercises the result under CLR 10. Shipping a new app needs an approved rebuildable owner host or compatible owner inputs, desktop dependencies and a matching offline build and packaging toolchain. Retain the current checks, add a candidate-specific dependency and resource manifest, and verify WPF, tray activation, plugin loading, scheduler execution, controlled stop and restore before any deployment decision. The [research register](../FORK-RD.md) covers Steam channel promotion, process reattachment and performance tests that still require work.
