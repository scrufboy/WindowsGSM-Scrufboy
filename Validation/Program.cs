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
#if SCRUFBOY_RUNTIME10
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Runtime.InteropServices;
#endif

internal static class Validation
{
    private static readonly string Root=Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,@"..\..\..\..\"));
    private static string Hash(string file){using var s=File.OpenRead(file);return Convert.ToHexString(SHA256.HashData(s));}
    public static int Main(string[] args)
    {
        var release=Path.Combine(Root,@"Release\WindowsGSM.dll");
        if(Hash(release)!="4BFAE8EF5658D1A02500E4FAE9746DB9475D383E95FC925161C64F3561DBBE3B") throw new InvalidDataException("Unreviewed library");
#if SCRUFBOY_UPGRADE
#if SCRUFBOY_RUNTIME10
        bool overlay=args.Length==2 && args[1]=="--overlay10";
        if(overlay) args=new[]{args[0]};
#endif
        if(args.Length!=1 || args[0].Length!=64 || !args[0].All(Uri.IsHexDigit)) throw new InvalidDataException("Candidate ID required");
        release=Path.Combine(Root,@"Changes\obj\Candidate","WindowsGSM.candidate-"+args[0]+".dll");
#if SCRUFBOY_RUNTIME10
        if(overlay)
        {
            string work=Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,".."));
            if(Path.GetDirectoryName(work)!=Path.Combine(Root,@"Changes\obj") ||
               !System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(work),@"^DotNet10Check-[a-f0-9]{32}$"))
                throw new InvalidDataException("Unexpected .NET 10 check directory");
            release=Path.Combine(work,"WindowsGSM.overlay10-"+args[0]+".dll");
        }
#endif
        if(Hash(release)!=args[0]) throw new InvalidDataException("Candidate changed");
#if SCRUFBOY_RUNTIME10
        CheckMetadata(release);
#endif
#else
        if(args.Length!=0) throw new InvalidDataException("Release check takes no arguments");
#endif
        AssemblyLoadContext.Default.Resolving+=(context,name)=>{
            string file=Path.Combine(Root,"Base",name.Name+".dll");
            if(name.Name=="WindowsGSM") return context.LoadFromAssemblyPath(release);
            return name.Name is "NCrontab.Signed" or "MahApps.Metro" or "ControlzEx" ? context.LoadFromAssemblyPath(file) : null;
        };
#if SCRUFBOY_RUNTIME10
        return Prepare(release,overlay);
#else
        return Prepare(release,false);
#endif
    }
#if SCRUFBOY_RUNTIME10
    // Read only ECMA metadata and embedded resources. Never load the owner input
    // into the application load context or execute an application entry point.
    private static void CheckMetadata(string candidate)
    {
        if (Environment.Version != new Version(10,0,16) || RuntimeInformation.ProcessArchitecture != Architecture.X64 ||
            typeof(System.Windows.Window).Assembly.GetName().Version?.Major != 10)
            throw new InvalidDataException("Expected x64 CLR 10.0.16 and Windows Desktop 10");
        static (Guid id,string name,string[] references,Dictionary<string,string> resources) Read(string file)
        {
            using var input=File.OpenRead(file);
            using var pe=new PEReader(input);
            var meta=pe.GetMetadataReader();
            var references=meta.AssemblyReferences.Select(h=>meta.GetString(meta.GetAssemblyReference(h).Name))
                .OrderBy(s=>s,StringComparer.Ordinal).ToArray();
            var directory=pe.PEHeaders.CorHeader.ResourcesDirectory;
            var block=pe.GetSectionData(directory.RelativeVirtualAddress);
            var resources=new Dictionary<string,string>(StringComparer.Ordinal);
            foreach(var handle in meta.ManifestResources)
            {
                var entry=meta.GetManifestResource(handle);
                if(!entry.Implementation.IsNil) continue;
                int offset=checked((int)entry.Offset);
                var reader=block.GetReader(offset,checked(directory.Size-offset));
                int count=reader.ReadInt32();
                resources.Add(meta.GetString(entry.Name),Convert.ToHexString(SHA256.HashData(reader.ReadBytes(count))));
            }
            return (meta.GetGuid(meta.GetModuleDefinition().Mvid),meta.GetString(meta.GetAssemblyDefinition().Name),references,resources);
        }
        var owner=Read(Path.Combine(Root,@"Base\Scrufboy-20261201.module"));
        var linked=Read(candidate);
        if(owner.name!="WindowsGSM" || owner.name!=linked.name || owner.id!=linked.id ||
           !owner.references.SequenceEqual(linked.references) || owner.resources.Count==0 ||
           owner.resources.Count!=linked.resources.Count ||
           owner.resources.Any(pair=>!linked.resources.TryGetValue(pair.Key,out var digest) || digest!=pair.Value))
            throw new InvalidDataException("Owner identity, references or embedded resources changed");
        Console.WriteLine($".NET {Environment.Version} x64 matched the owner module ID, {owner.references.Length} assembly reference names and {owner.resources.Count} resource hashes.");
    }
#endif
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static int Prepare(string release,bool overlay)
    {
        var app=AssemblyLoadContext.Default.LoadFromAssemblyPath(release);
#if SCRUFBOY_RUNTIME10
        if(overlay)
        {
            // The preserved owner metadata already has both v8 and v10
            // System.Private.CoreLib rows. Select only the explicit upgrade set.
            string[] names={
                "Microsoft.VisualBasic.Core","Microsoft.Win32.Primitives","Microsoft.Win32.Registry",
                "System.Collections","System.ComponentModel","System.ComponentModel.Primitives",
                "System.Diagnostics.Process","System.IO.Compression","System.ObjectModel","System.Runtime",
                "System.Text.Encoding.Extensions","System.Threading","PresentationCore","PresentationFramework",
                "System.Drawing.Common","System.Windows.Forms","WindowsBase"
            };
            var references=app.GetReferencedAssemblies();
            if(names.Distinct(StringComparer.Ordinal).Count()!=17) throw new InvalidDataException("Unexpected .NET 10 binding list");
            foreach(var name in names)
            {
                var reference=references.Single(r=>r.Name==name);
                var expected=new Version(name=="Microsoft.VisualBasic.Core"?15:10,0,0,0);
                if(reference.Version!=expected) throw new InvalidDataException("Unexpected framework version "+name);
                var dependency=AssemblyLoadContext.Default.LoadFromAssemblyName(reference);
                if(dependency.FullName!=reference.FullName)
                    throw new InvalidDataException("Unexpected runtime identity "+reference.Name);
            }
            Console.WriteLine($"CLR bound {names.Length} .NET 10 framework assemblies with exact identities.");
        }
#endif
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
        return methods.Count>=(overlay?73:35) ? 0 : 3;
    }
}
