# Offline readiness check

Use [readiness.py](readiness.py) to inspect known locations for one selected WindowsGSM server before maintenance. Keep [backup_health.py](backup_health.py) beside it for the shared local-path and owner checkout checks. Both use Python 3.11 or later and the standard library.

## Example

In PowerShell, assign the selected server’s absolute local paths to the variables below. Replace the sample server number. The number labels the report. The utility never discovers an installation or reads server settings to resolve paths.

```powershell
python -B .\Changes\readiness.py --server 3 --game-directory "$GameDirectory" --save-directory "$SaveDirectory" --backup-directory "$BackupDirectory" --config-file "$ConfigFile" --minimum-free-mib 2048
```

Only `--server` and `--game-directory` are required. Repeat each save, backup or configuration option up to four times. Arrays follow argument order within each category. Missing categories appear as `null`. The default free-space threshold is 1,024 MiB per location. Choose a threshold that accounts for the expected archive and staging space.

For an existing Windows process, optionally supply `--pid`, `--created-filetime` and `--executable`. Use an independently recorded process ID, creation time as a decimal Windows FILETIME value and absolute executable path. The checker opens a query handle for that PID only, performs a zero-timeout wait and closes the handle. A matching reference cannot prove instance ownership. A PID alone reports `running_unverified` if the process is active.

## Interpret the JSON report

| Exit | Status | Operator guidance |
| --- | --- | --- |
| 0 | `checked` | Supplied checks passed, including the process reference. Confirm instance ownership and backup recoverability separately. |
| 1 | `attention` | Review the individual findings below. Other checks still run when one location is unavailable. |
| 2 | `partial` | One or more categories are absent or a process reference could not be confirmed. This can be expected for a stopped server. |
| 3 | `error` | Check argument syntax and the owner checkout identity. |

- **Listing.** Each directory probe requests at most one entry. An empty game directory warrants review. Empty save and backup directories can be valid. For a missing, denied or unsafe location, confirm the selected folder and account. Links, reparse points and Windows network paths are rejected.
- **Space.** Compare `free_mib` with the threshold. Repeated locations on one volume share space. Do not add their figures together. Quotas, write permission and the actual size of the next archive remain untested.
- **Configuration.** `present` means a nonempty regular file. No contents are opened or validated. Check an empty or missing configuration against the intended instance.
- **Process.** Treat `mismatch`, `not_found`, `exited` and `denied` as reasons to recheck the saved reference. Do not use this report alone to stop or restart a process.

The report omits filenames, paths, PIDs and executable details. The utility never changes files, permissions, services or network rules. It cannot establish readiness for a live restart. Use the [backup health check](BACKUP-HEALTH.md) separately to test archive readability.

Run `python -B .\Changes\test_readiness.py -v` for temporary fixtures under `Changes/obj`. The Windows API smoke test queries only the test interpreter itself.
