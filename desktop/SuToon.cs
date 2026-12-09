using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyTitle("SửToon Desktop")]
[assembly: System.Reflection.AssemblyProduct("SửToon")]
[assembly: System.Reflection.AssemblyDescription("SửToon - dựng phim hoạt hình lịch sử")]
[assembly: System.Reflection.AssemblyVersion("1.0.17.0")]

static class Program {
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        string smoke = null; bool afterUpdate = false;
        foreach (string arg in args) {
            if (arg.StartsWith("--smoke-test=")) smoke = Path.GetFullPath(arg.Substring(13));
            if (arg == "--after-update") afterUpdate = true;
        }
        string key; using (var h = SHA256.Create()) key = BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(root.ToLowerInvariant()))).Replace("-", "").Substring(0, 24);
        bool owns; using (var mutex = new Mutex(true, "Local\\SuToonDesktop-" + key, out owns)) {
            if (!owns && afterUpdate) {
                // mở lại sau khi cập nhật: chờ cửa sổ cũ đóng hẳn
                try { owns = mutex.WaitOne(60000); } catch (AbandonedMutexException) { owns = true; }
                if (owns) Thread.Sleep(800);
            }
            if (!owns) { MessageBox.Show("SửToon đang mở. Hãy chuyển về cửa sổ ứng dụng hiện tại.", "SửToon"); return; }
            try { Application.Run(new StudioWindow(root, smoke)); }
            catch (Exception ex) { MessageBox.Show("Không mở được SửToon:\n" + ex.Message, "SửToon", MessageBoxButtons.OK, MessageBoxIcon.Error); Environment.ExitCode = 1; }
        }
    }
}

sealed class StudioWindow : Form {
    static readonly Color Bar = Color.FromArgb(38, 32, 27), Gold = Color.FromArgb(217, 164, 65), Muted = Color.FromArgb(168, 154, 135);
    readonly string root, smoke;
    readonly Label status = new Label();
    readonly Panel host = new Panel();
    WebView2 view; Process backend; IntPtr job = IntPtr.Zero;
    StreamWriter log; readonly object logLock = new object();
    string address, token; bool shuttingDown, ready, allowClose;
    readonly System.Windows.Forms.Timer updateTimer = new System.Windows.Forms.Timer();
    string notifiedVersion;

    public StudioWindow(string root, string smoke) {
        this.root = root; this.smoke = smoke;
        Text = "SửToon · Dựng phim hoạt hình lịch sử"; Width = 1440; Height = 900; MinimumSize = new Size(1080, 680);
        StartPosition = FormStartPosition.CenterScreen; BackColor = Color.FromArgb(27, 23, 20);
        WindowState = FormWindowState.Maximized;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        var bar = new Panel { Dock = DockStyle.Top, Height = 46, BackColor = Bar };
        var line = new Panel { Dock = DockStyle.Top, Height = 2, BackColor = Gold };
        var brand = new Label { Text = "SỬTOON", ForeColor = Gold, Font = new Font("Segoe UI", 14, FontStyle.Bold), AutoSize = true, Location = new Point(16, 9) };
        status.Text = "Đang khởi động…"; status.ForeColor = Muted; status.AutoSize = true; status.Location = new Point(120, 15);
        bar.Controls.Add(brand); bar.Controls.Add(status);
        bar.Controls.Add(BarButton("Cập nhật", delegate { OpenUpdates(false); }));
        bar.Controls.Add(BarButton("Thư mục dữ liệu", delegate { Explore(root); }));
        bar.Controls.Add(BarButton("Thư mục dự án", delegate { Directory.CreateDirectory(Path.Combine(root, "projects")); Explore(Path.Combine(root, "projects")); }));
        bar.Controls.Add(BarButton("Tải lại", delegate { if (view != null && ready) view.CoreWebView2.Reload(); }));
        host.Dock = DockStyle.Fill; Controls.Add(host); Controls.Add(line); Controls.Add(bar);
        updateTimer.Interval = 4 * 60 * 60 * 1000;
        updateTimer.Tick += async delegate { await CheckUpdates(); };
        Shown += async delegate { await StartStudio(); };
        FormClosing += ClosingStudio; FormClosed += delegate { Cleanup(); };
        if (smoke != null) { Opacity = .01; ShowInTaskbar = false; WindowState = FormWindowState.Normal; }
    }

    Button BarButton(string text, EventHandler click) {
        var b = new Button { Text = text, Dock = DockStyle.Right, Width = 130, FlatStyle = FlatStyle.Flat, ForeColor = Color.FromArgb(239, 229, 214), Cursor = Cursors.Hand };
        b.FlatAppearance.BorderSize = 0; b.FlatAppearance.MouseOverBackColor = Color.FromArgb(64, 53, 44); b.Click += click; return b;
    }
    static string Quote(string v) { return "\"" + v.Replace("\"", "\\\"") + "\""; }
    static void Explore(string path) { Process.Start(new ProcessStartInfo("explorer.exe", Quote(path)) { UseShellExecute = true }); }

    async Task StartStudio() {
        try {
            string python = Path.Combine(root, "runtime", "python", "python.exe");
            if (!File.Exists(python)) throw new Exception("Thiếu Python portable (runtime\\python). Hãy giữ nguyên thư mục ứng dụng.");
            if (!Directory.Exists(Path.Combine(root, "sutoon"))) throw new Exception("Thiếu thư mục sutoon cạnh file ứng dụng.");
            try { CoreWebView2Environment.GetAvailableBrowserVersionString(); }
            catch { throw new Exception("Máy chưa có Microsoft Edge WebView2 Runtime. Cài từ https://go.microsoft.com/fwlink/p/?LinkId=2124703 rồi mở lại."); }
            Directory.CreateDirectory(Path.Combine(root, "logs"));
            log = new StreamWriter(Path.Combine(root, "logs", "desktop.log"), true, new UTF8Encoding(false)); log.AutoFlush = true;
            log.WriteLine("---- " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " mở SửToon");
            var sock = new TcpListener(IPAddress.Loopback, 0); sock.Start(); int port = ((IPEndPoint)sock.LocalEndpoint).Port; sock.Stop();
            address = "http://127.0.0.1:" + port;
            byte[] bytes = new byte[32]; using (var rnd = RandomNumberGenerator.Create()) rnd.GetBytes(bytes);
            token = BitConverter.ToString(bytes).Replace("-", "");
            var start = new ProcessStartInfo(python, "-X utf8 -m sutoon.server --port " + port) {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            start.EnvironmentVariables.Remove("PYTHONHOME"); start.EnvironmentVariables.Remove("PYTHONPATH");
            start.EnvironmentVariables["PYTHONUTF8"] = "1"; start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            start.EnvironmentVariables["SUTOON_DESKTOP_TOKEN"] = token;
            start.EnvironmentVariables["SUTOON_ROOT"] = root;
            start.EnvironmentVariables["SUTOON_FFMPEG"] = Path.Combine(root, "runtime", "ffmpeg");
            start.EnvironmentVariables["PATH"] = Path.Combine(root, "runtime", "ffmpeg") + ";" + start.EnvironmentVariables["PATH"];
            job = Native.MakeJob();   // đóng app -> backend và mọi tiến trình dựng con đều dừng theo
            backend = new Process { StartInfo = start, EnableRaisingEvents = true };
            backend.OutputDataReceived += LogLine; backend.ErrorDataReceived += LogLine;
            backend.Start();
            if (!Native.AssignProcessToJobObject(job, backend.Handle)) throw new Exception("Không quản lý được tiến trình xử lý của ứng dụng.");
            backend.BeginOutputReadLine(); backend.BeginErrorReadLine();
            status.Text = "Đang khởi động bộ dựng… (lần đầu có thể mất vài phút để vẽ kho tài nguyên)";
            var deadline = DateTime.UtcNow.AddSeconds(600);
            while (DateTime.UtcNow < deadline && !shuttingDown) {
                if (backend.HasExited) throw new Exception("Bộ xử lý không khởi động được. Xem logs\\desktop.log trong thư mục ứng dụng.");
                try { if ((await Backend("/__desktop__/status")).Contains("\"ready\":true")) { ready = true; break; } } catch { }
                await Task.Delay(300);
            }
            if (shuttingDown) return;
            if (!ready) throw new Exception("Khởi động quá thời gian. Xem logs\\desktop.log.");
            status.Text = "Đang mở giao diện…";
            view = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(27, 23, 20) }; host.Controls.Add(view);
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(root, "runtime", "desktop-webview"));
            await view.EnsureCoreWebView2Async(env);
            var st = view.CoreWebView2.Settings;
            st.AreDevToolsEnabled = false; st.AreDefaultContextMenusEnabled = false; st.IsStatusBarEnabled = false; st.IsZoomControlEnabled = true;
            view.CoreWebView2.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) {
                Uri u; if (Uri.TryCreate(e.Uri, UriKind.Absolute, out u) && u.GetLeftPart(UriPartial.Authority) == address) return;
                e.Cancel = true; OpenExternal(e.Uri);
            };
            view.CoreWebView2.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; OpenExternal(e.Uri); };
            view.CoreWebView2.NavigationCompleted += delegate { status.Text = "Sẵn sàng · dữ liệu lưu tại " + root; };
            view.CoreWebView2.WebMessageReceived += OnMessage;
            await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync("window.sutoonHost = { desktop: true };");
            view.CoreWebView2.Navigate(address + "/");
            if (smoke != null) await SmokeTest();
            else { updateTimer.Start(); await Task.Delay(4000); await CheckUpdates(); }
        } catch (Exception ex) {
            if (shuttingDown) return;
            status.Text = "Không khởi động được ứng dụng";
            if (smoke != null) { File.WriteAllText(smoke, "ERROR: " + ex, Encoding.UTF8); Environment.ExitCode = 1; allowClose = true; Close(); }
            else MessageBox.Show(this, ex.Message, "SửToon", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    // ---------------------------------------------------------------- lệnh từ giao diện: sutoon:<lệnh>|<dự án>
    void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e) {
        Uri u; if (!Uri.TryCreate(e.Source, UriKind.Absolute, out u) || u.GetLeftPart(UriPartial.Authority) != address) return;
        string msg; try { msg = e.TryGetWebMessageAsString(); } catch { return; }
        if (msg == "sutoon:restart-after-update") { BeginInvoke((Action)RestartAfterUpdate); return; }
        string[] parts = msg.Split(new[] { '|' }, 2);
        if (parts.Length < 2) return;
        string dir = ProjectDir(parts[1]);
        if (dir == null) return;
        string film = Path.Combine(dir, "final.mp4");
        string thumb = Path.Combine(dir, "thumbnail.jpg");
        BeginInvoke((Action)delegate {
            try {
                switch (parts[0]) {
                    case "sutoon:open-folder": Explore(dir); break;
                    case "sutoon:open-thumb":
                        if (File.Exists(thumb)) Process.Start(new ProcessStartInfo("explorer.exe", "/select," + Quote(thumb)) { UseShellExecute = true });
                        break;
                    case "sutoon:save-thumb":
                        if (!File.Exists(thumb)) return;
                        using (var dlg = new SaveFileDialog { Title = "Lưu thumbnail", Filter = "Ảnh JPEG|*.jpg", FileName = parts[1] + "_thumbnail.jpg", OverwritePrompt = true }) {
                            if (dlg.ShowDialog(this) != DialogResult.OK) return;
                            File.Copy(thumb, dlg.FileName, true);
                            Process.Start(new ProcessStartInfo("explorer.exe", "/select," + Quote(dlg.FileName)) { UseShellExecute = true });
                        }
                        break;
                    case "sutoon:open-video":
                        if (File.Exists(film)) Process.Start(new ProcessStartInfo(film) { UseShellExecute = true });
                        break;
                    case "sutoon:save-video":
                        if (!File.Exists(film)) return;
                        using (var dlg = new SaveFileDialog { Title = "Lưu phim", Filter = "Video MP4|*.mp4", FileName = parts[1] + ".mp4", OverwritePrompt = true }) {
                            if (dlg.ShowDialog(this) != DialogResult.OK) return;
                            File.Copy(film, dlg.FileName, true);
                            Process.Start(new ProcessStartInfo("explorer.exe", "/select," + Quote(dlg.FileName)) { UseShellExecute = true });
                        }
                        break;
                }
            } catch (Exception ex) { MessageBox.Show(this, ex.Message, "SửToon", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
        });
    }
    string ProjectDir(string name) {
        if (string.IsNullOrWhiteSpace(name) || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || name.Contains("..")) return null;
        string projects = Path.GetFullPath(Path.Combine(root, "projects"));
        string dir = Path.GetFullPath(Path.Combine(projects, name));
        return dir.StartsWith(projects + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) && Directory.Exists(dir) ? dir : null;
    }

    // ---------------------------------------------------------------- cập nhật (giống StoryToon: GitHub Releases)
    void OpenUpdates(bool install) {
        if (view == null || !ready) return;
        view.CoreWebView2.ExecuteScriptAsync("window.sutoonUpdate && window.sutoonUpdate." + (install ? "start()" : "open()"));
    }
    async Task CheckUpdates() {
        try {
            var result = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(await Backend("/__desktop__/updates", 20000));
            string version = Convert.ToString(result["version"]);
            if (shuttingDown || !Convert.ToBoolean(result["available"]) || version == notifiedVersion) return;
            notifiedVersion = version;
            string notes = result.ContainsKey("notes") ? Convert.ToString(result["notes"]) : "";
            if (notes.Length > 1200) notes = notes.Substring(0, 1200) + "…";
            string text = "Có bản cập nhật SửToon " + version + "." + (notes.Length > 0 ? "\n\nNội dung thay đổi:\n" + notes : "") +
                          "\n\nCập nhật ngay? App sẽ tự tải, cài đặt và khởi động lại. Dự án, cài đặt và tài khoản được giữ nguyên.";
            if (MessageBox.Show(this, text, "Cập nhật SửToon", MessageBoxButtons.YesNo, MessageBoxIcon.Information) == DialogResult.Yes) OpenUpdates(true);
        } catch { /* cập nhật không bao giờ được chặn việc mở app */ }
    }
    bool restarting;
    async void RestartAfterUpdate() {
        if (restarting || shuttingDown) return;
        // chỉ khởi động lại khi backend thực sự đã cài xong bản mới
        try { if (!(await Backend("/__desktop__/update-state")).Contains("\"state\":\"done\"")) return; } catch { return; }
        restarting = true;
        string exe = Path.Combine(root, "SuToon-Desktop-Portable.exe");
        if (!File.Exists(exe)) exe = Application.ExecutablePath;
        try { Process.Start(new ProcessStartInfo(exe, "--after-update") { UseShellExecute = false, WorkingDirectory = root }); }
        catch (Exception ex) {
            restarting = false;
            MessageBox.Show(this, "Đã cài bản mới nhưng không tự mở lại được (" + ex.Message + "). Hãy mở lại SửToon.", "SửToon");
        }
        allowClose = true; Close();
    }

    void LogLine(object sender, DataReceivedEventArgs a) { if (a.Data == null) return; lock (logLock) { if (log != null) log.WriteLine(a.Data); } }
    async Task<string> Backend(string path, int timeout = 10000) {
        var req = (HttpWebRequest)WebRequest.Create(address + path);
        req.Proxy = null; req.Headers["X-Sutoon-Desktop"] = token; req.Timeout = timeout; req.ReadWriteTimeout = timeout;
        return await Task.Run(delegate { using (var r = req.GetResponse()) using (var rd = new StreamReader(r.GetResponseStream())) return rd.ReadToEnd(); });
    }
    void OpenExternal(string value) { Uri u; if (Uri.TryCreate(value, UriKind.Absolute, out u) && (u.Scheme == "https" || u.Scheme == "http")) Process.Start(new ProcessStartInfo(u.AbsoluteUri) { UseShellExecute = true }); }

    async Task SmokeTest() {
        // --smoke-test=<file>: chờ giao diện hiện đủ (lưới shot hoặc ô kịch bản), chụp ảnh cửa sổ rồi đóng
        var deadline = DateTime.UtcNow.AddSeconds(90);
        while (DateTime.UtcNow < deadline && !shuttingDown) {
            string ok = await view.CoreWebView2.ExecuteScriptAsync("!!(window.sutoonHost && document.querySelector('#script') && document.body.innerText.includes('Xuất phim') && document.querySelectorAll('.srow').length > 0)");
            if (ok == "true") {
                await Task.Delay(2500);
                using (var fs = File.Create(Path.ChangeExtension(smoke, ".png"))) await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, fs);
                File.WriteAllText(smoke, await Backend("/__desktop__/status"), Encoding.UTF8);
                allowClose = true; Close(); return;
            }
            await Task.Delay(500);
        }
        throw new Exception("Giao diện chưa hiện đủ trong cửa sổ desktop.");
    }

    async void ClosingStudio(object sender, FormClosingEventArgs e) {
        if (allowClose || shuttingDown || !ready) { shuttingDown = true; return; }
        e.Cancel = true;
        bool busy = false;
        try { busy = (await Backend("/__desktop__/status")).Contains("\"busy\":true"); } catch { }
        if (busy && MessageBox.Show(this, "SửToon đang dựng phim. Đóng bây giờ sẽ dừng việc dựng. Bạn muốn đóng?", "SửToon", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        allowClose = true; Close();
    }
    void Cleanup() {
        shuttingDown = true;
        updateTimer.Stop(); updateTimer.Dispose();
        if (view != null) { view.Dispose(); view = null; }
        if (backend != null) { try { if (!backend.HasExited) backend.Kill(); backend.WaitForExit(5000); } catch { } backend.Dispose(); }
        if (job != IntPtr.Zero) { Native.CloseHandle(job); job = IntPtr.Zero; }
        lock (logLock) { if (log != null) { log.Dispose(); log = null; } }
    }
}

static class Native {
    [StructLayout(LayoutKind.Sequential)] struct BasicLimits { public long PerProcessUserTimeLimit, PerJobUserTimeLimit; public uint LimitFlags; public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize; public uint ActiveProcessLimit; public UIntPtr Affinity; public uint PriorityClass, SchedulingClass; }
    [StructLayout(LayoutKind.Sequential)] struct IoCounters { public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount, ReadTransferCount, WriteTransferCount, OtherTransferCount; }
    [StructLayout(LayoutKind.Sequential)] struct ExtendedLimits { public BasicLimits BasicLimitInformation; public IoCounters IoInfo; public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed; }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr attributes, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int info, IntPtr data, uint length);
    [DllImport("kernel32.dll", SetLastError = true)] public static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr handle);
    public static IntPtr MakeJob() {
        IntPtr job = CreateJobObject(IntPtr.Zero, null); if (job == IntPtr.Zero) throw new Exception("Không tạo được phiên ứng dụng.");
        var limits = new ExtendedLimits(); limits.BasicLimitInformation.LimitFlags = 0x2000;   // KILL_ON_JOB_CLOSE
        int size = Marshal.SizeOf(limits); IntPtr data = Marshal.AllocHGlobal(size);
        try { Marshal.StructureToPtr(limits, data, false); if (!SetInformationJobObject(job, 9, data, (uint)size)) { CloseHandle(job); throw new Exception("Không đặt được vòng đời bộ xử lý."); } }
        finally { Marshal.FreeHGlobal(data); }
        return job;
    }
}
