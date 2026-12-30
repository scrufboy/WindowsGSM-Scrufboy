using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using WindowsGSM.Functions;
using Microsoft.VisualBasic;
using NCrontab;

namespace WindowsGSM.Functions
{
    public partial class CrontabManager
    {
        // Read the jobs already parsed by the owner's scheduler. Do not open CSV command files.
        public async Task MainLoop()
        {
            var id = Server.ID;
            var owner = Window;
            owner.ScrufSchedule(id, this, crontabSchedules);
            try { await Prior_MainLoop(); }
            finally { owner.ScrufScheduleEnded(id, this); }
        }
    }
}
namespace WindowsGSM
{
    public partial class MainWindow
    {
        internal void ScrufSchedule(string id, CrontabManager manager, List<CrontabEntry> jobs)
        {
            if (scrufUi != null) scrufUi.Track(id, manager, jobs);
        }
        internal void ScrufScheduleEnded(string id, CrontabManager manager)
        {
            if (scrufUi != null) scrufUi.Untrack(id, manager);
        }
        public async Task<bool> Server_BeginStop(ServerTable server, Process p)
        {
#if SCRUFBOY_UPGRADE
            return await ScrufExclusiveStop(server, p);
#else
            var metadata = GetServerMetadata(server.ID);
            bool restart = metadata.ServerStatus == ServerStatus.Restarting;
            bool clean = await Prior_Server_BeginStop(server, p);
            // Ordinary Stop already owns FinishStopWithBackup. Do not run it twice.
            if (!restart || metadata.ServerStatus != ServerStatus.Restarting) return clean;
            bool enabled;
            try { enabled = ReadBackupOnStop(server); }
            catch (Exception)
            {
                Log(server.ID, "[WARNING] Restart continuing. Backup on Stop setting could not be read.");
                return clean;
            }
            if (!ScrufboyRules.BackupDuringRestart(clean, restart, enabled))
            {
                if (!clean && enabled) Log(server.ID, "[WARNING] Backup skipped. Restart did not report a clean stop.");
                return clean;
            }
            if (p == null || !p.HasExited || (metadata.Process != null && metadata.Process != p))
            {
                Log(server.ID, "[WARNING] Backup skipped. Could not confirm the original process exited.");
                return clean;
            }
            // The December 1 engine accepts Stopped and sets Backuping before the first await.
            // Return control to the same restart only when the archive operation finishes.
            bool ok = false;
            try
            {
                metadata.ServerStatus = ServerStatus.Stopped;
                ok = await GameServer_Backup(server, " | Backup on Stop | Restart");
            }
            catch (Exception e)
            {
                Log(server.ID, "[ERROR] Restart backup did not complete (" + e.GetType().Name + ").");
            }
            finally
            {
                metadata.ServerStatus = ServerStatus.Restarting;
                SetServerStatus(server, "Restarting");
                if (scrufUi != null) scrufUi.Last[server.ID] = (ok ? "Backup completed " : "Backup failed ") + DateTime.Now.ToString("g");
            }
            if (!ok) Log(server.ID, "[WARNING] Restart continuing without a new backup.");
            return clean;
#endif
        }

        private bool Refresh_EditConfig_Data(string serverId)
        {
            if (!Prior_Refresh_EditConfig_Data(serverId)) return false;
            var control = numericUpDown_EC_ServerMaxplayer;
            control.IsEnabled = true;
            control.IsReadOnly = false;
            control.Height = Math.Max(26, double.IsNaN(control.Height) ? 26 : control.Height);
            control.Minimum = 1;
            control.Maximum = 100000;
            control.ToolTip = "Configured slots. The game may enforce a different limit.";
            string saved = ServerConfig.GetSetting(serverId, "servermaxplayer");
            if (ScrufboyRules.IsSlotCount(saved)) control.Value = int.Parse(saved, CultureInfo.InvariantCulture);
            return true;
        }
        private void Button_EditConfig_Save_Click(object sender, RoutedEventArgs e)
        {
            var row = ServerGrid.SelectedItem as ServerTable;
            if (row == null || row.ID != textbox_EC_ServerID.Text)
            {
                MessageBox.Show(this, "The selected server changed. Reopen Edit Config on the intended server.", "LWC Game Server Manager");
                return;
            }
            string slots = numericUpDown_EC_ServerMaxplayer.Value?.ToString(CultureInfo.InvariantCulture);
            if (!ScrufboyRules.IsSlotCount(slots))
            {
                MessageBox.Show(this, "Enter a whole number from 1 to 100000.", "Configured slots");
                return;
            }
            try
            {
                string id = row.ID;
                string saved = ServerConfig.GetSetting(id,"servermaxplayer");
                if (!scrufUi.ConfirmChange(id,saved,slots,out var mod)) return;
#if SCRUFBOY_UPGRADE
                if (!ReferenceEquals(row,ServerGrid.SelectedItem) || id != textbox_EC_ServerID.Text ||
                    numericUpDown_EC_ServerMaxplayer.Value?.ToString(CultureInfo.InvariantCulture) != slots ||
                    ServerConfig.GetSetting(id,"servermaxplayer") != saved) return;
#endif
                Prior_Button_EditConfig_Save_Click(sender,e);
                scrufUi.ReadBack(id,slots,mod);
            }
            catch (Exception err)
            {
                MessageBox.Show(this, "Could not save the selected server (" + err.GetType().Name + ").", "LWC Game Server Manager");
            }
        }

        private sealed partial class ScrufboyUi : IValueConverter
        {
            internal readonly Dictionary<string,string> Last = new Dictionary<string,string>();
            private readonly Dictionary<string,CrontabManager> schedulers = new Dictionary<string,CrontabManager>();
            private readonly Dictionary<string,List<CrontabEntry>> schedules = new Dictionary<string,List<CrontabEntry>>();
            private readonly Dictionary<string,string> slots = new Dictionary<string,string>();
            internal void Track(string id, CrontabManager manager, List<CrontabEntry> jobs)
            {
                schedulers[id] = manager;
                schedules[id] = jobs;
            }
            internal void Untrack(string id,CrontabManager manager)
            {
                if (schedulers.TryGetValue(id,out var active) && active == manager)
                {
                    schedulers.Remove(id);
                    schedules.Remove(id);
                }
            }
            private void AttachServerControls()
            {
                foreach (var column in window.ServerGrid.Columns)
                {
                    if (column is not DataGridBoundColumn bound || bound.Binding is not Binding original ||
                        original.Path?.Path != "Maxplayers") continue;
                    bound.Binding = new Binding(".") { Converter = this, Mode = BindingMode.OneWay };
                    bound.Header = "Online / slots";
                    break;
                }
                if (window.switch_backuponstart?.Parent is Grid panel)
                {
                    var schedule = new Button { Content = "Scheduled backups", ToolTip = "View the selected server's cron jobs, next restart and last archive",
                        Width = 154, Height = 26, Margin = new Thickness(154,155,0,0),
                        HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top };
                    schedule.Click += ScheduleButton;
                    panel.Children.Add(schedule);
                }
            }
            public object Convert(object value, Type target, object parameter, CultureInfo culture)
            {
                if (value is not ServerTable row || string.IsNullOrEmpty(row.ID)) return "—/—";
                if (!slots.TryGetValue(row.ID,out var count))
                {
                    try { slots[row.ID] = count = ServerConfig.GetSetting(row.ID,"servermaxplayer"); }
                    catch (Exception) { count = ""; }
                }
                return ScrufboyRules.Players(row.Status,row.Maxplayers,count);
            }
            public object ConvertBack(object value, Type target, object parameter, CultureInfo culture) => Binding.DoNothing;
            private ServerTable Selected()
            {
                window.ScrufRestore();
                var row = window.ServerGrid.SelectedItem as ServerTable;
                if (row == null) MessageBox.Show(window,"Select a server first.","LWC Game Server Manager");
                return row;
            }
            internal bool ConfirmChange(string id,string saved,string expected,out ScrufboyCapacity mod)
            {
#if SCRUFBOY_UPGRADE
                return ConfirmCapacity(id,saved,expected,out mod);
#else
                mod=null;
                if (saved==expected) return true;
                try { mod=ScrufboyCapacity.Prepare(ServerPath.GetServersServerFiles(id),expected); }
                catch (Exception err)
                {
                    MessageBox.Show(window,"Check the installed MaxPlayerCount settings before saving. " + err.Message, "Scrufboy | Server #" + id);
                    return false;
                }
                if (mod==null) return true;
                var prompt="Update both the manager and Azumatt MaxPlayerCount for server #" + id +
                    " from " + mod.Previous + " to " + expected + "?\nRestart the game server to apply the mod change. Crossplay may have a separate limit.";
                return MessageBox.Show(window,prompt,"Scrufboy | Configured slots",MessageBoxButton.OKCancel,MessageBoxImage.Question)==MessageBoxResult.OK &&
                    window.ServerGrid.SelectedItem is ServerTable current && current.ID==id &&
                    ServerConfig.GetSetting(id,"servermaxplayer")==saved;
#endif
            }
            internal void ReadBack(string id,string expected,ScrufboyCapacity mod)
            {
#if SCRUFBOY_UPGRADE
                ReadCapacity(id,expected,mod);
#else
                slots.Remove(id);
                string actual = ServerConfig.GetSetting(id,"servermaxplayer");
                if (actual != expected) MessageBox.Show(window, "The configured slot count did not save for server #" + id + ".", "LWC Game Server Manager");
                else
                {
                    slots[id]=actual;
                    if (mod!=null)
                    {
                        try { mod.Commit(); }
                        catch(Exception error)
                        {
                            MessageBox.Show(window,"The manager saved " + actual + " slots. The mod setting could not be verified. " +
                                error.Message,"Check MaxPlayerCount for server #" + id);
                        }
                    }
                }
                window.ServerGrid.Items.Refresh();
#endif
            }
            private void SlotClick(object sender, EventArgs e) => window.Dispatcher.BeginInvoke(new Action(EditSlots));
            private void EditSlots()
            {
                var row = Selected();
                if (row == null) return;
                string id = row.ID;
                try
                {
                    string saved = ServerConfig.GetSetting(id,"servermaxplayer");
                    string reported = row.Status == "Started" ? ScrufboyRules.ReportedCapacity(row.Maxplayers) : "";
                    string prompt = "Server #" + id + " configured slots. When Azumatt MaxPlayerCount is installed, you can confirm the mod change before saving.";
                    if (reported != "") prompt += Environment.NewLine + "The game reports " + reported + " slots.";
                    string answer = Interaction.InputBox(prompt, "LWC Game Server Manager",saved).Trim();
#if SCRUFBOY_UPGRADE
                    if (answer == "") return;
#else
                    if (answer == "" || answer == saved) return;
#endif
                    if (!ScrufboyRules.IsSlotCount(answer)) { MessageBox.Show(window,"Use a whole number from 1 to 100000."); return; }
                    if (window.ServerGrid.SelectedItem is not ServerTable current || current.ID != id ||
                        ServerConfig.GetSetting(id,"servermaxplayer") != saved)
                    { MessageBox.Show(window,"The selection or saved capacity changed. Reopen the editor."); return; }
                    string normalized = int.Parse(answer, CultureInfo.InvariantCulture).ToString(CultureInfo.InvariantCulture);
                    if (!ConfirmChange(id,saved,normalized,out var mod)) return;
#if SCRUFBOY_UPGRADE
                    if (!ReferenceEquals(row,window.ServerGrid.SelectedItem) || ServerConfig.GetSetting(id,"servermaxplayer") != saved) return;
                    if (normalized != saved) ServerConfig.SetSetting(id,"servermaxplayer",normalized);
                    else if (mod == null) return;
#else
                    ServerConfig.SetSetting(id,"servermaxplayer",normalized);
#endif
                    ReadBack(id,normalized,mod);
                }
                catch (Exception err) { MessageBox.Show(window, "Unable to save slots (" + err.GetType().Name + ")."); }
            }
            private void ScheduleClick(object sender, EventArgs e) => window.Dispatcher.BeginInvoke(new Action(ShowSchedule));
            private void ScheduleButton(object sender, RoutedEventArgs e) => ShowSchedule();
#if SCRUFBOY_UPGRADE
            private async void ShowSchedule()
            {
                var row = Selected();
                if (row == null) return;
                string id = row.ID;
                object ticket = pendingSchedule = new object();
                schedulers.TryGetValue(id,out var source);
                string latest;
                try
                {
                    latest = await Task.Run(() => ArchiveSummary(id));
                }
                catch (Exception e) { latest = "Archive information unavailable (" + e.GetType().Name + ")."; }
                if (window.Dispatcher.HasShutdownStarted || pendingSchedule != ticket || row.ID != id ||
                    !ReferenceEquals(row,window.ServerGrid.SelectedItem)) return;
                schedulers.TryGetValue(id,out var currentSource);
                if (!ReferenceEquals(source,currentSource)) return;
#else
            private void ShowSchedule()
            {
                var row = Selected();
                if (row == null) return;
#endif
                var info = window.GetServerMetadata(row.ID);
                var now = DateTime.Now;
                var message = new StringBuilder();
                try
                {
                    bool backup = ReadBackupOnStop(row);
                    message.AppendLine("Backup on Stop " + (backup ? "ON" : "OFF"));
                    message.AppendLine("Restart Crontab " + (info.RestartCrontab ? "ON" : "OFF"));
                    var setting = info.CrontabFormat;
                    if (!string.IsNullOrWhiteSpace(setting) && CrontabSchedule.TryParse(setting) != null)
                        message.AppendLine("Restart setting    " + setting);
                    DateTime? next = null;
                    if (schedules.TryGetValue(row.ID,out var jobs) && jobs != null)
                    {
                        message.AppendLine().AppendLine("Loaded jobs in local time");
                        foreach (var job in jobs)
                        {
                            if (job.Expression == null) continue;
                            var at = job.Expression.GetNextOccurrence(now);
                            message.AppendLine(job.Type.ToString() + "    " + job.Expression.ToString() +
                                (info.RestartCrontab ? "    " + at.ToString("ddd, MMM d HH:mm") : ""));
                            if (job.Type == CrontabType.Restart && (!next.HasValue || at < next.Value)) next = at;
                        }
                    }
                    else message.AppendLine("The scheduler is not active.");
                    message.AppendLine();
                    if (backup && info.RestartCrontab && next.HasValue)
                        message.AppendLine("Next backup after the clean stop at " + next.Value.ToString("ddd, MMM d HH:mm") + " and before restart.");
                    else message.AppendLine("No backup is scheduled with a restart.");
#if SCRUFBOY_UPGRADE
                    string attempt = LastAttempt(id);
                    if (attempt != null) message.AppendLine("Latest restart attempt    " + attempt);
                    message.AppendLine(latest);
#else
                    if (Last.TryGetValue(row.ID,out var last)) message.AppendLine(last);
                    DescribeLatest(row.ID,message);
#endif
                }
                catch (Exception e) { message.AppendLine("Schedule or backup folder unavailable (" + e.GetType().Name + ")."); }
                MessageBox.Show(window,message.ToString(),"LWC scheduled backups | Server #" + row.ID);
            }
            private static void DescribeLatest(string id,StringBuilder message)
            {
                string path = ServerPath.GetBackups(id);
                string config = ServerPath.GetServersConfigs(id,"BackupConfig.cfg");
                if (File.Exists(config))
                {
                    foreach(var line in File.ReadLines(config))
                    {
                        string entry = line.Trim();
                        if (!entry.StartsWith("backuplocation=",StringComparison.OrdinalIgnoreCase)) continue;
                        string value = entry.Substring(entry.IndexOf('=')+1).Trim().Trim('"');
                        if (!string.IsNullOrWhiteSpace(value)) path = Environment.ExpandEnvironmentVariables(value);
                    }
                }
                FileInfo last = null;
#if SCRUFBOY_UPGRADE
                var directory = new DirectoryInfo(path);
                try
                {
                    foreach (var file in directory.EnumerateFiles("WGSM-Backup-Server-"+id+"-*.zip"))
                        if (file.Length > 0 && (last == null || file.LastWriteTimeUtc > last.LastWriteTimeUtc)) last = file;
                }
                catch (DirectoryNotFoundException) { message.AppendLine("Backup folder does not exist."); return; }
#else
                var directory = new DirectoryInfo(path);
                if (directory.Exists)
                    foreach (var file in directory.EnumerateFiles("WGSM-Backup-Server-"+id+"-*.zip"))
                        if (last == null || file.LastWriteTimeUtc > last.LastWriteTimeUtc) last = file;
#endif
#if SCRUFBOY_UPGRADE
                message.AppendLine(last == null ? "No nonempty backup ZIP found." : "Latest file (contents unchecked)    " + last.Name + "    " + last.LastWriteTime.ToString("g"));
#else
                message.AppendLine(last == null ? "No backup ZIP found." : "Latest ZIP    " + last.Name + "    " + last.LastWriteTime.ToString("g"));
#endif
            }
        }
    }
}
