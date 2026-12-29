using System;
using System.Globalization;
namespace WindowsGSM
{
    internal static class ScrufboyRules
    {
        internal static bool HideForTrayClick(bool visible, bool active, bool minimized) =>
            visible && active && !minimized;
        internal static bool HideOnClose(bool preference, bool explicitExit, bool confirmed) =>
            preference && !explicitExit && !confirmed;
        internal static bool BackupDuringRestart(bool cleanStop, bool restarting, bool enabled) =>
            cleanStop && restarting && enabled;
        internal static bool IsSlotCount(string value) =>
            int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int number) && number >= 1 && number <= 100000;
        internal static string ReportedCapacity(string raw)
        {
            string[] pair = raw?.Split('/');
            return pair != null && pair.Length == 2 && IsSlotCount(pair[1]) ? pair[1] : "";
        }
        internal static string Players(string status, string raw, string capacity)
        {
            string online = status == "Stopped" ? "0" : "—";
            if (status == "Started")
            {
                var pair = raw?.Split('/');
                if (pair != null && pair.Length == 2 &&
                    int.TryParse(pair[0], NumberStyles.None, CultureInfo.InvariantCulture, out int players) &&
                    int.TryParse(pair[1], NumberStyles.None, CultureInfo.InvariantCulture, out int limit) &&
                    players >= 0 && limit >= 0)
                    online = players.ToString(CultureInfo.InvariantCulture);
            }
            return online + "/" + (IsSlotCount(capacity) ? capacity : "—");
        }
    }
}
