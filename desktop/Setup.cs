// Trình cài đặt SửToon: một tệp exe = chương trình này + gói zip của app nối ở cuối tệp (tools/build_installer.py).
// Cuối tệp: [zip][8 byte vị trí bắt đầu zip][8 byte "SUTOONPK"]. Không có gói (bản Uninstall.exe) hoặc chạy với
// /uninstall thì là trình gỡ cài đặt.
// Cài theo từng người dùng (%LOCALAPPDATA%\Programs\SuToon) — không cần quyền quản trị; app ghi dự án, bộ nhớ đệm
// ngay trong thư mục cài nên không đặt trong Program Files. Cài đè bản cũ: giữ nguyên projects/, settings.json,
// cache/, tài nguyên AI tự tạo (chỉ ghi đè tệp của app).
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: System.Reflection.AssemblyTitle("Cài đặt SửToon")]
[assembly: System.Reflection.AssemblyProduct("SửToon")]
[assembly: System.Reflection.AssemblyVersion("__VERSION__.0")]

static class Setup {
    public const string Version = "__VERSION__";
    public const string AppName = "SửToon";
    public const string Exe = "SuToon-Desktop-Portable.exe";
    public const string RegKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\SuToon";
    static readonly byte[] Magic = Encoding.ASCII.GetBytes("SUTOONPK");

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string self = Process.GetCurrentProcess().MainModule.FileName;
        long start = PayloadStart(self);
        bool uninstall = start < 0 || Array.Exists(args, a => a.Equals("/uninstall", StringComparison.OrdinalIgnoreCase));
        if (uninstall) return Uninstaller.Run(self, args);
        if (Array.IndexOf(args, "/silent") >= 0) {   // cài không giao diện: /silent /dir <thư mục> [/noshortcut]
            int k = Array.IndexOf(args, "/dir");
            string dir = k >= 0 && k + 1 < args.Length ? args[k + 1]
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "SuToon");
            try { InstallForm.Install(self, start, Path.GetFullPath(dir), false, Array.IndexOf(args, "/noshortcut") < 0, (t, f) => { }); }
            catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 1; }
            return 0;
        }
        Application.Run(new InstallForm(self, start));
        return 0;
    }

    public static long PayloadStart(string path) {
        try {
            using (var f = File.OpenRead(path)) {
                if (f.Length < 16) return -1;
                f.Seek(-16, SeekOrigin.End);
                var b = new byte[16];
                f.Read(b, 0, 16);
                for (int i = 0; i < 8; i++) if (b[8 + i] != Magic[i]) return -1;
                long s = BitConverter.ToInt64(b, 0);
                return s > 0 && s < f.Length - 16 ? s : -1;
            }
        } catch { return -1; }
    }

    public static void Shortcut(string lnk, string target, string dir, string icon) {
        Directory.CreateDirectory(Path.GetDirectoryName(lnk));
        Type t = Type.GetTypeFromProgID("WScript.Shell");
        object sh = Activator.CreateInstance(t);
        object sc = t.InvokeMember("CreateShortcut", System.Reflection.BindingFlags.InvokeMethod, null, sh, new object[] { lnk });
        Type st = sc.GetType();
        st.InvokeMember("TargetPath", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { target });
        st.InvokeMember("WorkingDirectory", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { dir });
        st.InvokeMember("IconLocation", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { icon + ",0" });
        st.InvokeMember("Description", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { AppName });
        st.InvokeMember("Save", System.Reflection.BindingFlags.InvokeMethod, null, sc, null);
    }

    public static string DesktopLnk { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), AppName + ".lnk"); } }
    public static string MenuLnk { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), AppName + ".lnk"); } }

    // chỉ những mục này thuộc về app: gỡ cài đặt không bao giờ xoá thứ gì khác trong thư mục
    public static readonly string[] Owned = {
        "SuToon-Desktop-Portable.exe", "SuToon-Desktop-Portable.exe.config", "SuToon-Desktop-Portable.exe.old",
        "SuToon-Desktop-Portable.exe.updating", "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll",
        "WebView2Loader.dll", "WebView2-LICENSE.txt", "README.md", "config.yaml", "settings.json", "Uninstall.exe",
        "sutoon", "assets", "tools", "runtime", "cache", "logs", "local_assets", "style_refs" };

    public static bool Running(string dir) {   // app đang mở từ thư mục này: exe bị khoá ghi
        string exe = Path.Combine(dir, Exe);
        if (!File.Exists(exe)) return false;
        try { using (File.Open(exe, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { } return false; }
        catch (IOException) { return true; }
        catch (UnauthorizedAccessException) { return false; }
    }
}

// Đọc một đoạn [start, end) của tệp như một luồng riêng (để ZipArchive mở gói nằm cuối exe)
class SubStream : Stream {
    readonly Stream s; readonly long a, n; long pos;
    public SubStream(Stream s, long start, long length) { this.s = s; a = start; n = length; }
    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return true; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return n; } }
    public override long Position { get { return pos; } set { pos = value; } }
    public override void Flush() { }
    public override int Read(byte[] buf, int off, int count) {
        long left = n - pos;
        if (left <= 0) return 0;
        if (count > left) count = (int)left;
        s.Position = a + pos;
        int r = s.Read(buf, off, count);
        pos += r;
        return r;
    }
    public override long Seek(long o, SeekOrigin origin) {
        pos = origin == SeekOrigin.Begin ? o : origin == SeekOrigin.Current ? pos + o : n + o;
        return pos;
    }
    public override void SetLength(long v) { throw new NotSupportedException(); }
    public override void Write(byte[] b, int o, int c) { throw new NotSupportedException(); }
}

class InstallForm : Form {
    readonly string self; readonly long start;
    readonly TextBox dirBox = new TextBox();
    readonly CheckBox desk = new CheckBox(), run = new CheckBox();
    readonly ProgressBar bar = new ProgressBar();
    readonly Label status = new Label();
    readonly Button go = new Button(), browse = new Button(), cancel = new Button();
    volatile bool busy;

    public InstallForm(string self, long start) {
        this.self = self; this.start = start;
        Text = "Cài đặt " + Setup.AppName + " " + Setup.Version;
        try { Icon = Icon.ExtractAssociatedIcon(self); } catch { }
        Font = new Font("Segoe UI", 9.5f);
        AutoScaleMode = AutoScaleMode.Font;
        FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(560, 300);
        var title = new Label { Text = Setup.AppName + " " + Setup.Version, Font = new Font("Segoe UI", 15f, FontStyle.Bold),
                                Location = new Point(20, 16), AutoSize = true };
        var info = new Label { Text = "Dựng kịch bản thành phim hoạt hình 2D. Sau khi cài, mở SửToon và đăng nhập tài khoản 24Media để dùng.",
                               Location = new Point(22, 54), Size = new Size(520, 40) };
        var dl = new Label { Text = "Thư mục cài đặt:", Location = new Point(22, 100), AutoSize = true };
        string old = null;
        try { using (var k = Registry.CurrentUser.OpenSubKey(Setup.RegKey)) if (k != null) old = k.GetValue("InstallLocation") as string; } catch { }
        dirBox.Text = !string.IsNullOrEmpty(old) ? old
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "SuToon");
        dirBox.Location = new Point(22, 122); dirBox.Size = new Size(420, 26);
        browse.Text = "Chọn…"; browse.Location = new Point(450, 120); browse.Size = new Size(88, 30);
        browse.Click += (s, e) => {
            using (var d = new FolderBrowserDialog { Description = "Chọn thư mục cài SửToon (sẽ tạo thư mục SuToon bên trong nếu cần)" }) {
                if (d.ShowDialog(this) == DialogResult.OK) {
                    string p = d.SelectedPath;
                    if (!File.Exists(Path.Combine(p, Setup.Exe)) && Directory.Exists(p) && Directory.GetFileSystemEntries(p).Length > 0)
                        p = Path.Combine(p, "SuToon");
                    dirBox.Text = p;
                }
            }
        };
        desk.Text = "Tạo lối tắt trên màn hình nền"; desk.Checked = true; desk.Location = new Point(22, 158); desk.AutoSize = true;
        run.Text = "Mở SửToon khi cài xong"; run.Checked = true; run.Location = new Point(22, 184); run.AutoSize = true;
        bar.Location = new Point(22, 216); bar.Size = new Size(516, 18); bar.Maximum = 1000;
        status.Location = new Point(22, 238); status.Size = new Size(516, 20);
        status.Text = old != null ? "Đã có bản cài trước — cài đè giữ nguyên dự án và cài đặt của bạn." : "Cần khoảng 2 GB trống.";
        go.Text = "Cài đặt"; go.Location = new Point(352, 262); go.Size = new Size(96, 30);
        cancel.Text = "Huỷ"; cancel.Location = new Point(456, 262); cancel.Size = new Size(82, 30);
        cancel.Click += (s, e) => Close();
        go.Click += (s, e) => Start();
        AcceptButton = go;
        Controls.AddRange(new Control[] { title, info, dl, dirBox, browse, desk, run, bar, status, go, cancel });
        FormClosing += (s, e) => { if (busy) e.Cancel = true; };
    }

    void Start() {
        string dir;
        try { dir = Path.GetFullPath(Environment.ExpandEnvironmentVariables(dirBox.Text.Trim())); }
        catch { MessageBox.Show(this, "Thư mục cài đặt không hợp lệ.", Text); return; }
        // thư mục có sẵn đồ khác (không phải bản SửToon cũ): cài vào thư mục con SuToon cho gọn, dễ gỡ
        if (Directory.Exists(dir) && !File.Exists(Path.Combine(dir, Setup.Exe)) && Directory.GetFileSystemEntries(dir).Length > 0) {
            dir = Path.Combine(dir, "SuToon");
            dirBox.Text = dir;
        }
        if (Setup.Running(dir)) {
            MessageBox.Show(this, "SửToon đang mở từ thư mục này. Hãy tắt SửToon rồi bấm Cài đặt lại.", Text,
                            MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        busy = true;
        foreach (Control c in new Control[] { go, browse, dirBox, desk, cancel }) c.Enabled = false;
        bool mkDesk = desk.Checked;
        var th = new Thread(() => {
            string err = null;
            try { Install(self, start, dir, mkDesk, true, Say); } catch (Exception ex) { err = ex.Message; }
            BeginInvoke((Action)(() => Done(dir, err)));
        });
        th.IsBackground = true;
        th.Start();
    }

    void Say(string t, double frac) {
        BeginInvoke((Action)(() => { status.Text = t; bar.Value = Math.Max(0, Math.Min(1000, (int)(frac * 1000))); }));
    }

    public static void Install(string self, long start, string dir, bool mkDesk, bool register, Action<string, double> Say) {
        Directory.CreateDirectory(dir);
        string full = Path.GetFullPath(dir).TrimEnd('\\') + "\\";
        using (var f = new FileStream(self, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
        using (var zip = new ZipArchive(new SubStream(f, start, f.Length - 16 - start), ZipArchiveMode.Read)) {
            long total = 0, done = 0;
            foreach (var e in zip.Entries) total += e.Length;
            var buf = new byte[1 << 20];
            int i = 0;
            foreach (var e in zip.Entries) {
                string rel = e.FullName.Replace('/', '\\');
                if (rel.StartsWith("SuToon\\")) rel = rel.Substring(7);
                if (rel.Length == 0 || rel.EndsWith("\\")) continue;
                string dst = Path.GetFullPath(Path.Combine(dir, rel));
                if (!dst.StartsWith(full, StringComparison.OrdinalIgnoreCase)) continue;   // không ghi ra ngoài thư mục cài
                if (rel.Equals("projects\\README.txt", StringComparison.OrdinalIgnoreCase) && File.Exists(dst)) continue;
                Directory.CreateDirectory(Path.GetDirectoryName(dst));
                string tmp = dst + ".setup-tmp";
                using (var src = e.Open())
                using (var o = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16)) {
                    int r;
                    while ((r = src.Read(buf, 0, buf.Length)) > 0) { o.Write(buf, 0, r); done += r; }
                }
                if (File.Exists(dst)) File.Delete(dst);
                File.Move(tmp, dst);
                if (++i % 40 == 0) Say("Đang chép tệp… " + (done * 100 / Math.Max(1, total)) + "%", (double)done / Math.Max(1, total));
            }
        }
        Say("Đang tạo lối tắt…", 1.0);
        string exe = Path.Combine(dir, Setup.Exe);
        // trình gỡ cài đặt = phần chương trình của tệp này (không kèm gói)
        string un = Path.Combine(dir, "Uninstall.exe");
        using (var f = File.OpenRead(self))
        using (var o = File.Create(un)) {
            var b = new byte[1 << 16]; long left = start; int r;
            while (left > 0 && (r = f.Read(b, 0, (int)Math.Min(b.Length, left))) > 0) { o.Write(b, 0, r); left -= r; }
        }
        if (!register) return;
        try { Setup.Shortcut(Setup.MenuLnk, exe, dir, exe); } catch { }
        if (mkDesk) { try { Setup.Shortcut(Setup.DesktopLnk, exe, dir, exe); } catch { } }
        using (var k = Registry.CurrentUser.CreateSubKey(Setup.RegKey)) {
            k.SetValue("DisplayName", Setup.AppName);
            k.SetValue("DisplayVersion", Setup.Version);
            k.SetValue("Publisher", Setup.AppName);
            k.SetValue("InstallLocation", dir);
            k.SetValue("DisplayIcon", exe);
            k.SetValue("UninstallString", "\"" + un + "\" /uninstall");
            k.SetValue("NoModify", 1, RegistryValueKind.DWord);
            k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            k.SetValue("EstimatedSize", 2000000, RegistryValueKind.DWord);
        }
    }

    void Done(string dir, string err) {
        busy = false;
        if (err != null) {
            status.Text = "Lỗi: " + err;
            MessageBox.Show(this, "Cài đặt chưa xong:\n" + err + "\n\nKiểm tra dung lượng ổ đĩa / quyền ghi thư mục rồi thử lại.",
                            Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
            foreach (Control c in new Control[] { go, browse, dirBox, desk, cancel }) c.Enabled = true;
            return;
        }
        bar.Value = 1000;
        status.Text = "Đã cài xong vào " + dir;
        if (run.Checked) {
            try { Process.Start(new ProcessStartInfo(Path.Combine(dir, Setup.Exe)) { WorkingDirectory = dir, UseShellExecute = true }); } catch { }
        } else {
            MessageBox.Show(this, "Đã cài xong SửToon. Mở từ lối tắt trên màn hình nền hoặc menu Start.", Text);
        }
        Close();
    }
}

static class Uninstaller {
    public static int Run(string self, string[] args) {
        string dir = null;
        for (int i = 0; i < args.Length - 1; i++) if (args[i] == "/dir") dir = args[i + 1];
        if (dir == null) {
            try { using (var k = Registry.CurrentUser.OpenSubKey(Setup.RegKey)) if (k != null) dir = k.GetValue("InstallLocation") as string; } catch { }
            if (string.IsNullOrEmpty(dir)) dir = Path.GetDirectoryName(self);
        }
        dir = Path.GetFullPath(dir).TrimEnd('\\');
        // đang chạy từ trong thư mục cài: chép ra thư mục tạm rồi chạy bản chép để xoá được cả tệp này
        if (Path.GetDirectoryName(self).TrimEnd('\\').Equals(dir, StringComparison.OrdinalIgnoreCase)) {
            string tmp = Path.Combine(Path.GetTempPath(), "SuToon-Uninstall-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".exe");
            File.Copy(self, tmp, true);
            Process.Start(new ProcessStartInfo(tmp, "/uninstall /dir \"" + dir + "\"") { UseShellExecute = false });
            return 0;
        }
        if (!File.Exists(Path.Combine(dir, Setup.Exe))) {
            MessageBox.Show("Không tìm thấy SửToon trong " + dir, "Gỡ cài đặt SửToon");
            return 1;
        }
        var keep = MessageBox.Show("Gỡ SửToon khỏi máy?\n\nThư mục: " + dir +
            "\n\nBấm Yes: gỡ app nhưng GIỮ LẠI các dự án (thư mục projects).\nBấm No: xoá hết, kể cả dự án.\nBấm Cancel: không gỡ.",
            "Gỡ cài đặt SửToon", MessageBoxButtons.YesNoCancel, MessageBoxIcon.Question);
        if (keep == DialogResult.Cancel) return 0;
        while (Setup.Running(dir)) {
            if (MessageBox.Show("SửToon đang mở. Hãy tắt SửToon rồi bấm OK.", "Gỡ cài đặt SửToon",
                                MessageBoxButtons.OKCancel, MessageBoxIcon.Warning) == DialogResult.Cancel) return 0;
        }
        int fail = 0;
        var names = new System.Collections.Generic.List<string>(Setup.Owned);
        if (keep == DialogResult.No) names.Add("projects");
        foreach (string name in names) {
            string e = Path.Combine(dir, name);
            if (!File.Exists(e) && !Directory.Exists(e)) continue;
            try {
                if (Directory.Exists(e)) Directory.Delete(e, true); else File.Delete(e);
            } catch { fail++; }
        }
        if (keep == DialogResult.No) { try { Directory.Delete(dir, false); } catch { } }
        foreach (string l in new[] { Setup.DesktopLnk, Setup.MenuLnk }) { try { if (File.Exists(l)) File.Delete(l); } catch { } }
        try { Registry.CurrentUser.DeleteSubKeyTree(Setup.RegKey, false); } catch { }
        MessageBox.Show(fail == 0 ? "Đã gỡ SửToon." + (keep == DialogResult.Yes ? "\nDự án vẫn còn trong " + Path.Combine(dir, "projects") : "")
                                  : "Đã gỡ SửToon, còn " + fail + " mục không xoá được (đang được dùng) trong " + dir + ".",
                        "Gỡ cài đặt SửToon");
        // xoá chính bản chép tạm này sau khi thoát
        try {
            Process.Start(new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del /q \"" + self + "\"")
                          { CreateNoWindow = true, UseShellExecute = false, WindowStyle = ProcessWindowStyle.Hidden });
        } catch { }
        return 0;
    }
}
