using System;
using System.IO;
using System.Text;
using System.Globalization;
namespace WindowsGSM
{
    // Only the known, installed Azumatt plugin is eligible. Never infer a live
    // game's capacity from the manager record or from a dormant config file.
    internal sealed class ScrufboyCapacity
    {
        private string path, before, after;
        internal string Previous;
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false,true);
        internal static ScrufboyCapacity Prepare(string serverFiles, string value)
        {
#if SCRUFBOY_UPGRADE
            return Load(serverFiles,value,false);
        }

        // Reuse the same parser on readback, including a now read-only file.
        internal static ScrufboyCapacity Inspect(string serverFiles) => Load(serverFiles,null,true);
        private string sourceRoot,requested;
        internal bool SameEdit(ScrufboyCapacity other) =>
            other!=null && string.Equals(path,other.path,StringComparison.OrdinalIgnoreCase) &&
            before==other.before && after==other.after;

        private static bool PlainFile(string name)
        {
            try
            {
                var file=new FileInfo(name);
                for(var dir=file.Directory;dir!=null;dir=dir.Parent)
                    if((File.GetAttributes(dir.FullName) & FileAttributes.ReparsePoint)!=0)
                        throw new IOException("Linked mod folders cannot be synchronized.");
                if((File.GetAttributes(file.FullName) & (FileAttributes.ReparsePoint|FileAttributes.Directory))!=0)
                    throw new IOException("Unexpected mod file.");
                return true;
            }
            catch(FileNotFoundException){return false;}
            catch(DirectoryNotFoundException){return false;}
        }

        private static ScrufboyCapacity Load(string serverFiles,string value,bool inspect)
        {
            if(!Path.IsPathFullyQualified(serverFiles)) throw new IOException("Expected a full server files path.");
            serverFiles=Path.GetFullPath(serverFiles);
#endif
            string root=Path.Combine(serverFiles,"BepInEx");
            string config=Path.Combine(root,"config","Azumatt.MaxPlayerCount.cfg");
#if SCRUFBOY_UPGRADE
            if(!PlainFile(Path.Combine(root,"plugins","Azumatt-MaxPlayerCount","MaxPlayerCount.dll"))) return null;
            if(!PlainFile(config)) throw new IOException("MaxPlayerCount settings are missing.");
            if(!inspect && (!ScrufboyRules.IsSlotCount(value) || int.Parse(value,CultureInfo.InvariantCulture)>64))
#else
            if (!File.Exists(Path.Combine(root,"plugins","Azumatt-MaxPlayerCount","MaxPlayerCount.dll")) || !File.Exists(config)) return null;
            if (!ScrufboyRules.IsSlotCount(value) || int.Parse(value,CultureInfo.InvariantCulture)>64)
#endif
                throw new ArgumentOutOfRangeException(nameof(value),"Use 1–64 for the Azumatt setting.");
            var file=new FileInfo(config);
#if SCRUFBOY_UPGRADE
            if(file.Length>1024*1024 || (!inspect && file.IsReadOnly))
#else
            if (file.Length>1024*1024 || file.IsReadOnly || (file.Attributes & FileAttributes.ReparsePoint)!=0)
#endif
                throw new IOException("Unexpected or protected mod settings file.");
            var edit=new ScrufboyCapacity();
            edit.path=config;
            edit.before=Utf8.GetString(File.ReadAllBytes(config));
            int first=-1,last=-1,offset=0;
            foreach(string line in edit.before.Split('\n'))
            {
                int eq=line.IndexOf('=');
                if(eq>=0 && line.Substring(0,eq).Trim().TrimStart('\uFEFF')=="MaxPlayerCount")
                {
                    if(first>=0)throw new InvalidDataException("Duplicate MaxPlayerCount key.");
                    int start=eq+1;
                    while(start<line.Length && char.IsWhiteSpace(line[start]))start++;
                    string raw=line.Substring(start).TrimEnd();
                    if(!ScrufboyRules.IsSlotCount(raw))throw new InvalidDataException("Invalid previous MaxPlayerCount.");
                    first=offset+start;last=first+raw.Length;edit.Previous=raw;
                }
                offset+=line.Length+1;
            }
            if(first<0) throw new InvalidDataException("No MaxPlayerCount setting.");
#if SCRUFBOY_UPGRADE
            if(inspect) return edit;
            edit.sourceRoot=serverFiles;
            edit.requested=value;
#endif
            if(edit.Previous==value)return null;
            edit.after=edit.before.Substring(0,first)+value+edit.before.Substring(last);
            return edit;
        }
        internal void Commit()
        {
#if SCRUFBOY_UPGRADE
            if(sourceRoot==null || !SameEdit(Prepare(sourceRoot,requested)))
                throw new IOException("MaxPlayerCount changed before saving.");
#endif
            var bytes=Utf8.GetBytes(after);
            string temp=path+"."+Guid.NewGuid().ToString("N")+".pending";
            try
            {
                using(var s=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                {s.Write(bytes,0,bytes.Length);s.Flush(true);}
#if SCRUFBOY_UPGRADE
                if(!SameEdit(Prepare(sourceRoot,requested)))
#else
                if(Utf8.GetString(File.ReadAllBytes(path))!=before)
#endif
                    throw new IOException("MaxPlayerCount changed during the edit.");
                File.Replace(temp,path,null);
                if(Utf8.GetString(File.ReadAllBytes(path))!=after)
                    throw new IOException("Mod setting did not persist.");
            }
            finally {if(File.Exists(temp))File.Delete(temp);}
        }
    }
}
