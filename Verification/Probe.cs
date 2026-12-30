// Test double for the seven Scrufboy entry points. No production application assembly or settings are loaded.
using System;
using System.ComponentModel;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Threading;
using WindowsGSM.Functions;
using MahApps.Metro.Controls;
using Forms=System.Windows.Forms;
using NCrontab;
namespace MahApps.Metro.Controls
{
    public class ToggleSwitch:Control
    {
        public object Header {get;set;}
        public bool IsOn {get;set;}
        public event RoutedEventHandler Toggled { add {} remove {} }
    }
    public class NumericUpDown:Control
    {
        public bool IsReadOnly {get;set;} = true;
        public double Maximum {get;set;}
        public double Minimum {get;set;}
        public double? Value {get;set;}
    }
}
namespace WindowsGSM.Functions
{
    public class ServerTable
    {
        public string ID {get;set;}
        public string Status {get;set;}
        public string Maxplayers {get;set;}
    }
    public class ServerConfig
    {
        public static readonly Dictionary<string,string> Slots = new Dictionary<string,string>{{"1","21"},{"2","20"}};
        public static string GetSetting(string id,string key) => key=="servermaxplayer" ? Slots[id] : throw new Exception();
        public static void SetSetting(string id,string key,string value)
        {
            if (key!="servermaxplayer") throw new Exception("Unexpected write");
            Slots[id]=value;
        }
    }
    public class ServerPath
    {
        public static string GetServersConfigs(string id,string a="",string b="")=> throw new NotSupportedException();
        public static string GetServersServerFiles(string id, string a="",string b="",string c="")=>Path.Combine(AppContext.BaseDirectory,"fixture","empty",id);
        public static string GetBackups(string id)=> throw new NotSupportedException();
    }
    public enum CrontabType { None, Restart, Exec }
    public struct CrontabEntry { public CrontabSchedule Expression; public CrontabType Type; }
    public partial class CrontabManager
    {
        public MainWindow Window;
        public ServerTable Server;
        public List<CrontabEntry> crontabSchedules = new List<CrontabEntry>();
        public readonly TaskCompletionSource<bool> Done=new TaskCompletionSource<bool>();
        public Task Prior_MainLoop()=>Done.Task;
    }
}
namespace WindowsGSM
{
    public static class Probe
    {
        public static int Count;
        public static void Check(bool ok,string what)
        {
            if (!ok)throw new Exception("FAIL "+what);
            Console.WriteLine("PASS "+(++Count)+" "+what);
        }
        [STAThread]
        public static int Main()
        {
            try
            {
#if SCRUFBOY_RUNTIME10
                if(Environment.Version!=new Version(10,0,16) || !Environment.Is64BitProcess || typeof(Window).Assembly.GetName().Version?.Major!=10)
                    throw new Exception("Expected the isolated .NET 10.0.16 Windows Desktop runtime.");
                if (string.Equals(Path.GetFileName(Environment.ProcessPath), "Verification.exe", StringComparison.OrdinalIgnoreCase))
                {
                    // The process fixture below invokes its own host with --version.
                    // A self-contained apphost enters Main again, unlike the SDK muxer.
                    var command = Environment.GetCommandLineArgs();
                    if (command.Length == 2 && command[1] == "--version") return 0;
                    foreach (var component in new[] { typeof(object).Assembly, typeof(Window).Assembly, typeof(Forms.Control).Assembly })
                    {
                        if (component.GetName().Version?.Major != 10 ||
                            !string.Equals(Path.GetDirectoryName(component.Location),
                                Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory), StringComparison.OrdinalIgnoreCase))
                            throw new Exception("The fixture did not load its own Windows runtime.");
                    }
                    Console.WriteLine("Verified self-contained Core, WPF and Windows Forms.");
                }
                Console.WriteLine("Windows Desktop fixtures on .NET "+Environment.Version);
#endif
                using var helper=Process.Start(new ProcessStartInfo {FileName=Environment.ProcessPath,Arguments="--version",UseShellExecute=false,CreateNoWindow=true});
                if(helper==null || !helper.WaitForExit(7000) || helper.ExitCode!=0) throw new Exception("SDK process fixture failed");
                var test=new MainWindow();
                string fixture=Path.Combine(AppContext.BaseDirectory,"fixture",Guid.NewGuid().ToString("N"));
                string bep=Path.Combine(fixture,"BepInEx");
                string plugin=Path.Combine(bep,"plugins","Azumatt-MaxPlayerCount");
                Directory.CreateDirectory(plugin); Directory.CreateDirectory(Path.Combine(bep,"config"));
                string cfg=Path.Combine(bep,"config","Azumatt.MaxPlayerCount.cfg");
                const string sample="\uFEFF# test\r\n[1 - General]\r\nMaxPlayerCount = 20\r\nother = keep\r\n";
                File.WriteAllText(cfg,sample);
                Check(ScrufboyCapacity.Prepare(fixture,"24")==null,"inactive config ignored");
                File.WriteAllText(Path.Combine(plugin,"MaxPlayerCount.dll"),"fixture");
                var plan=ScrufboyCapacity.Prepare(fixture,"24");
                Check(plan.Previous=="20","installed mod detected");
                plan.Commit();
                Check(System.Text.Encoding.UTF8.GetString(File.ReadAllBytes(cfg))==sample.Replace("= 20","= 24"),"mod changed only requested digits");
                Check(ScrufboyCapacity.Prepare(fixture,"24")==null,"same value is a no-op");
                plan=ScrufboyCapacity.Prepare(fixture,"30");
                File.AppendAllText(cfg,"# concurrent change");
                bool blocked=false;
                try{plan.Commit();}catch(IOException){blocked=true;}
                Check(blocked && File.ReadAllText(cfg).Contains("= 24") && Directory.GetFiles(Path.GetDirectoryName(cfg),"*.pending").Length==0,"concurrent update protected");
                File.WriteAllText(cfg,sample+"MaxPlayerCount = 10\r\n");
                blocked=false;try{ScrufboyCapacity.Prepare(fixture,"24");}catch(InvalidDataException){blocked=true;}
                Check(blocked,"duplicate mod settings rejected");
                test.CheckUI();
                test.CheckRestarts(helper);
#if SCRUFBOY_UPGRADE
                MainWindow.CheckCapacityRecovery();
                test.CheckRestartOwnership(helper);
                test.VerifyArchiveHealth();
#endif
                Console.WriteLine("Passed "+Count+" checks.");
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
    public partial class MainWindow : Window
    {
        private readonly Forms.NotifyIcon notifyIcon=new Forms.NotifyIcon {Visible=false};
        private bool exitConfirmed=false,exitInProgress=false;
        internal ToggleSwitch MahAppSwitch_MinimizeOnStart=new ToggleSwitch();
        internal NumericUpDown numericUpDown_EC_ServerMaxplayer=new NumericUpDown();
        internal TextBox textbox_EC_ServerID=new TextBox();
        internal DataGrid ServerGrid=new DataGrid();
        internal ToggleSwitch switch_backuponstart=new ToggleSwitch();
        internal ToggleSwitch _backupOnStopSwitch=new ToggleSwitch();
        private bool visible,active; private int activated,exits,priorInit,originalEdits;
        public new bool IsActive=>active;
        public new bool IsVisible=>visible;
        public new void Show()=>visible=true;
        public new void Hide(){visible=false;active=false;}
        public new bool Activate(){activated++;return active=true;}
        public new void Close()=>OnClosing(new CancelEventArgs());
        public enum ServerStatus { Started, Starting, Stopped, Stopping, Restarted, Restarting, Updated, Updating, Backuped, Backuping }
        public class ServerMetadata { public ServerStatus ServerStatus; public bool RestartCrontab; public string CrontabFormat; public Process Process; }
        private readonly ServerMetadata meta=new ServerMetadata {RestartCrontab=true,CrontabFormat="0 6 * * *"};
        private readonly ServerTable stopped=new ServerTable{ID="1",Status="Stopped",Maxplayers="21"};
        private readonly ServerTable started=new ServerTable{ID="2",Status="Started",Maxplayers="3/10"};
        private readonly List<string> trace=new List<string>();
        private static bool backupOn=true;
        private bool clean=true,throwInBackup,failedBackup;
        public ServerMetadata GetServerMetadata(object id)=>meta;
        private static bool ReadBackupOnStop(ServerTable s)=>backupOn;
        public void Log(string id,string message,bool debug=false)=>trace.Add(message);
        public void SetServerStatus(ServerTable r,string status,string pid=null)=>trace.Add(status);
        private TaskCompletionSource<bool> finish;
        private async Task<bool> GameServer_Backup(ServerTable s,string notes)
        {
            if (meta.ServerStatus!=ServerStatus.Stopped)throw new Exception("Backup entry guard failed");
            trace.Add("backup"+notes);
            meta.ServerStatus=ServerStatus.Backuping;
            if (throwInBackup)throw new IOException();
            if(finish!=null)await finish.Task;
            meta.ServerStatus=ServerStatus.Stopped;
            trace.Add("archive done");
            return !failedBackup;
        }
        private Task<bool> Prior_Server_BeginStop(ServerTable r,Process p){trace.Add("stop");meta.Process=null;return Task.FromResult(clean);}
        private void Prior_OnClosing(CancelEventArgs e){e.Cancel=true;exits++;}
        private void Prior_InitializeBackupOnStop(){priorInit++;}
        private bool Prior_Refresh_EditConfig_Data(string id){textbox_EC_ServerID.Text=id;return true;}
        private void Prior_Button_EditConfig_Save_Click(object sender,RoutedEventArgs e)
        {
            originalEdits++;
            ServerConfig.SetSetting(textbox_EC_ServerID.Text,"servermaxplayer",numericUpDown_EC_ServerMaxplayer.Value.Value.ToString());
        }
        private static void Check(bool ok,string name)=>Probe.Check(ok,name);
        private void Pump()=>Dispatcher.Invoke(()=>{},DispatcherPriority.ApplicationIdle);
        public void CheckUI()
        {
            var panel=new StackPanel();panel.Children.Add(MahAppSwitch_MinimizeOnStart);
            var serverPanel=new Grid();serverPanel.Children.Add(switch_backuponstart);
            ServerGrid.Columns.Add(new DataGridTextColumn{Binding=new Binding("Maxplayers")});
            ServerGrid.Items.Add(stopped); ServerGrid.Items.Add(started);ServerGrid.SelectedItem=started;
            InitializeBackupOnStop();Pump();
            Check(priorInit==1 && serverPanel.Children.Count==2 && panel.Children.Count==3,"owner control initialization preserved");
            var menu=notifyIcon.ContextMenuStrip;
            Check(menu!=null && menu.Items.Count==6 && menu.Items[5].Text.StartsWith("Exit LWC"),"tray Exit and settings installed");
            var left=new Forms.MouseEventArgs(Forms.MouseButtons.Left,1,0,0,0);
            var right=new Forms.MouseEventArgs(Forms.MouseButtons.Right,1,0,0,0);
            NotifyIcon_MouseClick(null,right);
            Check(!visible && activated==0,"right click leaves visibility unchanged");
            NotifyIcon_MouseClick(null,left);
            Check(visible && active && activated==1,"show and activate hidden owner");
            active=false;
            NotifyIcon_MouseClick(null,left);
            Check(visible && active && activated==2,"raise visible inactive owner");
            NotifyIcon_MouseClick(null,left);
            Check(!visible,"active tray toggle hides");
            Check(!ScrufboyRules.HideForTrayClick(true,true,true),"minimized window is restored");
            visible=true;NotifyIcon_MouseClick(null,null);Check(!visible,"minimize hides without activating");
            scrufUi.HideOnClose=true;visible=true;
            var cancel=new CancelEventArgs();OnClosing(cancel);Pump();
            Check(cancel.Cancel && !visible && exits==0,"X cancels close and hides");
            menu.Items[5].PerformClick();Pump();
            Check(exits==1 && visible && !scrufUi.ExitRequested,"tray exit delegates to owner's confirmation");
            scrufUi.HideOnClose=false;OnClosing(new CancelEventArgs());
            Check(exits==2,"X setting off delegates to owner");
            exitConfirmed=true;scrufUi.HideOnClose=true;OnClosing(new CancelEventArgs());exitConfirmed=false;
            Check(exits==3,"confirmed exit is not cancelled");
            Check((string)scrufUi.Convert(stopped,null,null,null)=="0/21","stopped server 1");
            Check((string)scrufUi.Convert(started,null,null,null)=="3/20","reported capacity independent");
            Check(Refresh_EditConfig_Data("2") && numericUpDown_EC_ServerMaxplayer.Value==20 && !numericUpDown_EC_ServerMaxplayer.IsReadOnly,"editor shows selected capacity");
            numericUpDown_EC_ServerMaxplayer.Value=24;
            Button_EditConfig_Save_Click(null,null);
            Check(originalEdits==1 && ServerConfig.Slots["1"]=="21" && ServerConfig.Slots["2"]=="24","only selected record changed");
            started.Maxplayers="4/10";
            Check((string)scrufUi.Convert(started,null,null,null)=="4/24","query refresh keeps edited capacity");
            foreach(string invalid in new[]{null,"","0","-1","1.5","999999"," 2","2\n3"})
                Check(!ScrufboyRules.IsSlotCount(invalid),"reject invalid capacity");
            foreach(string raw in new[]{null,"","21","-1/10","1/bad","2/3/4"})
                Check(ScrufboyRules.Players("Started",raw,"24")=="—/24","unknown query stays unknown");
            var scheduled=new CrontabManager{Server=started,Window=this};
            var now=new DateTime(2026,12,29,17,0,0);
            var at=CrontabSchedule.Parse("0 6 * * *");
            scheduled.crontabSchedules.Add(new CrontabEntry{Expression=at,Type=CrontabType.Restart});
            var running=scheduled.MainLoop();
            Check(!running.IsCompleted && at.GetNextOccurrence(now)==new DateTime(2026,12,30,6,0,0),"scheduled 6 AM occurrence");
            scheduled.Done.SetResult(true); Pump();Check(running.IsCompletedSuccessfully,"scheduler cleanup");
            notifyIcon.Dispose();menu.Dispose();
        }
        public void CheckRestarts(Process ended)
        {
            meta.ServerStatus=ServerStatus.Restarting;
            finish=new TaskCompletionSource<bool>();
            var stoppedTask=Server_BeginStop(started,ended);
            Check(!stoppedTask.IsCompleted && meta.ServerStatus==ServerStatus.Backuping && trace.Count==2 && trace[0]=="stop","restart waits for backup");
            finish.SetResult(true); Pump();finish=null;
            Check(stoppedTask.IsCompletedSuccessfully && stoppedTask.Result && trace[2]=="archive done" && trace[3]=="Restarting" && meta.ServerStatus==ServerStatus.Restarting,"restart resumed after archive");
            Check(trace.Count(s=>s.StartsWith("backup"))==1,"one backup per restart");
            trace.Clear();backupOn=false;Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(trace.Count==1,"disabled setting honored");
            trace.Clear();backupOn=true;clean=false;
            Check(!Server_BeginStop(started,ended).GetAwaiter().GetResult() && trace.Count==2 && trace[1].Contains("skipped"),"unclean stop skipped");
            trace.Clear();clean=true;meta.ServerStatus=ServerStatus.Stopping;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(trace.Count==1,"ordinary stop remains with existing owner handler");
            trace.Clear();meta.ServerStatus=ServerStatus.Restarting;
            using var activeProcess=Process.GetCurrentProcess();
            Server_BeginStop(started,activeProcess).GetAwaiter().GetResult();
            Check(trace.Any(s=>s.Contains("skipped")),"still-running server never archived");
            trace.Clear();throwInBackup=true;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(meta.ServerStatus==ServerStatus.Restarting && trace.Any(s=>s.Contains("continuing")),"backup exception restores restart state");
            trace.Clear();throwInBackup=false;failedBackup=true;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(meta.ServerStatus==ServerStatus.Restarting && trace.Any(s=>s.Contains("continuing")),"backup failure logged");
        }
    }
}
