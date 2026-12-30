using System;
using System.ComponentModel;
using System.IO;
using System.Windows;
using System.Windows.Controls;
#if SCRUFBOY_UPGRADE
using System.Windows.Documents;
#endif
using MahApps.Metro.Controls;
using Microsoft.Win32;
using Forms = System.Windows.Forms;

namespace WindowsGSM
{
    public partial class MainWindow
    {
        private ScrufboyUi scrufUi;

        // The original initialization creates the owner's existing Backup on Stop switch.
        private void InitializeBackupOnStop()
        {
            Prior_InitializeBackupOnStop();
            if (scrufUi != null) return;
            scrufUi = new ScrufboyUi(this);
            Dispatcher.BeginInvoke(new Action(scrufUi.Attach));
        }

        private void NotifyIcon_MouseClick(object sender, Forms.MouseEventArgs e)
        {
            // The existing minimize handler can call this method with no mouse event.
            if (e == null) { Hide(); return; }
            if (e.Button != Forms.MouseButtons.Left) return;
            if (ScrufboyRules.HideForTrayClick(IsVisible, IsActive, WindowState == WindowState.Minimized))
                Hide();
            else
                ScrufRestore();
        }

        private void ScrufRestore()
        {
            if (Dispatcher.HasShutdownStarted) return;
            if (!IsVisible) Show();
            if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal;
            Activate();
        }

        protected override void OnClosing(CancelEventArgs e)
        {
            if (!exitInProgress && scrufUi != null &&
                ScrufboyRules.HideOnClose(scrufUi.HideOnClose, scrufUi.ExitRequested, exitConfirmed))
            {
                e.Cancel = true;
                // Finish cancelling WPF's close operation before changing visibility.
                Dispatcher.BeginInvoke(new Action(scrufUi.HideAfterClose));
                return;
            }
            Prior_OnClosing(e);
        }

        private sealed partial class ScrufboyUi
        {
            private readonly MainWindow window;
            private const string PreferenceKey = @"HKEY_CURRENT_USER\SOFTWARE\WindowsGSM";
            private const string Preference = "ScrufboyCloseToTray";
            internal bool HideOnClose = true;
            internal bool ExitRequested;
            private bool syncing, disposed;
            private ToggleSwitch closeToggle;
            private Forms.ToolStripMenuItem closeItem;
            private Forms.ContextMenuStrip menu;

            internal ScrufboyUi(MainWindow owner)
            {
                window = owner;
                try { HideOnClose = !string.Equals(Registry.GetValue(PreferenceKey, Preference, "True")?.ToString(),
                    "False", StringComparison.OrdinalIgnoreCase); }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is System.Security.SecurityException)
                { HideOnClose = true; }
            }

            internal void HideAfterClose()
            {
                if (!disposed && !window.Dispatcher.HasShutdownStarted && !window.exitInProgress && !window.exitConfirmed)
                    window.Hide();
            }
            private void Exit()
            {
                if (disposed || window.exitInProgress || window.exitConfirmed) return;
                window.ScrufRestore();
                foreach (var item in window.ServerGrid.Items)
                {
                    if (item is not Functions.ServerTable server) continue;
                    var status = window.GetServerMetadata(server.ID).ServerStatus;
                    if (status == ServerStatus.Starting || status == ServerStatus.Stopping ||
                        status == ServerStatus.Restarting || status == ServerStatus.Updating || status == ServerStatus.Backuping)
                    {
                        MessageBox.Show(window, "Wait for the current server operation to finish before exiting.", "LWC Game Server Manager");
                        return;
                    }
                }
                // Preserve the installed confirmation, graceful server stop and tray disposal.
                ExitRequested = true;
                try { window.Close(); }
                finally { ExitRequested = false; }
            }
            private void SavePreference(bool value)
            {
                if (syncing || value == HideOnClose) return;
                syncing = true;
                try
                {
                    HideOnClose = value;
                    if (closeToggle != null) closeToggle.IsOn = value;
                    if (closeItem != null) closeItem.Checked = value;
                    Registry.SetValue(PreferenceKey, Preference, value.ToString());
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is System.Security.SecurityException)
                { MessageBox.Show(window, "The close preference applies only to this session.", "LWC Game Server Manager"); }
                finally { syncing = false; }
            }
            private void ShowClick(object sender, EventArgs e) => window.ScrufRestore();
            private void ExitClick(object sender, EventArgs e) => window.Dispatcher.BeginInvoke(new Action(Exit));
            private void CloseClick(object sender, EventArgs e) => SavePreference(!HideOnClose);
            private void ToggleClick(object sender, RoutedEventArgs e) => SavePreference(closeToggle.IsOn);
            private void SettingsExit(object sender, RoutedEventArgs e) => Exit();
            private void OnClosed(object sender, EventArgs e)
            {
                disposed = true;
                menu?.Dispose();
            }
#if SCRUFBOY_UPGRADE
            // Only a standalone promotional link in this window qualifies.
            // Leave prose, credits, bound controls and server rows untouched.
            private static Hyperlink FindPromotion(DependencyObject parent)
            {
                if (parent is ItemsControl) return null;
                if (parent is Hyperlink link)
                {
                    if (link.Parent is not TextBlock block || block.Inlines.Count != 1 ||
                        link.Inlines.Count != 1 || link.Inlines.FirstInline is not Run label ||
                        link.Command != null || link.NavigateUri == null ||
                        System.Windows.Data.BindingOperations.IsDataBound(link, Hyperlink.NavigateUriProperty) ||
                        System.Windows.Data.BindingOperations.IsDataBound(label, Run.TextProperty)) return null;
                    var text = label.Text.Trim();
                    if (!text.Equals("TatLead", StringComparison.OrdinalIgnoreCase) &&
                        !text.Equals("Patreon", StringComparison.OrdinalIgnoreCase)) return null;
                    var address = link.NavigateUri.OriginalString;
                    if (address.EndsWith("/", StringComparison.Ordinal)) address = address.Substring(0, address.Length - 1);
                    return address.Equals("https://www.patreon.com/TatLead", StringComparison.OrdinalIgnoreCase) ||
                        address.Equals("https://patreon.com/TatLead", StringComparison.OrdinalIgnoreCase) ? link : null;
                }
                foreach (var item in LogicalTreeHelper.GetChildren(parent))
                    if (item is DependencyObject child && FindPromotion(child) is Hyperlink match) return match;
                return null;
            }
            private const string OwnerProfile = "https://github.com/scrufboy";
            private void OpenOwnerProfile(object sender, RoutedEventArgs e)
            {
                e.Handled = true;
                try
                {
                    System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(OwnerProfile)
                        { UseShellExecute = true })?.Dispose();
                }
                catch (Exception error) when (error is Win32Exception || error is InvalidOperationException)
                { MessageBox.Show(window, OwnerProfile, "LWC Game Server Manager"); }
            }
            private void AttachOwnerProfile(object sender, RoutedEventArgs e)
            {
                window.Loaded -= AttachOwnerProfile;
                if (disposed || FindPromotion(window) is not Hyperlink original ||
                    original.Parent is not TextBlock block) return;
                // Replace the action, not just its caption. The old link can
                // have a local click handler that opens a hard-coded address.
                var profile = new Hyperlink(new Run("Scrufboy on GitHub")) { ToolTip = OwnerProfile };
                profile.Click += OpenOwnerProfile;
                block.Inlines.InsertBefore(original, profile);
                block.Inlines.Remove(original);
            }
#endif
            internal void Attach()
            {
                if (window.Dispatcher.HasShutdownStarted || window.exitConfirmed || disposed || menu != null) return;
                window.Closed += OnClosed;
                if (window.notifyIcon != null)
                {
                    window.notifyIcon.Text = "Scrufboy | LWC Game Server Manager";
                    menu = new Forms.ContextMenuStrip();
                    menu.Items.Add("Show Scrufboy • LWC Game Server Manager", null, ShowClick);
                    menu.Items.Add("Scheduled backups and cron jobs…", null, ScheduleClick);
                    menu.Items.Add("Edit configured slots…", null, SlotClick);
                    closeItem = new Forms.ToolStripMenuItem("Minimize to tray on X", null, CloseClick) { Checked = HideOnClose };
                    menu.Items.Add(closeItem);
                    menu.Items.Add(new Forms.ToolStripSeparator());
                    menu.Items.Add("Exit LWC Game Server Manager…", null, ExitClick);
                    window.notifyIcon.ContextMenuStrip = menu;
                }
                if (window.MahAppSwitch_MinimizeOnStart?.Parent is StackPanel panel)
                {
                    closeToggle = new ToggleSwitch { Header = "Minimize to tray on X", Margin = new Thickness(20,0,0,15), IsOn = HideOnClose };
                    closeToggle.Toggled += ToggleClick;
                    panel.Children.Insert(panel.Children.IndexOf(window.MahAppSwitch_MinimizeOnStart)+1,closeToggle);
                    var exit = new Button { Content = "Exit LWC Game Server Manager…", Margin = new Thickness(20,0,20,16) };
                    exit.Click += SettingsExit;
                    panel.Children.Add(exit);
                }
                AttachServerControls();
#if SCRUFBOY_UPGRADE
                if (window.IsLoaded) AttachOwnerProfile(window, null);
                else window.Loaded += AttachOwnerProfile;
#endif
            }
        }
    }
}
