using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Text;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        internal void VerifyArchiveHealth()
        {
            var folder = Directory.CreateTempSubdirectory("archive-health-");
            try
            {
                byte[] Zip(bool directoriesOnly)
                {
                    using var bytes = new MemoryStream();
                    using (var zip = new ZipArchive(bytes, ZipArchiveMode.Create, leaveOpen: true))
                    {
                        zip.CreateEntry("save_0/");
                        if (!directoriesOnly)
                        {
                            using var file = zip.CreateEntry("save_0/world.dat").Open();
                            file.WriteByte(42);
                        }
                    }
                    return bytes.ToArray();
                }

                string Put(int minute, byte[] contents, string server = "77")
                {
                    var time = new DateTime(2026, 1, 1, 0, minute, 0, DateTimeKind.Utc);
                    string name = "WGSM-Backup-Server-" + server + "-" +
                        time.ToString("yyyyMMddHHmmss", CultureInfo.InvariantCulture) + ".zip";
                    string path = Path.Combine(folder.FullName, name);
                    File.WriteAllBytes(path, contents);
                    File.SetLastWriteTimeUtc(path, time);
                    return name;
                }

                string Describe(string server = "77")
                {
                    var message = new StringBuilder();
                    MainWindow.ScrufboyUi.DescribeArchiveHealth(new DirectoryInfo(folder.FullName), server, message);
                    return message.ToString();
                }

                Check(Describe().Contains("No backup ZIP found"), "empty backup folder");
                byte[] valid = Zip(false);
                string other = Put(55, valid, "770");
                Check(Describe().Contains("No backup ZIP found"), "similar server number does not match");
                Check(Describe("77*").Contains("Invalid server ID"), "wildcard cannot select another server");
                Check(Describe("example").Contains("Invalid server ID"), "nonnumeric server rejected");

                string oldest = Put(1, valid);
                string good = Put(2, valid);
                string text = Describe();
                Check(text.Contains(good) && text.Contains("ZIP index readable"), "latest ZIP contains a file");
                Check(!text.Contains(other) && !text.Contains(oldest), "only the current server and newest archive shown");

                string damaged = Put(3, new byte[] { 1, 2, 3, 4 });
                text = Describe();
                Check(text.Contains(damaged) && text.Contains("unreadable"), "malformed ZIP remains the latest");
                Check(text.Contains("Earlier") && text.Contains(good) && !text.Contains(oldest),
                    "nearest earlier readable ZIP takes priority");

                string truncated = Put(4, valid[..^22]); // Remove the ZIP end-of-central-directory record.
                text = Describe();
                Check(text.Contains(truncated) && text.Contains("unreadable") && text.Contains("Earlier") &&
                    text.Contains(good), "truncated ZIP falls back past a second damaged ZIP");
                string empty = Put(5, Array.Empty<byte>());
                text = Describe();
                Check(text.Contains(empty) && text.Contains("unreadable"), "zero-byte ZIP is unreadable");
                Check(text.Contains("Earlier") && text.Contains(good), "fourth newest matching ZIP is eligible");

                string directories = Put(6, Zip(true));
                text = Describe();
                Check(text.Contains(directories) && text.Contains("unreadable"), "directory entries alone are not a backup");
                Check(!text.Contains(good) && !text.Contains(oldest) && !text.Contains(other),
                    "no fallback from a fifth archive or another server");
            }
            finally
            {
                folder.Delete(recursive: true);
            }
        }
    }
}
