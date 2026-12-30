using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Text;
using System.Threading.Tasks;
using WindowsGSM.Functions;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        private sealed partial class ScrufboyUi
        {
            private object pendingSchedule;
            private readonly HashSet<string> stopping = new HashSet<string>();
            internal bool ClaimStop(string id)
            {
                lock (stopping) return stopping.Add(id);
            }
            internal void ReleaseStop(string id)
            {
                lock (stopping) stopping.Remove(id);
            }
            private readonly Dictionary<string,object> attempts = new Dictionary<string,object>();
            internal object StartAttempt(string id, bool restart)
            {
                lock (attempts)
                {
                    var key = new object();
                    attempts[id] = key;
                    if (restart) Last[id] = "Waiting for clean stop " + DateTime.Now.ToString("g");
                    return key;
                }
            }
            internal bool CurrentAttempt(string id, object key)
            {
                lock (attempts) return attempts.TryGetValue(id,out var current) && key == current;
            }
            internal void ReportAttempt(string id, object key, string outcome)
            {
                lock (attempts)
                    if (CurrentAttempt(id,key)) Last[id] = outcome + " " + DateTime.Now.ToString("g");
            }
            internal string LastAttempt(string id)
            {
                lock (attempts) return Last.TryGetValue(id,out var text) ? text : null;
            }
            private static string ArchiveSummary(string id)
            {
                var report = new StringBuilder();
                DescribeLatest(id,report);
                return report.ToString().TrimEnd();
            }
        }

        private static bool ScrufConfirmedExit(Process original)
        {
            try { return original != null && original.HasExited; }
            catch (InvalidOperationException) { return false; }
            catch (System.ComponentModel.Win32Exception) { return false; }
            catch (NotSupportedException) { return false; }
        }

        // One stop/backup handoff per instance. Never let two callers reach the
        // owner stop handler at once, or give both permission to relaunch.
        private async Task<bool> ScrufExclusiveStop(ServerTable server, Process original)
        {
            string id = server.ID;
            var ui = scrufUi;
            if (ui != null && !ui.ClaimStop(id))
            {
                Log(id,"[WARNING] Stop already in progress for this server.");
                return false;
            }
            try { return await ScrufStopAndArchive(server,original); }
            finally { ui?.ReleaseStop(id); }
        }

        private async Task<bool> ScrufStopAndArchive(ServerTable server, Process original)
        {
            string id = server.ID;
            var data = GetServerMetadata(id);
            bool restart = data.ServerStatus == ServerStatus.Restarting;
            bool matches = data.Process == null || data.Process == original;
            var ui = scrufUi;
            object key = ui?.StartAttempt(id,restart);
            bool clean;
            try { clean = await Prior_Server_BeginStop(server,original); }
            catch
            {
                if (restart) ui?.ReportAttempt(id,key,"Stop failed before backup");
                throw;
            }
            // The owner's ordinary stop runs its own backup handler.
            if (!restart) return clean;
            if (id != server.ID || !ReferenceEquals(data,GetServerMetadata(id)) ||
                data.ServerStatus != ServerStatus.Restarting || ui != scrufUi ||
                (ui != null && !ui.CurrentAttempt(id,key)))
            {
                ui?.ReportAttempt(id,key,"Skipped after restart changed");
                return clean;
            }
            bool enabled;
            try { enabled = ReadBackupOnStop(server); }
            catch (Exception)
            {
                ui?.ReportAttempt(id,key,"Skipped because the backup setting was unreadable");
                Log(id,"[WARNING] Restart continuing. Backup on Stop setting could not be read.");
                return clean;
            }
            if (!ScrufboyRules.BackupDuringRestart(clean,restart,enabled))
            {
                ui?.ReportAttempt(id,key,clean ? "Backup disabled" : "Skipped after unclean stop");
                if (!clean && enabled) Log(id,"[WARNING] Backup skipped. Restart did not report a clean stop.");
                return clean;
            }
            if (!matches || (data.Process != null && data.Process != original) || !ScrufConfirmedExit(original))
            {
                ui?.ReportAttempt(id,key,"Skipped because original exit was unconfirmed");
                Log(id,"[WARNING] Backup skipped. Could not confirm the original process exited.");
                return clean;
            }

            ui?.ReportAttempt(id,key,"Backup running");
            bool ok = false;
            try
            {
                data.ServerStatus = ServerStatus.Stopped;
                ok = await GameServer_Backup(server, " | Backup on Stop | Restart");
            }
            catch (Exception error)
            {
                Log(id,"[ERROR] Restart backup did not complete (" + error.GetType().Name + ").");
            }
            finally
            {
                // Never turn a replacement server, newer operation or detached row back into Restarting.
                bool same = id == server.ID && ReferenceEquals(data,GetServerMetadata(id)) &&
                    (data.Process == null || data.Process == original) && ui == scrufUi &&
                    (ui == null || ui.CurrentAttempt(id,key)) &&
                    data.ServerStatus is ServerStatus.Stopped or ServerStatus.Backuping or ServerStatus.Backuped;
                ui?.ReportAttempt(id,key,(ok ? "Backup completed" : "Backup failed") +
                    (same ? "" : " (restart changed)"));
                if (same)
                {
                    data.ServerStatus = ServerStatus.Restarting;
                    SetServerStatus(server,"Restarting");
                    if (!ok) Log(id,"[WARNING] Restart continuing without a new backup.");
                }
            }
            return clean;
        }
    }
}
