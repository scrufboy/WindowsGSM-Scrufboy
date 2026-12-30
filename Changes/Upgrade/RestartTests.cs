using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        internal void CheckRestartOwnership(Process ended)
        {
            trace.Clear();
            failedBackup = false;
            backupOn = true;
            meta.Process = null;
            meta.ServerStatus = ServerStatus.Restarting;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(scrufUi.LastAttempt(started.ID).StartsWith("Backup completed"),"completed attempt recorded");
            backupOn = false;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(scrufUi.LastAttempt(started.ID).StartsWith("Backup disabled"),"disabled backup supersedes old success");
            backupOn = true;
            clean = false;
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(scrufUi.LastAttempt(started.ID).StartsWith("Skipped after unclean"),"unclean stop supersedes old result");
            clean = true;
            trace.Clear();
            using var closed = Process.GetCurrentProcess();
            closed.Dispose();
            Server_BeginStop(started,closed).GetAwaiter().GetResult();
            Check(trace.Count==2 && trace[1].Contains("skipped") && !ScrufConfirmedExit(null),"disposed or missing process cannot authorize backup");
            using var other = Process.GetCurrentProcess();
            meta.Process = other;
            trace.Clear();
            Server_BeginStop(started,ended).GetAwaiter().GetResult();
            Check(!trace.Any(t=>t.StartsWith("backup")),"owner mismatch before stop blocks archive");
            trace.Clear();
            finish = new TaskCompletionSource<bool>();
            var waiting = Server_BeginStop(started,ended);
            Check(!waiting.IsCompleted && scrufUi.LastAttempt(started.ID).StartsWith("Backup running"),"in-flight archive supersedes previous attempt");
            var also = Server_BeginStop(started,ended);
            var third = Server_BeginStop(started,ended);
            Check(also.IsCompletedSuccessfully && !also.Result && third.IsCompletedSuccessfully && !third.Result &&
                trace.Count(t=>t=="stop")==1 && trace.Count(t=>t.StartsWith("backup"))==1,
                "three concurrent requests enter the owner stop and backup once");
            Check(scrufUi.ClaimStop(stopped.ID),"other server remains available during backup");
            scrufUi.ReleaseStop(stopped.ID);
            meta.Process = other;
            finish.SetResult(true);
            Pump();
            Check(waiting.IsCompletedSuccessfully && !trace.Contains("Restarting") && meta.Process==other,"late archive never restores restart over a replacement process");
            meta.ServerStatus = ServerStatus.Restarting;
            meta.Process = null;
            trace.Clear();
            finish = new TaskCompletionSource<bool>();
            waiting = Server_BeginStop(started,ended);
            var latest = scrufUi.StartAttempt(started.ID,true);
            scrufUi.ReportAttempt(started.ID,latest,"New operation");
            finish.SetResult(true);
            Pump();
            finish = null;
            Check(waiting.IsCompletedSuccessfully && !trace.Contains("Restarting") &&
                scrufUi.LastAttempt(started.ID).StartsWith("New operation"),"superseded archive cannot finish a different restart");
            Check(scrufUi.ClaimStop(started.ID),"completed operation releases the instance");
            scrufUi.ReleaseStop(started.ID);
            Check(scrufUi.LastAttempt(stopped.ID)==null,"other server history unaffected");
        }
    }
}
