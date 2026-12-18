using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Threading;
using System.Diagnostics;

namespace EveTechSetup
{
    internal static class Download
    {
        internal const string Archive = "EveTech-" + Release.Version + "-Windows-x64.zip";
        internal const string Url = "https://github.com/yhy-202612/classfix/releases/download/v"
            + Release.Version + "/" + Archive;

        internal static string Destination(string parent)
        {
            parent = Path.GetFullPath(parent);
            string path = Path.Combine(parent, "EveTech");
            for (int i = 1; Directory.Exists(path) || File.Exists(path); i++)
                path = Path.Combine(parent, "EveTech-" + Release.Version + (i == 1 ? "" : "-" + i));
            return path;
        }

        private static void Fetch(string path, Action<int, string> progress, CancellationToken cancel)
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            // Some Framework-compatible handlers ignore the system proxy unless it is explicit.
            var proxy = WebRequest.DefaultWebProxy;
            using (var client = new HttpClient(new HttpClientHandler { UseProxy = proxy != null, Proxy = proxy }))
            {
                client.Timeout = TimeSpan.FromMinutes(30);
                client.DefaultRequestHeaders.UserAgent.ParseAdd("EveTechSetup/" + Release.Version);
                using (var message = client.GetAsync(Url, HttpCompletionOption.ResponseHeadersRead, cancel)
                                            .GetAwaiter().GetResult())
                {
                    message.EnsureSuccessStatusCode();
                    if (message.RequestMessage.RequestUri.Scheme != "https")
                        throw new InvalidDataException("下载地址未使用 HTTPS。");
                    using (var input = message.Content.ReadAsStreamAsync().GetAwaiter().GetResult())
                    using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
                    using (cancel.Register(input.Dispose))
                    {
                        if (input.CanTimeout) input.ReadTimeout = 45000;
                        var buffer = new byte[131072];
                        int last = -1, n;
                        while ((n = input.Read(buffer, 0, buffer.Length)) > 0)
                        {
                            cancel.ThrowIfCancellationRequested();
                            if (output.Length + n > Release.Size) throw new InvalidDataException("下载大小异常。");
                            output.Write(buffer, 0, n);
                            int percent = (int)(output.Length * 75 / Release.Size);
                            if (last == percent) continue;
                            last = percent;
                            progress(percent, String.Format("正在下载   {0:F1} / {1:F1} MB",
                                                            output.Length / 1048576d, Release.Size / 1048576d));
                        }
                    }
                }
            }
        }

        private static void Extract(string zip, string stage, Action<int, string> progress, CancellationToken cancel)
        {
            progress(76, "正在校验完整包");
            // Keep the same read-only handle from digest verification through extraction.
            using (var stream = File.OpenRead(zip))
            using (var hash = SHA256.Create())
            {
                if (stream.Length != Release.Size ||
                    BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant() != Release.Hash)
                    throw new InvalidDataException("完整包校验失败。请移走下载器旁的同名 ZIP 并重试。");
                stream.Position = 0;
                using (var bundle = new ZipArchive(stream, ZipArchiveMode.Read))
                {
                    int i = 0;
                    string prefix = Path.Combine(stage, "EveTech") + Path.DirectorySeparatorChar;
                    foreach (var item in bundle.Entries)
                    {
                        cancel.ThrowIfCancellationRequested();
                        string path = Path.GetFullPath(Path.Combine(stage, item.FullName));
                        if (!path.StartsWith(prefix, StringComparison.Ordinal) || item.FullName.Contains(":"))
                            throw new InvalidDataException("压缩包目录结构不正确。");
                        Directory.CreateDirectory(Path.GetDirectoryName(path));
                        if (item.Name != "") item.ExtractToFile(path);
                        if (++i % 12 == 0) progress(78 + i * 15 / bundle.Entries.Count, "正在解压 EveTech");
                    }
                }
            }
        }

        private static bool PrepareGoose(string app, CancellationToken cancel)
        {
            var start = new ProcessStartInfo(Path.Combine(app, "EveTech.exe"), "--fetch-desktop-goose");
            start.WorkingDirectory = app;
            start.UseShellExecute = false;
            try
            {
                using (var child = Process.Start(start))
                {
                    var elapsed = Stopwatch.StartNew();
                    while (!child.WaitForExit(200))
                    {
                        if (!cancel.IsCancellationRequested && elapsed.Elapsed.TotalMinutes < 3) continue;
                        if (!child.HasExited) child.Kill();
                        child.WaitForExit();
                        return false;
                    }
                    return child.ExitCode == 0 && File.Exists(Path.Combine(app, "tools", "DesktopGoose", "GooseDesktop.exe"));
                }
            }
            catch (System.ComponentModel.Win32Exception) { return false; }
            catch (InvalidOperationException) { return false; }
        }

        internal static string Install(string parent, string local, bool goose, bool lightweight,
            Action<int, string> progress, CancellationToken cancel, out bool gooseReady)
        {
            gooseReady = false;
            parent = Path.GetFullPath(parent);
            string destination = Destination(parent);
            string stage = Path.Combine(parent, ".eve-" + Guid.NewGuid().ToString("N").Substring(0, 12));
            Directory.CreateDirectory(stage);
            try
            {
                cancel.ThrowIfCancellationRequested();
                if (!File.Exists(local))
                {
                    local = Path.Combine(stage, Archive);
                    Fetch(local, progress, cancel);
                }
                Extract(local, stage, progress, cancel);
                string app = Path.Combine(stage, "EveTech");
                if (lightweight)
                {
                    foreach (var relative in new[] { "examples", "wallpapers" })
                    {
                        string path = Path.Combine(app, relative);
                        if (Directory.Exists(path)) Directory.Delete(path, true);
                    }
                    foreach (var relative in new[] { "tools/EveTechGoose.exe", "tools/EveTechGooseMod.dll" })
                    {
                        string path = Path.Combine(app, relative.Replace('/', Path.DirectorySeparatorChar));
                        if (File.Exists(path)) File.Delete(path);
                    }
                }
                foreach (var relative in new[] { "EveTech.exe", "tools/" + Release.Installer, "tools/ffprobe.exe" })
                    if (!File.Exists(Path.Combine(app, relative))) throw new InvalidDataException("文件缺失：" + relative);
                if (!lightweight)
                    foreach (var relative in new[] { "tools/EveTechGooseMod.dll", "tools/EveTechGoose.exe" })
                        if (!File.Exists(Path.Combine(app, relative))) throw new InvalidDataException("文件缺失：" + relative);
                cancel.ThrowIfCancellationRequested();
                if (goose && !lightweight)
                {
                    progress(-1, "正在从 itch.io 下载并校验 Desktop Goose");
                    gooseReady = PrepareGoose(app, cancel);
                    progress(94, "正在完成 Desktop Goose 配置");
                }
                cancel.ThrowIfCancellationRequested();
                Directory.Move(app, destination);
                return destination;
            }
            finally
            {
                try { Directory.Delete(stage, true); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }
    }
}
