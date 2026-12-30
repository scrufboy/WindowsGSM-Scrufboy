using System;
using System.IO;
using System.IO.Compression;
using System.Text;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        private sealed partial class ScrufboyUi
        {
            // The schedule dialog only reads the central index. Avoid extraction,
            // payload I/O and locks on writers. A restore still needs its own check.
            private static bool ReadableArchiveIndex(FileInfo file)
            {
                try
                {
                    var modified = file.LastWriteTimeUtc;
                    long size = file.Length;
                    if (size < 22 || (file.Attributes & FileAttributes.ReparsePoint) != 0) return false;
                    using (var stream = new FileStream(file.FullName, FileMode.Open, FileAccess.Read, FileShare.Read))
                    using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                    {
                        if (stream.Length != size) return false;
                        bool hasData = false;
                        foreach (var entry in archive.Entries)
                        {
                            if (entry.CompressedLength > size) return false;
                            if (entry.Name.Length != 0 && entry.Length > 0) hasData = true;
                        }
                        file.Refresh();
                        return hasData && file.Exists && file.Length == size && file.LastWriteTimeUtc == modified;
                    }
                }
                catch (Exception err) when (err is IOException || err is InvalidDataException ||
                    err is UnauthorizedAccessException || err is NotSupportedException || err is ArgumentException)
                {
                    return false;
                }
            }

            internal static void DescribeArchiveHealth(DirectoryInfo directory, string id, StringBuilder message)
            {
                bool valid = !string.IsNullOrEmpty(id) && id.Length <= 20;
                if (valid) foreach (char c in id) if (c < '0' || c > '9') valid = false;
                if (!valid)
                {
                    message.AppendLine("Invalid server ID.");
                    return;
                }
                // Single directory pass. Keep at most four matches, even with a long retention history.
                var recent = new FileInfo[4];
                try
                {
                    foreach (var file in directory.EnumerateFiles("WGSM-Backup-Server-" + id + "-*.zip"))
                    {
                        int pos = 0;
                        while (pos < recent.Length && recent[pos] != null &&
                            (recent[pos].LastWriteTimeUtc > file.LastWriteTimeUtc ||
                             (recent[pos].LastWriteTimeUtc == file.LastWriteTimeUtc &&
                               string.CompareOrdinal(recent[pos].Name, file.Name) >= 0))) pos++;
                        if (pos == recent.Length) continue;
                        for (int j = recent.Length - 1; j > pos; --j) recent[j] = recent[j - 1];
                        recent[pos] = file;
                    }
                }
                catch (DirectoryNotFoundException) { message.AppendLine("Backup folder does not exist."); return; }
                if (recent[0] == null) { message.AppendLine("No backup ZIP found."); return; }
                for (int i = 0; i < recent.Length && recent[i] != null; i++)
                {
                    var file = recent[i];
                    var label = file.Name + "    " + file.LastWriteTime.ToString("g");
                    if (ReadableArchiveIndex(file))
                    {
                        message.AppendLine((i == 0 ? "Latest" : "Earlier") + " ZIP index readable    " + label);
                        message.AppendLine("Contents and restore have not been verified.");
                        return;
                    }
                    if (i == 0) message.AppendLine("Latest ZIP unreadable, busy or empty    " + label);
                }
                message.AppendLine("No readable index with data in the newest four matches.");
            }
        }
    }
}
