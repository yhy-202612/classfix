using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace EveTechSetup
{
    internal sealed class Setup : Form
    {
        private readonly CheckBox goose = new CheckBox();
        private readonly CheckBox lightweight = new CheckBox();
        private readonly TextBox folder = new TextBox();
        private readonly ProgressBar meter = new ProgressBar();
        private readonly Button browse, proceed, secondary;
        private readonly Label status;
        private readonly Label lightHint;
        private readonly string local = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, Download.Archive);
        private string parent = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs");
        private string installed;
        private string existingInstall;
        private CancellationTokenSource cancel;
        private static readonly Color Ink = Color.FromArgb(35, 36, 41);
        private static readonly Color Muted = Color.FromArgb(85, 88, 98);

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Setup());
        }

        private T Add<T>(T view, int x, int y, int w, int h) where T : Control
        {
            view.SetBounds(x, y, w, h);
            Controls.Add(view);
            return view;
        }

        private Label Copy(string text, int y, int h, float size, bool strong = false)
        {
            return Add(new Label { Text = text, ForeColor = strong ? Ink : Muted, UseMnemonic = false,
                TextAlign = ContentAlignment.MiddleLeft,
                Font = new Font(Font.FontFamily, size, strong ? FontStyle.Bold : FontStyle.Regular) },
                28, y, 488, h);
        }

        private Button ActionButton(string text, int x, int y, int w, EventHandler clicked, bool primary = false)
        {
            var item = Add(new Button { Text = text, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                BackColor = primary ? Ink : Color.White, ForeColor = primary ? Color.White : Ink },
                x, y, w, 38);
            item.FlatAppearance.BorderColor = primary ? Ink : Color.FromArgb(215, 216, 221);
            item.Click += clicked;
            return item;
        }

        private static Font InterfaceFont()
        {
            // GDI+ silently substitutes a Latin-only family if the requested CJK font is missing.
            string[] preferred = { "Microsoft YaHei UI", "Microsoft YaHei", "微软雅黑", "Noto Sans CJK SC",
                                   "Noto Sans CJK JP", "Source Han Sans SC", "SimHei", "SimSun" };
            foreach (var name in preferred)
            {
                try
                {
                    using (var family = new FontFamily(name))
                        return new Font(family.Name, 10);
                }
                catch (ArgumentException) { }
            }
            return new Font(SystemFonts.MessageBoxFont.FontFamily, 10);
        }

        internal Setup()
        {
            SuspendLayout();
            Font = InterfaceFont();
            AutoScaleDimensions = new SizeF(96, 96);
            AutoScaleMode = AutoScaleMode.Dpi;
            Text = "EveTech 下载器";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            ClientSize = new Size(544, 464);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(247, 247, 249);
            ForeColor = Ink;
            Copy("EveTech", 18, 42, 20, true);
            Copy("版本 " + Release.Version + "    ·    Windows x64    ·    " +
                 (Release.Size / 1048576d).ToString("F1") + " MB", 62, 24, 9.5f);
            Copy("主程序  +  Equalizer APO 安装程序", 103, 28, 11, true);
            Copy("整机音效需在「声音诊断」中确认安装，并选择播放设备。", 133, 24, 9.5f);
            goose.Text = "同时下载 Desktop Goose  v0.31";
            goose.Checked = true;
            goose.Cursor = Cursors.Hand;
            Add(goose, 29, 160, 346, 28);
            var link = Add(new LinkLabel { Text = "作者主页 ↗", LinkColor = Muted,
                TextAlign = ContentAlignment.MiddleRight }, 383, 160, 132, 28);
            link.Click += delegate { Open("https://samperson.itch.io/desktop-goose"); };
            Copy("从作者的 itch.io 下载约 4 MB，随后可在「模块列表 → 桌鹅」启用。", 186, 22, 9.5f);
            lightweight.Text = "轻量版（不装液态玻璃界面 / 桌鹅 / 桌面壁纸）";
            lightweight.Cursor = Cursors.Hand;
            Add(lightweight, 29, 210, 488, 28);
            lightHint = Copy("已选轻量版：跳过 WebView 玻璃界面、桌鹅和桌面壁纸，约少装 4.5 MB。", 238, 22, 9.5f);
            lightHint.Visible = false;
            lightweight.CheckedChanged += delegate
            {
                if (lightweight.Checked)
                {
                    goose.Checked = false;
                    goose.Enabled = false;
                }
                else if (installed == null && cancel == null)
                {
                    goose.Enabled = true;
                }
                lightHint.Visible = lightweight.Checked;
            };
            Copy("保存位置", 260, 22, 10, true);
            folder.ReadOnly = true;
            folder.BackColor = Color.White;
            folder.Text = Download.Destination(parent);
            existingInstall = ExistingInstall(parent);
            Add(folder, 30, 284, 382, 30);
            browse = ActionButton("更改…", 424, 277, 92, Choose);
            Add(meter, 29, 326, 486, 9);
            status = Copy(File.Exists(local) ? "将校验并使用下载器旁的完整 ZIP。" : "已有目录会保留，新版本将放入单独的文件夹。", 340, 50, 9.5f);
            secondary = ActionButton("退出", 272, 398, 100, StopOrOpen);
            proceed = ActionButton("开始下载", 384, 398, 132, Start, true);
            AcceptButton = proceed;
            if (existingInstall != null)
            {
                folder.Text = existingInstall;
                status.Text = "检测到已有 EveTech 安装。可打开它，或通过“更改…”选择空目录安装新副本。";
                secondary.Text = "打开已安装版";
                proceed.Text = "选择新目录安装";
                proceed.Enabled = false;
            }
            FormClosing += delegate(object sender, FormClosingEventArgs e)
            {
                if (cancel != null && e.CloseReason == CloseReason.UserClosing)
                {
                    e.Cancel = true;
                    Cancel();
                }
            };
            ResumeLayout(true);
        }

        private static string ExistingInstall(string parent)
        {
            string exe = Path.Combine(parent, "EveTech", "EveTech.exe");
            return File.Exists(exe) ? Path.GetDirectoryName(exe) : null;
        }

        private static void Open(string path)
        {
            try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
            catch (Exception ex) { MessageBox.Show(ex.Message, "无法打开"); }
        }

        private void Choose(object sender, EventArgs e)
        {
            using (var dialog = new FolderBrowserDialog { Description = "选择存放 EveTech 文件夹的位置", SelectedPath = parent })
            {
                if (dialog.ShowDialog(this) != DialogResult.OK) return;
                parent = dialog.SelectedPath;
                existingInstall = ExistingInstall(parent);
                folder.Text = existingInstall ?? Download.Destination(parent);
                if (existingInstall != null)
                {
                    status.Text = "此位置已有 EveTech。选择“打开已安装版”或再选一个新目录安装；不会覆盖旧版本。";
                    secondary.Text = "打开已安装版";
                    proceed.Text = "选择新目录安装";
                    proceed.Enabled = false;
                }
                else
                {
                    status.Text = "将安装到新目录，现有 EveTech 安装与数据会保留。";
                    secondary.Text = "退出";
                    proceed.Text = "开始下载";
                    proceed.Enabled = true;
                }
            }
        }

        private void Cancel()
        {
            secondary.Enabled = false;
            status.Text = "正在取消并清理临时文件…";
            cancel.Cancel();
        }

        private void StopOrOpen(object sender, EventArgs e)
        {
            if (cancel != null) { Cancel(); return; }
            string path = installed ?? existingInstall;
            if (path != null)
            {
                Open(Path.Combine(path, "EveTech.exe"));
                Close();
            }
            else Close();
        }

        private async void Start(object sender, EventArgs e)
        {
            if (installed != null) { Open(Path.Combine(installed, "EveTech.exe")); return; }
            if (existingInstall != null)
            {
                MessageBox.Show(this, "请先打开已有版本，或通过“更改…”选择空目录。现有安装不会被覆盖。",
                                "已有 EveTech", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            bool light = lightweight.Checked, include = goose.Checked && !light, ready = false;
            cancel = new CancellationTokenSource();
            var token = cancel.Token;
            lightweight.Enabled = goose.Enabled = browse.Enabled = proceed.Enabled = false;
            proceed.Text = "正在准备";
            secondary.Text = "取消";
            meter.Style = ProgressBarStyle.Continuous;
            meter.Value = 0;
            status.Text = "正在准备文件…";
            try
            {
                installed = await Task.Run(() => Download.Install(parent, local, include, light, (percent, text) =>
                {
                    BeginInvoke((Action)delegate {
                        if (cancel == null || token.IsCancellationRequested) return;
                        if (percent < 0)
                        {
                            meter.Style = ProgressBarStyle.Marquee;
                        }
                        else
                        {
                            meter.Style = ProgressBarStyle.Continuous;
                            meter.Value = percent;
                        }
                        status.Text = text;
                    });
                }, token, out ready));
                meter.Style = ProgressBarStyle.Continuous;
                meter.Value = 100;
                folder.Text = installed;
                status.Text = (light
                    ? "轻量版主程序已就绪（未安装液态玻璃界面、桌鹅与桌面壁纸）。"
                    : (include && !ready
                        ? "主程序已就绪。桌鹅下载失败，可在「模块列表 → 桌鹅」重试或导入官方 ZIP。"
                        : (ready ? "主程序和桌鹅已就绪。请在「模块列表 → 桌鹅」中启用。" : "主程序已就绪。"))) +
                    "\nEqualizer APO 安装程序已包含在「整机音效 → 接入指南」。";
            }
            catch (Exception ex)
            {
                status.Text = token.IsCancellationRequested ? "已取消，原有文件未更改。" : "未完成，请重试或使用同版完整 ZIP。";
                if (!token.IsCancellationRequested)
                    MessageBox.Show(this, ex.GetBaseException().Message + "\n\n也可将 " + Download.Archive
                        + " 放到下载器旁再点重试。", "下载未完成");
                meter.Style = ProgressBarStyle.Continuous;
                meter.Value = 0;
            }
            finally
            {
                cancel.Dispose();
                cancel = null;
                proceed.Enabled = secondary.Enabled = true;
                lightweight.Enabled = browse.Enabled = installed == null;
                goose.Enabled = installed == null && !lightweight.Checked;
                secondary.Text = installed == null ? "退出" : "打开目录";
                proceed.Text = installed == null ? "重试" : "启动 EveTech";
            }
        }
    }
}
