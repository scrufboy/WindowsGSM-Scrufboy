// CLR preflight: compile only the changed methods. No application entry point,
// manager constructor, event handler or configuration code is called.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.Loader;
using System.Security.Cryptography;
using System.Collections.Generic;

internal static class Validation
{
    private static readonly string Root=Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,@"..\..\..\..\"));
    private static string Hash(string file){using var s=File.OpenRead(file);return Convert.ToHexString(SHA256.HashData(s));}
    public static int Main(string[] args)
    {
        var release=Path.Combine(Root,@"Release\WindowsGSM.dll");
        if(Hash(release)!="4BFAE8EF5658D1A02500E4FAE9746DB9475D383E95FC925161C64F3561DBBE3B") throw new InvalidDataException("Unreviewed library");
#if SCRUFBOY_UPGRADE
        if(args.Length!=1 || args[0].Length!=64 || !args[0].All(Uri.IsHexDigit)) throw new InvalidDataException("Candidate ID required");
        release=Path.Combine(Root,@"Changes\obj\Candidate","WindowsGSM.candidate-"+args[0]+".dll");
        if(Hash(release)!=args[0]) throw new InvalidDataException("Candidate changed");
#else
        if(args.Length!=0) throw new InvalidDataException("Release check takes no arguments");
#endif
        AssemblyLoadContext.Default.Resolving+=(context,name)=>{
            string file=Path.Combine(Root,"Base",name.Name+".dll");
            if(name.Name=="WindowsGSM") return context.LoadFromAssemblyPath(release);
            return name.Name is "NCrontab.Signed" or "MahApps.Metro" or "ControlzEx" ? context.LoadFromAssemblyPath(file) : null;
        };
        return Prepare(release);
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static int Prepare(string release)
    {
        var app=AssemblyLoadContext.Default.LoadFromAssemblyPath(release);
        const BindingFlags All=BindingFlags.Instance|BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly;
        var methods=new HashSet<MethodInfo>();
        void Add(MethodInfo m)
        {
            if(!methods.Add(m))return;
            var machine=m.GetCustomAttribute<AsyncStateMachineAttribute>()?.StateMachineType;
            if(machine!=null) foreach(var mm in machine.GetMethods(All))Add(mm);
        }
        foreach(string name in new[]{"WindowsGSM.ScrufboyRules","WindowsGSM.ScrufboyCapacity","WindowsGSM.MainWindow+ScrufboyUi"})
             foreach(var m in app.GetType(name,true).GetMethods(All)) Add(m);
        foreach(string name in new[]{"WindowsGSM.MainWindow","WindowsGSM.Functions.CrontabManager"})
            foreach(var m in app.GetType(name,true).GetMethods(All))
                if(m.Name.StartsWith("Scruf") || m.Name is "OnClosing" or "InitializeBackupOnStop" or "NotifyIcon_MouseClick" or "Server_BeginStop" or "Refresh_EditConfig_Data" or "Button_EditConfig_Save_Click" or "MainLoop") Add(m);
#if SCRUFBOY_UPGRADE
        void IncludeNested(Type t)
        {
            foreach(var n in t.GetNestedTypes(BindingFlags.Public | BindingFlags.NonPublic)) {
                foreach(var m in n.GetMethods(All))Add(m);
                IncludeNested(n);
            }
        }
        IncludeNested(app.GetType("WindowsGSM.MainWindow+ScrufboyUi",true));
#endif
        foreach(var m in methods) {
            try { RuntimeHelpers.PrepareMethod(m.MethodHandle); }
            catch(Exception e){Console.Error.WriteLine("CLR preflight failed for "+m.Name+" "+e);return 2;}
        }
        Console.WriteLine("CLR prepared "+methods.Count+" linked methods. No manager methods were invoked.");
        return methods.Count>=35 ? 0 : 3;
    }
}
