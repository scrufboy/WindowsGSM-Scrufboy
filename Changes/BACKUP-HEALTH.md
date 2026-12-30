# WindowsGSM backup health

The Windows schedule view shows the most recent matching ZIP. This separate read-only tool checks whether the newest archive can be read and, if necessary, looks for an older readable candidate. It never extracts files, contacts a service, launches the manager, changes a backup or attempts a restore.

## Run the check

Use Python 3.11 or later with the standard library. Close any writer to the archives first. In PowerShell, supply an absolute local backup directory in `$BackupDirectory` and replace the sample server number with the intended positive ID.

```powershell
python -B .\Changes\backup_health.py --directory "$BackupDirectory" --server 3
```

Repeat `--directory` for up to four distinct local folders. The tool considers direct children matching `WGSM-Backup-Server-3-*.zip` for this example. It ranks candidates across the folders by newest modification time, then directory argument order and filename for ties. It stops at the first readable candidate.

| Exit | JSON status | Meaning |
| --- | --- | --- |
| 0 | `healthy` | The newest candidate passed. |
| 1 | `fallback` | The newest failed a check. An older candidate passed. |
| 2 | `no_matches` or `no_readable` | No matching archives or no passing candidate within the inspection bounds. |
| 3 | `error` | Check the arguments, local directory, inventory limits or owner identity. |

Each non-error JSON report includes a numeric `server` ID. The [restart report](FORK-TEST-PLAN.md#review-a-backup-attempt) uses it to reject mismatched or untagged archive evidence. Regenerate reports prepared before this field was added.

The report includes `matched`, `unchecked`, `checked`, `newest` and `last_readable`. Each checked entry has a one-based `rank`, one-based directory argument `source`, modification time `mtime_ns` in Unix nanoseconds and a status. A readable entry includes file count and uncompressed byte count. No filenames, paths, archive contents or exception details appear. Error reports contain only a status and reason.

A failed entry can be `unsafe`, `corrupt`, `unsupported`, `unreadable`, `changed`, `empty` or `limit`. A limit or unsupported format calls for separate review. Do not discard an archive based on this report.

## Safety and limits

- Use trusted offline folders on a local filesystem. The checker rejects linked paths, reparse points, hard-linked archives, Windows remote drives and network-style paths. It checks file identity and modification metadata around each read. It cannot lock out concurrent writers.
- The checker supports ordinary single-disk ZIPs with stored or Deflate entries. It checks member paths, case-insensitive collisions, file and directory conflicts, declared lengths, stream endings and CRC-32. It rejects encrypted and ZIP64 layouts, backslash member paths and ambiguous link or alternate-name metadata.
- A scan visits at most 10,000 directory entries, checks at most eight archives and uses a shared 45-second processing budget checked between operations. A blocking filesystem call can take longer.
- Per archive, limits are 2 GiB on disk, 2 GiB per member, 4 GiB expanded, 200-fold expansion per member, 12,000 entries, 60,000 path components and 8 MiB of central directory data. Reads use 256 KiB payload blocks and a 6 GiB shared compressed-plus-expanded payload budget.
- The original owner build tree also requires its approved branch and pinned owner module and release library. The public text snapshot has no such local build inputs.

Passing checks establish readability at inspection time. A ZIP can still contain the wrong world, omit required save paths or fail to load in the game. Validate recovery separately in an isolated environment.

## Synthetic tests

Run `python -B .\Changes\test_backup_health.py -v`. Tests use temporary fixtures under `Changes/obj` and never inspect a deployed server or backup directory.
