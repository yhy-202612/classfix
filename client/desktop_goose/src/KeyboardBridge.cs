using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Pipes;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace ClassroomGoose
{
    internal interface IKeyboardPane : IDisposable
    {
        void Enable(bool value);
        void EditorFocused(IntPtr window);
        Rectangle Bounds { get; }
    }

    internal static class KeyboardPane
    {
        // 64 位进程可以自己管系统键盘；32 位（mod 被官方 GooseDesktop 加载时）必须转发给 x64 helper。
        internal static IKeyboardPane Create()
        {
            return IntPtr.Size == 8 ? (IKeyboardPane)new TouchKeyboard() : new RemoteKeyboard();
        }
    }

    // 字段由 JavaScriptSerializer 反序列化赋值，编译器看不到写入点（CS0649）。
#pragma warning disable 0649
    internal sealed class BoundsMessage
    {
        public string kind;
        public int l;
        public int t;
        public int r;
        public int b;
    }

    internal sealed class KeyboardCommand
    {
        public string action;
        public bool value;
        public long window;
    }
#pragma warning restore 0649

    // 官方 GooseDesktop 是 32 位，我们加载在它里面的 mod 也是 32 位：
    // System32\osk.exe 会被 WOW64 重定向、TabTip 只在 64 位 Common Files、InputPane 是 64 位 COM。
    // 所以 32 位一侧只做转发：启动同目录的 EveTechGoose.exe --keyboard <pipe>，
    // 由它（x64）跑真正的 TouchKeyboard，并把键盘矩形回传供气泡避让。
    internal sealed class RemoteKeyboard : IKeyboardPane
    {
        private const string Prefix = "EveTechKeyboard-";
        private const string EnableTrue = "{\"action\":\"enable\",\"value\":true}";
        private const string EnableFalse = "{\"action\":\"enable\",\"value\":false}";
        private const string Stop = "{\"action\":\"stop\"}";
        private readonly object gate = new object();
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 4096 };
        private NamedPipeClientStream pipe;
        private StreamReader input;
        private StreamWriter output;
        private Rectangle boundsValue;
        private volatile bool stopping;
        private bool wanted;
        private IntPtr focusedEditor;

        internal RemoteKeyboard()
        {
            string name = Prefix + Process.GetCurrentProcess().Id + "-" + Guid.NewGuid().ToString("N").Substring(0, 8);
            Spawn(name);
            // 连接放到后台线程：GooseApplication 的构造跑在 UI 线程上，
            // 同步 Connect(5000) 会把桌鹅卡住 5 秒（CF-191 的现场问题）。
            var connect = new Thread(delegate() { Connect(name); })
            {
                IsBackground = true,
                Name = "EveTech keyboard bridge"
            };
            connect.Start();
        }

        public Rectangle Bounds
        {
            get { lock (gate) return wanted ? boundsValue : Rectangle.Empty; }
        }

        public void Enable(bool value)
        {
            lock (gate)
            {
                wanted = value;
                if (output == null) return;
                try { output.WriteLine(value ? EnableTrue : EnableFalse); }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
            }
        }

        public void EditorFocused(IntPtr window)
        {
            lock (gate)
            {
                focusedEditor = window;
                SendEditor();
            }
        }

        private void SendEditor()
        {
            if (output == null) return;
            try { output.WriteLine(json.Serialize(new { action = "editor", window = focusedEditor.ToInt64() })); }
            catch (IOException) { }
            catch (ObjectDisposedException) { }
        }

        public void Dispose()
        {
            stopping = true;
            lock (gate)
            {
                if (output != null)
                {
                    try { output.WriteLine(Stop); }
                    catch (IOException) { }
                    catch (ObjectDisposedException) { }
                }
                try { if (pipe != null) pipe.Dispose(); }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
                pipe = null;
                input = null;
                output = null;
            }
        }

        private static void Spawn(string name)
        {
            string host = HostPath();
            try
            {
                var info = new ProcessStartInfo(host, "--keyboard \"" + name + "\"");
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
                info.WindowStyle = ProcessWindowStyle.Hidden;
                using (Process helper = Process.Start(info)) { }
            }
            catch (System.ComponentModel.Win32Exception error) { Log("spawn " + host + " failed: " + error.Message); }
            catch (InvalidOperationException error) { Log("spawn " + host + " failed: " + error.Message); }
        }

        private void Connect(string name)
        {
            for (int attempt = 0; attempt < 6 && !stopping; attempt++)
            {
                NamedPipeClientStream client = null;
                try
                {
                    client = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
                    client.Connect(2000);
                    lock (gate)
                    {
                        if (stopping) { client.Dispose(); return; }
                        pipe = client;
                        input = new StreamReader(client, Encoding.UTF8, false, 1024, true);
                        output = new StreamWriter(client, new UTF8Encoding(false), 1024, true) { AutoFlush = true };
                        try { output.WriteLine(wanted ? EnableTrue : EnableFalse); }
                        catch (IOException) { }
                        catch (ObjectDisposedException) { }
                        if (focusedEditor != IntPtr.Zero) SendEditor();
                    }
                    ReadBounds();
                    return;
                }
                catch (TimeoutException) { }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
                if (client != null)
                {
                    try { client.Dispose(); }
                    catch (IOException) { }
                }
                Thread.Sleep(300);
            }
            if (!stopping) Log("keyboard bridge " + name + " not reachable");
        }

        private void ReadBounds()
        {
            StreamReader stream;
            lock (gate) stream = input;
            try
            {
                string line;
                while (!stopping && stream != null && (line = stream.ReadLine()) != null)
                {
                    if (line.IndexOf("bounds", StringComparison.Ordinal) < 0) continue;
                    BoundsMessage message;
                    try { message = json.Deserialize<BoundsMessage>(line); }
                    catch (ArgumentException) { continue; }
                    catch (InvalidOperationException) { continue; }
                    if (message != null)
                    {
                        Rectangle area = Rectangle.FromLTRB(message.l, message.t, message.r, message.b);
                        lock (gate) boundsValue = area;
                    }
                }
            }
            catch (IOException) { }
            catch (ObjectDisposedException) { }
            finally
            {
                lock (gate) boundsValue = Rectangle.Empty;
            }
        }

        private static string HostPath()
        {
            string fromEnv = Environment.GetEnvironmentVariable("EVETECH_GOOSE_HELPER");
            if (!String.IsNullOrEmpty(fromEnv) && File.Exists(fromEnv)) return fromEnv;
            string exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "EveTechGoose.exe");
            if (File.Exists(exe)) return exe;
            try
            {
                string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
                if (!String.IsNullOrEmpty(dir))
                {
                    string sibling = Path.Combine(dir, "EveTechGoose.exe");
                    if (File.Exists(sibling)) return sibling;
                }
            }
            catch (ArgumentException) { }
            return exe;
        }

        private static void Log(string message)
        {
            try
            {
                string path = Path.Combine(Path.GetTempPath(), "evetech-keyboard-bridge.log");
                File.AppendAllText(path, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + message + Environment.NewLine);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
}
