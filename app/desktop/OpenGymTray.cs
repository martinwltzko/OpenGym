// Built with Windows' existing .NET Framework compiler; no global installation.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Management;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("OpenGym")]
[assembly: AssemblyDescription("OpenGym background studio and Windows tray launcher")]
[assembly: AssemblyProduct("OpenGym")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace OpenGymDesktop
{
    internal static class Program
    {
        internal static string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        internal static string Logs = Path.Combine(Root, "data", "logs");
        private static readonly object LogLock = new object();
        internal static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

        [STAThread]
        private static int Main(string[] args)
        {
            Directory.CreateDirectory(Logs);
            string identity;
            using (var hash = SHA256.Create())
                identity = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(Root.ToUpperInvariant()))).Replace("-", "").Substring(0, 24);
            string prefix = @"Local\OpenGym-" + identity;
            using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, prefix + "-open"))
            using (var quit = new EventWaitHandle(false, EventResetMode.AutoReset, prefix + "-quit"))
            using (var mutex = new Mutex(false, prefix))
            {
                if (args.Contains("--quit")) { quit.Set(); return 0; }
                bool acquired;
                try { acquired = mutex.WaitOne(0); }
                catch (AbandonedMutexException) { acquired = true; }
                if (!acquired) { show.Set(); return 0; }
                try
                {
                    // Discard a stale stop event left by a previous completed instance.
                    quit.WaitOne(0);
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using (var context = new TrayContext(show, quit, args.Contains("--open")))
                        Application.Run(context);
                    return 0;
                }
                catch (Exception error)
                {
                    Log("Launcher failed: " + error);
                    MessageBox.Show("OpenGym konnte nicht gestartet werden.\n\n" + error.Message + "\n\nDetails: data\\logs\\desktop.log", "OpenGym", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }
                finally { mutex.ReleaseMutex(); }
            }
        }

        internal static void Log(string message, string file = "desktop.log")
        {
            lock (LogLock)
                try { File.AppendAllText(Path.Combine(Logs, file), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + message + Environment.NewLine, Encoding.UTF8); }
                catch (IOException) { }
        }

        internal static string Quote(string value)
        {
            // Windows CommandLineToArgvW quoting, including spaces and trailing backslashes.
            var result = new StringBuilder("\"");
            int slashes = 0;
            foreach (char character in value)
            {
                if (character == '\\') { slashes++; continue; }
                result.Append('\\', character == '"' ? slashes * 2 + 1 : slashes);
                result.Append(character); slashes = 0;
            }
            result.Append('\\', slashes * 2); result.Append('"');
            return result.ToString();
        }

        internal static Dictionary<string, object> Api(string path, object body = null, int timeout = 2200)
        {
            var request = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:7861/" + path);
            request.Proxy = null;
            request.Timeout = request.ReadWriteTimeout = timeout;
            request.KeepAlive = false;
            if (body != null)
            {
                request.Method = "POST"; request.ContentType = "application/json";
                var bytes = Encoding.UTF8.GetBytes(Json.Serialize(body));
                request.ContentLength = bytes.Length;
                using (var output = request.GetRequestStream()) output.Write(bytes, 0, bytes.Length);
            }
            using (var response = request.GetResponse())
            using (var input = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                return Json.Deserialize<Dictionary<string, object>>(input.ReadToEnd());
        }

        internal static string FindPython()
        {
            var runtime = Path.Combine(Root, "inference", "MOSS", "runtime");
            if (!Directory.Exists(runtime)) return null;
            return Directory.GetDirectories(runtime, "cpython-3.12.*-windows-x86_64-none")
                .Where(p => (File.GetAttributes(p) & FileAttributes.ReparsePoint) == 0)
                .OrderByDescending(p => p, StringComparer.OrdinalIgnoreCase)
                .Select(p => Path.Combine(p, "python.exe")).FirstOrDefault(File.Exists);
        }

        internal static Process ExistingServer(string python)
        {
            var matches = new List<int>();
            using (var query = new ManagementObjectSearcher("SELECT ProcessId,ExecutablePath,CommandLine FROM Win32_Process WHERE Name='python.exe'"))
            using (var processes = query.Get())
                foreach (ManagementObject process in processes)
                    if (String.Equals((string)process["ExecutablePath"], python, StringComparison.OrdinalIgnoreCase) &&
                        Regex.IsMatch((string)process["CommandLine"] ?? "", @"(?:^|[\s\""\\/])(run|server|serve)\.py(?:[\""\s]|$)", RegexOptions.IgnoreCase))
                        matches.Add(Convert.ToInt32(process["ProcessId"]));
            if (matches.Count > 1) throw new InvalidOperationException("Mehrere OpenGym-Server laufen. Bitte zuerst scripts\\stop.ps1 ausführen.");
            return matches.Count == 1 ? Process.GetProcessById(matches[0]) : null;
        }
    }

    internal sealed class TrayContext : ApplicationContext
    {
        private readonly NotifyIcon tray;
        private readonly ContextMenuStrip menu;
        private readonly ToolStripMenuItem statusItem, retryItem, openItem, exitItem;
        private readonly Control dispatcher = new Control();
        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        private readonly EventWaitHandle openEvent, quitEvent;
        private readonly object gate = new object();
        private readonly Icon icon;
        private Process server, tailscale;
        private ProcessTree tree;
        private volatile bool closing, ready;
        private bool starting, openWhenReady;
        private int monitorTicks;

        internal TrayContext(EventWaitHandle show, EventWaitHandle quit, bool open)
        {
            openEvent = show; quitEvent = quit; openWhenReady = open;
            var unused = dispatcher.Handle;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("OpenGym.ico"))
                icon = new Icon(stream, 32, 32);
            menu = new ContextMenuStrip();
            statusItem = new ToolStripMenuItem("OpenGym wird gestartet â€¦") { Enabled = false };
            openItem = new ToolStripMenuItem("Studio Ã¶ffnen", null, delegate { OpenStudio(); });
            retryItem = new ToolStripMenuItem("Erneut starten", null, delegate { StartStudio(); }) { Visible = false };
            exitItem = new ToolStripMenuItem("Beenden", null, delegate { Shutdown(); });
            menu.Items.AddRange(new ToolStripItem[] { statusItem, new ToolStripSeparator(), openItem, retryItem, new ToolStripSeparator(), exitItem });
            tray = new NotifyIcon { Icon = icon, Text = "OpenGym Â· Wird gestartet", ContextMenuStrip = menu, Visible = true };
            tray.MouseClick += delegate(object sender, MouseEventArgs e) { if (e.Button == MouseButtons.Left) OpenStudio(); };
            tray.BalloonTipClicked += delegate { if (ready) OpenStudio(); };
            timer.Interval = 250;
            timer.Tick += delegate
            {
                if (quitEvent.WaitOne(0)) Shutdown();
                if (!closing && openEvent.WaitOne(0)) OpenStudio();
                if (!closing && ready && ++monitorTicks >= 20)
                {
                    monitorTicks = 0;
                    lock (gate) if (server != null && server.HasExited) Fail("Der Studio-Server wurde beendet. Ãœber Rechtsklick erneut starten.");
                }
            };
            timer.Start();
            Application.ApplicationExit += OnApplicationExit;
            SystemEventsHook();
            StartStudio();
        }

        private void SystemEventsHook()
        {
            Microsoft.Win32.SystemEvents.SessionEnding += SessionEnding;
        }
        private void SessionEnding(object sender, Microsoft.Win32.SessionEndingEventArgs e)
        {
            closing = true;
            lock (gate) { if (tree != null) tree.Dispose(); }
        }
        private void Post(Action action)
        {
            if (closing || dispatcher.IsDisposed) return;
            try { dispatcher.BeginInvoke(action); } catch (InvalidOperationException) { }
        }
        private void State(string status)
        {
            statusItem.Text = status; tray.Text = "OpenGym Â· " + status;
            try
            {
                File.WriteAllText(Path.Combine(Program.Root, "data", "desktop-state.json"), Program.Json.Serialize(new {
                    tray_pid = Process.GetCurrentProcess().Id, server_pid = server == null ? 0 : server.Id,
                    ready = ready, status = status, updated_at = DateTime.UtcNow.ToString("o")
                }), Encoding.UTF8);
            }
            catch (IOException) { }
        }
        private void Fail(string message)
        {
            ready = false; starting = false; retryItem.Visible = true; State("Start fehlgeschlagen");
            Program.Log(message);
            tray.ShowBalloonTip(6000, "OpenGym", message + " Details: data\\logs\\desktop.log", ToolTipIcon.Warning);
        }
        private void StartStudio()
        {
            if (starting || ready || closing) return;
            starting = true; retryItem.Visible = false; State("Wird gestartet â€¦");
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    var python = Program.FindPython();
                    if (python == null || !File.Exists(Path.Combine(Program.Root, "run.py")))
                        throw new FileNotFoundException("Die EXE muss neben run.py und inference liegen. Auf einem neuen PC zuerst scripts\\Setup.ps1 ausführen.");
                    lock (gate)
                    {
                        if (closing) return;
                        if (tree != null) { tree.Dispose(); tree = null; }
                        if (server != null) { server.WaitForExit(3000); server.Dispose(); server = null; }
                    }
                    Process existing = Program.ExistingServer(python);
                    // A different application or another OpenWeights copy must never be adopted.
                    try
                    {
                        var health = Program.Api("studio-health");
                        if (!health.ContainsKey("service") || (string)health["service"] != "moss-studio-flask" || existing == null)
                            throw new InvalidOperationException("Port 7861 gehÃ¶rt zu einer anderen Anwendung oder OpenGym-Kopie.");
                    }
                    catch (WebException e) { if (e.Response != null) throw new InvalidOperationException("Port 7861 wird von einer anderen Anwendung verwendet."); }
                    lock (gate)
                    {
                        if (closing) return;
                        tree = new ProcessTree();
                        if (existing != null)
                        {
                            server = existing; tree.Adopt(existing);
                            Program.Log("Adopted existing studio PID " + server.Id);
                        }
                        else
                        {
                            var info = Hidden(python, "-s -u " + Program.Quote(Path.Combine(Program.Root, "run.py")));
                            info.EnvironmentVariables["PYTHONUTF8"] = "1";
                            server = LoggedProcess(info, "studio.log");
                            try { tree.Attach(server); }
                            catch { if (!server.HasExited) server.Kill(); throw; }
                            Program.Log("Started studio PID " + server.Id);
                        }
                    }
                    Post(delegate { State("Wird gestartet â€¦"); });
                    ThreadPool.QueueUserWorkItem(delegate { ConfigureTailscale(); });
                    var until = DateTime.UtcNow.AddSeconds(180);
                    while (!closing && DateTime.UtcNow < until)
                    {
                        if (server.HasExited) throw new InvalidOperationException("Der Studio-Server ist beim Start beendet worden. Details: data\\logs\\studio.log");
                        try
                        {
                            var health = Program.Api("studio-health");
                            if (health.ContainsKey("backend_ready") && (bool)health["backend_ready"])
                            {
                                Post(delegate {
                                    ready = true; starting = false; State("Bereit");
                                    tray.ShowBalloonTip(2500, "OpenGym", "Studio lÃ¤uft. Klick auf das Symbol Ã¶ffnet die Web-App.", ToolTipIcon.Info);
                                    if (openWhenReady) { openWhenReady = false; OpenStudio(); }
                                });
                                return;
                            }
                        }
                        catch (WebException) { }
                        Thread.Sleep(500);
                    }
                    if (!closing) throw new TimeoutException("Der Studio-Start dauert lÃ¤nger als 180 Sekunden. Details: data\\logs\\studio.log");
                }
                catch (Exception error) { Program.Log(error.ToString()); Post(delegate { Fail(error.Message); }); }
            });
        }
        private static ProcessStartInfo Hidden(string file, string arguments)
        {
            return new ProcessStartInfo(file, arguments) { WorkingDirectory = Program.Root, UseShellExecute = false,
                CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden, RedirectStandardOutput = true,
                RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        }
        private static Process LoggedProcess(ProcessStartInfo info, string file)
        {
            var process = new Process { StartInfo = info };
            process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) Program.Log(e.Data, file); };
            process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) Program.Log(e.Data, file); };
            process.Start(); process.BeginOutputReadLine(); process.BeginErrorReadLine();
            return process;
        }
        private void ConfigureTailscale()
        {
            try
            {
                lock (gate)
                {
                    if (closing) return;
                    string powershell = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
                    tailscale = LoggedProcess(Hidden(powershell, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File " +
                        Program.Quote(Path.Combine(Program.Root, "inference", "MOSS", "tailscale.ps1"))), "tailscale.log");
                    tree.Attach(tailscale);
                }
                if (!tailscale.WaitForExit(65000)) { tailscale.Kill(); throw new TimeoutException("Tailscale-Start hat das Zeitlimit erreicht."); }
                if (tailscale.ExitCode != 0) throw new InvalidOperationException("Tailscale konnte nicht verbunden werden.");
                Program.Log("Tailscale phone access enabled.");
            }
            catch (Exception error)
            {
                Program.Log("Tailscale: " + error.Message);
                Post(delegate { tray.ShowBalloonTip(5000, "OpenGym", "Studio bleibt lokal erreichbar. Handy-Zugang prÃ¼fen: data\\logs\\tailscale.log", ToolTipIcon.Warning); });
            }
        }
        private void OpenStudio()
        {
            if (closing) return;
            if (!ready) { openWhenReady = true; if (!starting) StartStudio(); return; }
            try { Process.Start(new ProcessStartInfo("http://127.0.0.1:7861/") { UseShellExecute = true }); Program.Log("Opened web app."); }
            catch (Exception error) {
                Program.Log("Browser: " + error.Message);
                tray.ShowBalloonTip(5000,"OpenGym","Bitte http://127.0.0.1:7861/ im Browser Ã¶ffnen.",ToolTipIcon.Warning);
            }
        }
        private void Shutdown()
        {
            if (closing) return;
            closing = true; ready = false; State("Wird beendet â€¦");
            openItem.Enabled = exitItem.Enabled = retryItem.Enabled = false;
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    // Stop waiting requests before the active one, so cancellation cannot advance the queue.
                    lock (gate) { if (server == null || tree == null || server.HasExited) return; }
                    var state = Program.Api("api/state");
                    var job = (Dictionary<string, object>)state["job"];
                    foreach (Dictionary<string, object> queued in (System.Collections.IEnumerable)job["queue"])
                        Program.Api("api/cancel", new { id = (string)queued["id"] });
                    if ((bool)job["active"] && job["id"] != null)
                    {
                        Program.Api("api/cancel", new { id = (string)job["id"] });
                        var deadline = DateTime.UtcNow.AddSeconds(8);
                        do
                        {
                            Thread.Sleep(150);
                            job = (Dictionary<string, object>)Program.Api("api/state")["job"];
                        } while ((bool)job["active"] && DateTime.UtcNow < deadline);
                    }
                    if (!(bool)job["active"]) Program.Api("api/release", new { }, 8000);
                }
                catch (Exception error) { Program.Log("Shutdown cleanup: " + error.Message); }
                finally
                {
                    lock (gate)
                    {
                        if (tree != null) { tree.Dispose(); tree = null; }
                        if (tailscale != null) try { if (!tailscale.HasExited) tailscale.Kill(); } catch (InvalidOperationException) { }
                    }
                    Program.Log("Studio stopped.");
                    try { dispatcher.BeginInvoke((Action)delegate { State("Beendet"); tray.Visible = false; ExitThread(); }); }
                    catch (InvalidOperationException) { }
                }
            });
        }
        private void OnApplicationExit(object sender, EventArgs e) { lock (gate) { if (tree != null) tree.Dispose(); } }
        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                closing = true; timer.Stop(); timer.Dispose();
                tray.Visible = false; tray.Dispose(); menu.Dispose(); icon.Dispose(); dispatcher.Dispose();
                Application.ApplicationExit -= OnApplicationExit;
                Microsoft.Win32.SystemEvents.SessionEnding -= SessionEnding;
                lock (gate) { if (tree != null) tree.Dispose(); }
            }
            base.Dispose(disposing);
        }
    }

    // Windows also closes this handle after a crash, releasing all owned Python/CUDA children.
    internal sealed class ProcessTree : IDisposable
    {
        private IntPtr handle;
        internal ProcessTree()
        {
            handle = CreateJobObject(IntPtr.Zero, null);
            if (handle == IntPtr.Zero) throw new Win32Exception();
            var limits = new ExtendedLimits(); limits.BasicLimitInformation.LimitFlags = 0x2000;
            if (!SetInformationJobObject(handle, 9, ref limits, (uint)Marshal.SizeOf(typeof(ExtendedLimits))))
            { Dispose(); throw new Win32Exception(); }
        }
        internal void Attach(Process process)
        {
            bool member;
            if (!IsProcessInJob(process.Handle, handle, out member) || (!member && !AssignProcessToJobObject(handle, process.Handle)))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "OpenGym-Prozess konnte nicht an den Starter gebunden werden.");
        }
        internal void Adopt(Process root)
        {
            Attach(root);
            var children = new Dictionary<int, int>();
            using (var query = new ManagementObjectSearcher("SELECT ProcessId,ParentProcessId FROM Win32_Process"))
            using (var rows = query.Get())
                foreach (ManagementObject row in rows) children[Convert.ToInt32(row["ProcessId"])] = Convert.ToInt32(row["ParentProcessId"]);
            var parents = new HashSet<int> { root.Id };
            for (int depth = 0; depth < 16; depth++)
            {
                var next = children.Where(p => parents.Contains(p.Value) && !parents.Contains(p.Key)).Select(p => p.Key).ToArray();
                if (next.Length == 0) break;
                foreach (int pid in next)
                {
                    parents.Add(pid);
                    try
                    {
                        using (var child = Process.GetProcessById(pid))
                            if (child.StartTime >= root.StartTime) Attach(child);
                    }
                    catch (ArgumentException) { }
                    catch (InvalidOperationException) { }
                    catch (Win32Exception error) { Program.Log("Child ownership: " + error.Message); }
                }
            }
        }
        public void Dispose() { if (handle != IntPtr.Zero) { CloseHandle(handle); handle = IntPtr.Zero; } }
        [StructLayout(LayoutKind.Sequential)] private struct BasicLimits { public long PerProcessUserTimeLimit, PerJobUserTimeLimit; public uint LimitFlags; public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize; public uint ActiveProcessLimit; public UIntPtr Affinity; public uint PriorityClass, SchedulingClass; }
        [StructLayout(LayoutKind.Sequential)] private struct IoCounters { public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount, ReadTransferCount, WriteTransferCount, OtherTransferCount; }
        [StructLayout(LayoutKind.Sequential)] private struct ExtendedLimits { public BasicLimits BasicLimitInformation; public IoCounters IoInfo; public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed; }
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] private static extern IntPtr CreateJobObject(IntPtr attributes, string name);
        [DllImport("kernel32.dll", SetLastError = true)] private static extern bool SetInformationJobObject(IntPtr job, int kind, ref ExtendedLimits info, uint length);
        [DllImport("kernel32.dll", SetLastError = true)] private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
        [DllImport("kernel32.dll", SetLastError = true)] private static extern bool IsProcessInJob(IntPtr process, IntPtr job, out bool result);
        [DllImport("kernel32.dll")] private static extern bool CloseHandle(IntPtr handle);
    }
}
