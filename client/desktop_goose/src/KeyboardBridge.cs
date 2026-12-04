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
        Rectangle Bounds { get; }
        void FollowFocus();
    }

    internal static class KeyboardPane
    {
        // 64 位进程可以自己管系统键盘；32 位（mod 被官方 GooseDesktop 加载时）必须转发给 x64 helper。
        internal static IKeyboardPane Create()
        {
            return IntPtr.Size == 8 ? (IKeyboardPane)new TouchKeyboard() : new RemoteKeyboard();
        }
    }

    internal sealed class BoundsMessage
    {
        public string kind;
        public int l;
        public int t;
        public int r;
        public int b;
    }

    // 官方 GooseDesktop 是 32 位，我们加载在它里面的 mod 也是 32 位：
    // System32\osk.exe 会被 WOW64 重定向、TabTip 只在 64 位 Common Files、InputPane 是 64 位 COM。
    // 所以 32 位一侧只做转发：启动同目录的 EveTechGoose.exe --keyboard <pipe>，
    // 由它（x64）跑真正的 TouchKeyboard，并把键盘矩形回传供气泡避让。
    internal sealed class RemoteKeyboard : IKeyboardPane
    {
        private const string Prefix = "EveTechKeyboard-";
        private readonly object gate = new object();
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 4096 };
        private NamedPipeClientStream pipe;
        private StreamReader input;
        private StreamWriter output;
        private Thread reader;
        private Rectangle boundsValue;
        private volatile bool stopping;

        internal RemoteKeyboard()
        {
            string name = Prefix + Process.GetCurrentProcess().Id + "-" + Guid.NewGuid().ToString("N").Substring(0, 8);
            try
            {
                var info = new ProcessStartInfo(HostPath(), "--keyboard \"" + name + "\"");
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
                info.WindowStyle = ProcessWindowStyle.Hidden;
                using (Process helper = Process.Start(info)) { }
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }

            try
            {
                pipe = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
                pipe.Connect(5000);
                input = new StreamReader(pipe, Encoding.UTF8, false, 1024, true);
                output = new StreamWriter(pipe, new UTF8Encoding(false), 1024, true) { AutoFlush = true };
                reader = new Thread(ReadBounds) { IsBackground = true, Name = "EveTech keyboard bounds" };
                reader.Start();
            }
            catch (TimeoutException) { }
            catch (IOException) { }
        }

        public Rectangle Bounds
        {
            get { lock (gate) return boundsValue; }
        }

        public void Enable(bool value)
        {
            Send(value ? "{\"action\":\"enable\",\"value\":true}" : "{\"action\":\"enable\",\"value\":false}");
        }

        // 焦点跟随由 helper 自己的 WatchFocus 线程负责，这一侧不需要做任何事。
        public void FollowFocus() { }

        public void Dispose()
        {
            stopping = true;
            Send("{\"action\":\"stop\"}");
            lock (gate)
            {
                try { if (pipe != null) pipe.Dispose(); }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
                pipe = null;
                input = null;
                output = null;
            }
        }

        private void Send(string line)
        {
            lock (gate)
            {
                if (output == null) return;
                try { output.WriteLine(line); }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
            }
        }

        private void ReadBounds()
        {
            try
            {
                string line;
                while (!stopping && input != null && (line = input.ReadLine()) != null)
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
        }

        private static string HostPath()
        {
            string exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "EveTechGoose.exe");
            if (File.Exists(exe)) return exe;
            try
            {
                string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
                if (!String.IsNullOrEmpty(dir)) return Path.Combine(dir, "EveTechGoose.exe");
            }
            catch (ArgumentException) { }
            return exe;
        }
    }
}
