using System;
using System.Windows;
using WindowsGSM.Functions;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        private sealed partial class ScrufboyUi
        {
            private static string SlotText(string value) =>
                ScrufboyRules.IsSlotCount(value) ? value : "unavailable";

            // A retry uses a new comparison, even when the manager already
            // stores the requested limit. Never reuse an earlier approval.
            internal static bool CapacityMatches(string id, string selected, string prior, string saved,
                ScrufboyCapacity proposed, ScrufboyCapacity current) =>
                !string.IsNullOrEmpty(id) && selected == id && prior == saved &&
                (proposed == null ? current == null : proposed.SameEdit(current));

            internal bool ConfirmCapacity(string id, string saved, string expected, out ScrufboyCapacity mod)
            {
                mod = null;
                if (!ScrufboyRules.IsSlotCount(expected)) return false;
                string title = "Configured slots for server #" + id;
                try
                {
                    mod = ScrufboyCapacity.Prepare(ServerPath.GetServersServerFiles(id), expected);
                    if (mod != null)
                    {
                        string question = saved == expected
                            ? "Update only the MaxPlayerCount limit to match the saved manager limit?"
                            : "Update both limits to " + expected + "?";
                        string prompt = "Saved manager limit " + SlotText(saved) +
                            "\nAzumatt MaxPlayerCount " + mod.Previous + "\n\n" + question +
                            "\nRestart the game server after saving to apply the change. Crossplay limits may still apply.";
                        if (MessageBox.Show(window, prompt, title, MessageBoxButton.OKCancel,
                            MessageBoxImage.Question) != MessageBoxResult.OK) return false;
                    }

                    var current = ScrufboyCapacity.Prepare(ServerPath.GetServersServerFiles(id), expected);
                    if (CapacityMatches(id, (window.ServerGrid.SelectedItem as ServerTable)?.ID,
                        saved, ServerConfig.GetSetting(id, "servermaxplayer"), mod, current)) return true;
                    MessageBox.Show(window, "The selection or settings changed. Reopen the editor to compare the current limits.", title);
                }
                catch (ArgumentOutOfRangeException)
                {
                    MessageBox.Show(window, "Azumatt MaxPlayerCount supports 1 to 64 slots.", title);
                }
                catch (Exception)
                {
                    MessageBox.Show(window, "Could not verify the installed MaxPlayerCount settings. Check the mod files and write access before retrying.", title);
                }
                return false;
            }

            internal static bool ApplyCapacity(string id, string selected, string saved, string expected,
                string serverFiles, ScrufboyCapacity approved)
            {
                if (approved == null || selected != id || saved != expected) return false;
                if (!CapacityMatches(id, selected, expected, saved, approved,
                    ScrufboyCapacity.Prepare(serverFiles, expected))) return false;
                approved.Commit();
                return true;
            }

            // Empty means no installed mod, null means the read failed.
            internal static string CapacityReport(string expected, string manager, string detected,
                bool requested, bool applied)
            {
                string message = "Saved manager limit " + SlotText(manager) +
                    "\nAzumatt MaxPlayerCount " + (detected == "" ? "not detected" : SlotText(detected));
                if (manager != expected)
                    return message + "\n\nCould not confirm the requested manager limit of " + expected +
                        ". Reopen the editor and check both limits before restarting.";
                if ((requested && !applied) || (detected != "" && detected != expected))
                    return message + "\n\nThe manager saved the requested limit. The mod update could not be confirmed. " +
                        "Check the mod settings and permissions. Reopen Edit configured slots and submit the saved limit again for a fresh comparison before restarting.";
                return message + "\n\nRestart the game server to apply the configured limit. Crossplay limits may still apply.";
            }

            internal void ReadCapacity(string id, string expected, ScrufboyCapacity mod)
            {
                bool applied = false;
                if (mod != null)
                {
                    try
                    {
                        applied = ApplyCapacity(id, (window.ServerGrid.SelectedItem as ServerTable)?.ID,
                            ServerConfig.GetSetting(id, "servermaxplayer"), expected,
                            ServerPath.GetServersServerFiles(id), mod);
                    }
                    catch (Exception) { /* Read both values independently after a failed second write. */ }
                }
                string actual = null, detected = null;
                try { actual = ServerConfig.GetSetting(id, "servermaxplayer"); }
                catch (Exception) { /* A failed read must not show a cached value. */ }
                try { detected = ScrufboyCapacity.Inspect(ServerPath.GetServersServerFiles(id))?.Previous ?? ""; }
                catch (Exception) { /* Keep an unreadable mod distinct from an absent one. */ }
                slots.Remove(id);
                if (ScrufboyRules.IsSlotCount(actual)) slots[id] = actual;
                window.ServerGrid.Items.Refresh();
                if (mod != null || actual != expected || detected != "")
                    MessageBox.Show(window, CapacityReport(expected, actual, detected, mod != null, applied),
                        "Saved limits for server #" + id);
            }
        }
    }
}
