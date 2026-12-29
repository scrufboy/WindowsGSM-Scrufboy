// Compile-time contract for the December 1 Scrufboy module. No stub is shipped.
// All member signatures used by the changes must match the verified release.
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using WindowsGSM.Functions;
using MahApps.Metro.Controls;
using NCrontab;
namespace WindowsGSM
{
    public partial class MainWindow : MetroWindow
    {
        public enum ServerStatus { Started, Starting, Stopped, Stopping, Restarted, Restarting, Updated, Updating, Backuped, Backuping }
        public class ServerMetadata
        {
            public ServerStatus ServerStatus;
            public bool RestartCrontab;
            public string CrontabFormat;
            public Process Process;
        }
        private System.Windows.Forms.NotifyIcon notifyIcon;
        private bool exitConfirmed, exitInProgress;
        internal ToggleSwitch MahAppSwitch_MinimizeOnStart;
        internal NumericUpDown numericUpDown_EC_ServerMaxplayer;
        internal TextBox textbox_EC_ServerID;
        internal DataGrid ServerGrid;
        internal Button button_restartcrontabedit;
        internal ToggleSwitch switch_backuponstart;
        private ToggleSwitch _backupOnStopSwitch;
        public ServerMetadata GetServerMetadata(object id) => throw new NotImplementedException();
        public ServerTable GetServerTableById(string id) => throw new NotImplementedException();
        private static bool ReadBackupOnStop(ServerTable server) => throw new NotImplementedException();
        public void Log(string id, string text, bool debug=false) => throw new NotImplementedException();
        public void SetServerStatus(ServerTable row, string status, string pid=null) => throw new NotImplementedException();
        private Task<bool> GameServer_Backup(ServerTable row, string notes) => throw new NotImplementedException();
        private void Prior_InitializeBackupOnStop() => throw new NotImplementedException();
        private void Prior_OnClosing(CancelEventArgs e) => throw new NotImplementedException();
        private Task<bool> Prior_Server_BeginStop(ServerTable row, Process process) => throw new NotImplementedException();
        private void Prior_Button_EditConfig_Save_Click(object sender, RoutedEventArgs e) => throw new NotImplementedException();
        private bool Prior_Refresh_EditConfig_Data(string id) => throw new NotImplementedException();
    }
}
namespace WindowsGSM.Functions
{
    public class ServerTable
    {
        public string ID => throw new NotImplementedException();
        public string Status => throw new NotImplementedException();
        public string Maxplayers => throw new NotImplementedException();
    }
    public class ServerConfig
    {
        public static string GetSetting(string id, string name) => throw new NotImplementedException();
        public static void SetSetting(string id, string name, string value) => throw new NotImplementedException();
    }
    public class ServerPath
    {
        public static string GetServersConfigs(string id, string path1="", string path2="") => throw new NotImplementedException();
        public static string GetServersServerFiles(string id, string a="", string b="", string c="") => throw new NotImplementedException();
        public static string GetBackups(string id) => throw new NotImplementedException();
    }
    public enum CrontabType { None=0, Restart=1 }
    public struct CrontabEntry { public CrontabSchedule Expression; public CrontabType Type; }
    public partial class CrontabManager
    {
        private MainWindow Window => throw new NotImplementedException();
        private ServerTable Server => throw new NotImplementedException();
        private Process Process => throw new NotImplementedException();
        private List<CrontabEntry> crontabSchedules;
        private Task Prior_MainLoop() => throw new NotImplementedException();
    }
}
