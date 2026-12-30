using System;
using System.IO;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        // Probe-only. No dialogs, owner records, installed mods or game processes.
        internal static void CheckCapacityRecovery()
        {
            string root = Directory.CreateTempSubdirectory("Scrufboy-capacity-").FullName;
            string bep = Path.Combine(root, "BepInEx");
            string plugins = Path.Combine(bep, "plugins");
            string plugin = Path.Combine(plugins, "Azumatt-MaxPlayerCount");
            string dll = Path.Combine(plugin, "MaxPlayerCount.dll");
            string config = Path.Combine(bep, "config");
            string file = Path.Combine(config, "Azumatt.MaxPlayerCount.cfg");
            const string original = "Keep = yes\r\nMaxPlayerCount = 1\r\n";
            const string concurrent = "Keep = changed\r\nMaxPlayerCount = 1\r\n";
            try
            {
                Directory.CreateDirectory(config);
                Directory.CreateDirectory(plugin);
                File.WriteAllText(file, original);
                if (ScrufboyCapacity.Inspect(root) != null || ScrufboyCapacity.Prepare(root, "65") != null)
                    throw new InvalidOperationException("A dormant config affected the manager.");
                File.WriteAllText(dll, "");
                var first = ScrufboyCapacity.Prepare(root, "64");
                if (first?.Previous != "1" || ScrufboyCapacity.Inspect(root)?.Previous != "1")
                    throw new InvalidOperationException("The comparison missed the installed limit.");
                if (ScrufboyUi.CapacityMatches("1", "2", "1", "1", first, first) ||
                    ScrufboyUi.CapacityMatches("1", "1", "1", "8", first, first) ||
                    ScrufboyUi.ApplyCapacity("1", "2", "64", "64", root, first) ||
                    ScrufboyUi.ApplyCapacity("1", "1", "8", "64", root, first) ||
                    File.ReadAllText(file) != original)
                    throw new InvalidOperationException("Selection or manager conflicts permitted a write.");

                // Even a change outside the limit field invalidates approval.
                File.WriteAllText(file, concurrent);
                if (ScrufboyUi.ApplyCapacity("1", "1", "64", "64", root, first) ||
                    File.ReadAllText(file) != concurrent)
                    throw new InvalidOperationException("A competing mod edit was overwritten.");
                var blocked = ScrufboyCapacity.Prepare(root, "64");
                File.SetAttributes(file, FileAttributes.ReadOnly);
                bool failed = false;
                try { ScrufboyUi.ApplyCapacity("1", "1", "64", "64", root, blocked); }
                catch (IOException) { failed = true; }
                string detected = ScrufboyCapacity.Inspect(root)?.Previous;
                string result = ScrufboyUi.CapacityReport("64", "64", detected, true, false);
                if (!failed || detected != "1" || !result.Contains("manager limit 64") ||
                    !result.Contains("MaxPlayerCount 1") || !result.Contains("fresh comparison"))
                    throw new InvalidOperationException("A partial save hid the persisted values.");

                File.SetAttributes(file, FileAttributes.Normal);
                var retry = ScrufboyCapacity.Prepare(root, "64");
                if (!ScrufboyUi.CapacityMatches("1", "1", "64", "64", retry, ScrufboyCapacity.Prepare(root, "64")) ||
                    !ScrufboyUi.ApplyCapacity("1", "1", "64", "64", root, retry) ||
                    ScrufboyCapacity.Inspect(root)?.Previous != "64" ||
                    File.ReadAllText(file) != concurrent.Replace("= 1", "= 64") ||
                    ScrufboyCapacity.Prepare(root, "64") != null ||
                    !ScrufboyUi.CapacityReport("64", "64", "64", true, true).Contains("Restart"))
                    throw new InvalidOperationException("The same-value repair failed.");
                var minimum = ScrufboyCapacity.Prepare(root, "1");
                if (!ScrufboyUi.ApplyCapacity("1", "1", "1", "1", root, minimum) ||
                    ScrufboyCapacity.Inspect(root)?.Previous != "1")
                    throw new InvalidOperationException("Minimum synchronized slots failed.");
                bool rejected = false;
                try { ScrufboyCapacity.Prepare(root, "65"); }
                catch (ArgumentOutOfRangeException) { rejected = true; }
                if (!rejected || File.ReadAllText(file) != concurrent)
                    throw new InvalidOperationException("An unsupported mod limit was accepted.");
                var stale = ScrufboyCapacity.Prepare(root, "64");
                File.Delete(dll);
                if (ScrufboyUi.ApplyCapacity("1", "1", "64", "64", root, stale) ||
                    File.ReadAllText(file) != concurrent)
                    throw new InvalidOperationException("An uninstalled mod retained approval.");
            }
            finally
            {
                if (File.Exists(file)) File.SetAttributes(file, FileAttributes.Normal);
                File.Delete(file);
                File.Delete(dll);
                foreach (string folder in new[] { config, plugin, plugins, bep, root })
                    if (Directory.Exists(folder)) Directory.Delete(folder);
            }
        }
    }
}
