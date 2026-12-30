# Windows fork · Synthetic acceptance plan

A failed restart backup and a readable older ZIP can both be true. The display must preserve both facts.

These [Windows R&D](FORK-RD.md) cases are proposals. Use a fixed clock, fake process identities, stubbed operations and disposable files. Reset fixtures between variants. Record ordered calls, return values, displayed state and file changes. Keep the manager, games, Steam and network out of the test.

## Restart backup display

**Installed behavior.** [Server_BeginStop](Operations.cs) awaits an [eligible](ScrufboyRules.cs) restart backup and returns the original stop result. Restart may continue after backup failure. Ordinary Stop keeps its own handler. The schedule view shows the session result when available and finds the newest matching ZIP by modification time.

**Prototype.** Show the restart attempt, newest ZIP and last readable ZIP separately. Simulate [backup health reports](BACKUP-HEALTH.md) for display tests. The checker runs separately today. Readability proves neither archive provenance nor recoverability.

| Case | Arrange and act | Pass condition |
| --- | --- | --- |
| B1 · Old success | Seed A with a readable ZIP at 09:00. At 10:00 restart with Backup on Stop enabled. Simulate a clean stop and original process exit. Return false from backup, then repeat with an exception. | One backup call per run. Restore `Restarting` and return true. Show 10:00 failed, restart may continue, and 09:00 readable even with `healthy` (exit 0). Never report a fresh restore point. |
| B2 · Pending and complete | Repeat B1 with a pending backup. Refresh twice, then resolve true without changing the ZIP fixture. | The wrapper stays pending and calls backup once. After completion show success for the attempt only. Refresh cannot trigger another archive or launch. |
| B3 · Skips | Test separately with the option off or unreadable, a failed stop, a missing, live or replaced process, a state change during stop and ordinary Stop. | Zero additional backup calls. Preserve the original stop result, including false. Distinguish disabled, unreadable setting, unclean stop, unconfirmed exit and changed state. Ordinary Stop creates no restart attempt. |
| B4 · Fallback | Give A a newer corrupt ZIP and an older readable one in its configured backup location. Add a newer ZIP for B and a nested decoy. | Only A's two direct matches count. Show `fallback` (1), newest corrupt at rank 1 and last readable at rank 2. Leave both files unchanged. |
| B5 · Incomplete evidence | Supply no matches, eight failed checks with a ninth unchecked, then an inventory error. Clear the session history. | Distinguish `no_matches` and `no_readable` (both 2) from `error` (3). Show one unchecked in the bounded case. Never equate an inspection limit with corruption. An absent attempt or unavailable scan stays unknown. |
| B6 · Isolation | Delay A's scan, select B, finish B's scan, then release A. Repeat with a newer scan of A. | The view stays responsive. Only the selected server's current request may update it. Opening the view never starts backup, extraction, retention or restore. |

## Steam branch persistence

**Future requirements only.** The [Windows contract](Contract.cs) exposes no Steam installer, remote build, validation or distribution hooks. Use a decision model with a fake installer and stock manifests. Report these as model tests only.

Use one synthetic app and variant. Start A on `public` build 100. Request `beta` build 200. Keep requested branch, installed branch and verified build distinct. Reopen saved state after every operation.

| Case | Arrange and act | Pass condition |
| --- | --- | --- |
| S1 · Update | Stage beta, verify its files and record the installation. Advance beta to 201. Repeat separately for manual update, scheduled update and a transient failure followed by retry. | Every lookup, stage, retry and validation selects beta. Installed state advances only after verification. Reopening retains beta and the last verified build. |
| S2 · Equal builds | Give both branches build 100 with different stock markers. Switch A to beta. Reopen, damage its stock marker and request standalone validation twice. | Switch content despite equal IDs. Repair from verified beta only. A second validation leaves files and branch unchanged. |
| S3 · Failure | Remove beta, deny access, truncate metadata, time out the installer or return success with missing or wrong files. | Keep beta requested and public 100 installed. Never retry against public or overlap installers. Preserve working files and omit synthetic secrets from diagnostics. |
| S4 · Distribution | Preview verified beta 200 from A to a stopped B on beta 199, a public target with the same build number, a different variant and a running target. Recheck eligibility at apply time. | Only B receives verified stock files and records beta 200. Others report individual skips. Preserve each target's selection, saves, settings, mods and unrelated files. |
| S5 · Interrupted copy | Repeat S4 from beta 199 and change B's selection after preview. Separately lock a target file or corrupt a staged file before verification. | Reject stale approval or failed staging. Reopen B with prior files and beta 199 still installed. Preserve the latest operator selection. No failed target is marked current or automatically started. |
