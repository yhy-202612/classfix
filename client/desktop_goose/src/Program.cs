using System;
using System.Drawing;
using System.IO;
using System.IO.Pipes;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ClassroomGoose
{
    public sealed class HostMessage
    {
        public string Action { get; set; }
        public string Folder { get; set; }
        public string Token { get; set; }
        public string ApiSession { get; set; }
        public string ApiHost { get; set; }
        public string ShotSession { get; set; }
        public string[] Thumbnails { get; set; }
        public double[] Source { get; set; }
        public bool Resume { get; set; }
        public string HistoryScope { get; set; }
        public string ReplyId { get; set; }
        public string Answer { get; set; }
        public bool Deliver { get; set; }
        public bool UseOllama { get; set; }
        public string OllamaUrl { get; set; }
        public string OllamaModel { get; set; }
        public bool Goose { get; set; }
        public bool Keyboard { get; set; }
        public bool Weekends { get; set; }
        public bool DebugAlwaysShow { get; set; }
        public bool Paused { get; set; }
        public bool Slideshow { get; set; }
        public bool GooseStockStop { get; set; }
        public int? GooseDragReachPx { get; set; }
        public int? GooseBrakeMs { get; set; }
        public int? GooseBrakeFalloff { get; set; }
        public int? GooseRestMinMs { get; set; }
        public int? GooseRestMaxMs { get; set; }
        public long Window { get; set; }
    }

    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            if (args.Length == 2 && args[0] == "--keyboard") { RunKeyboardServer(args[1]); return; }
            if (args.Length != 2 || args[0] != "--evetech") return;
            using (var pipe = new NamedPipeClientStream(".", args[1], PipeDirection.InOut, PipeOptions.Asynchronous))
            {
                try { pipe.Connect(5000); }
                catch (TimeoutException) { return; }
                catch (IOException) { return; }
                Run(pipe);
            }
        }

        // 32 位 mod 的键盘代理进程入口：只跑 TouchKeyboard，
        // 每 200ms 把键盘矩形回传给 mod，用于聊天气泡避开键盘。
        private static void RunKeyboardServer(string name)
        {
            Native.SetProcessDPIAware();
            try
            {
                using (var server = new NamedPipeServerStream(name, PipeDirection.InOut, 1,
                                                              PipeTransmissionMode.Byte, PipeOptions.Asynchronous))
                {
                    // 客户端 10 秒内没连上就退出，避免残留一个没有宿主的键盘 helper。
                    IAsyncResult pending = server.BeginWaitForConnection(null, null);
                    using (var ready = pending.AsyncWaitHandle)
                    {
                        if (!ready.WaitOne(10000)) return;
                        server.EndWaitForConnection(pending);
                    }
                    using (var input = new StreamReader(server, Encoding.UTF8, false, 1024, true))
                    using (var output = new StreamWriter(server, new UTF8Encoding(false), 1024, true) { AutoFlush = true })
                    using (var keyboard = new TouchKeyboard())
                    {
                        var ticker = new Thread(delegate()
                        {
                            // 客户端断开（mod 退出/鹅关闭）后写管道会抛异常，线程随之结束；
                            // 这是 background 线程，进程退出时也不会拦住清理。
                            while (true)
                            {
                                Rectangle area = keyboard.Bounds;
                                try
                                {
                                    output.WriteLine("{\"kind\":\"bounds\",\"l\":" + area.Left + ",\"t\":" + area.Top +
                                                     ",\"r\":" + area.Right + ",\"b\":" + area.Bottom + "}");
                                }
                                catch (IOException) { break; }
                                catch (ObjectDisposedException) { break; }
                                Thread.Sleep(200);
                            }
                        }) { IsBackground = true, Name = "EveTech keyboard bounds" };
                        ticker.Start();

                        string line;
                        var json = new JavaScriptSerializer { MaxJsonLength = 4096 };
                        while ((line = input.ReadLine()) != null)
                        {
                            var command = json.Deserialize<KeyboardCommand>(line);
                            if (command == null || command.action == "stop") break;
                            if (command.action == "enable") keyboard.Enable(command.value);
                        }
                    }
                }
            }
            catch (IOException) { }
            catch (InvalidOperationException) { }
        }

        private static void Run(Stream pipe)
        {
            using (var input = new StreamReader(pipe, Encoding.UTF8, false, 1024, true))
            using (var output = new StreamWriter(pipe, new UTF8Encoding(false), 1024, true) { AutoFlush = true })
            {
                var json = new JavaScriptSerializer { MaxJsonLength = 256 * 1024 };
                string stage = "reading desktop pet settings";
                try
                {
                    HostMessage settings = Read(input, json);
                    if (settings == null || settings.Action != "configure") return;

                    stage = "initializing Windows graphics";
                    Native.SetProcessDPIAware();
                    if (!settings.Goose)
                    {
                        // The keyboard-only host needs neither the stock Mod SDK nor a chat window.
                        stage = "starting the Windows touch keyboard helper";
                        using (var keyboard = new TouchKeyboard())
                        {
                            keyboard.Enable(settings.Keyboard);
                            Send(output, json, "ready", "Touch keyboard helper is ready.");
                            HostMessage command;
                            while ((command = Read(input, json)) != null && command.Action != "stop")
                                if (command.Action == "configure") keyboard.Enable(command.Keyboard);
                        }
                        return;
                    }
                    Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);

                    stage = "initializing the desktop pet";
                    using (var app = new GooseApplication(null, settings))
                    using (var dispatcher = new Control())
                    {
                        app.Provider.Send += packet => output.WriteLine(json.Serialize(packet));
                        app.VisibilityChanged += message => Send(output, json, "visibility", message);
                        var ignored = dispatcher.Handle;
                        Action<HostMessage> preview = command =>
                            Send(output, json, "preview", app.Preview(new IntPtr(command.Window)));
                        dispatcher.BeginInvoke(new MethodInvoker(delegate
                        {
                            Send(output, json, "ready", app.VisibilityStatus);
                            var reader = new Thread(() => Listen(input, app, dispatcher, preview, app.ExitThread))
                            {
                                IsBackground = true,
                                Name = "EveTech desktop pet commands"
                            };
                            reader.Start();
                        }));
                        stage = "running the desktop pet";
                        Application.Run(app);
                    }
                }
                catch (Exception error)
                {
                    Send(output, json, "error", StartupError(error, stage));
                }
            }
        }

        internal static void StartMod(string name, IGoose goose, Form form)
        {
            var reader = new Thread(() =>
            {
                using (var pipe = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous))
                {
                    try
                    {
                        pipe.Connect(5000);
                        RunMod(pipe, goose, form);
                    }
                    catch (TimeoutException) { }
                    catch (IOException) { }
                    catch (InvalidOperationException) { }
                    finally
                    {
                        try { if (!form.IsDisposed) form.BeginInvoke(new MethodInvoker(form.Close)); }
                        catch (InvalidOperationException) { }
                    }
                }
            }) { IsBackground = true, Name = "EveTech desktop pet commands" };
            reader.Start();
        }

        private static void RunMod(Stream pipe, IGoose goose, Form form)
        {
            using (var input = new StreamReader(pipe, Encoding.UTF8, false, 1024, true))
            using (var output = new StreamWriter(pipe, new UTF8Encoding(false), 1024, true) { AutoFlush = true })
            {
                var json = new JavaScriptSerializer { MaxJsonLength = 256 * 1024 };
                HostMessage settings = Read(input, json);
                if (settings == null || settings.Action != "configure") return;
                var app = (GooseApplication)form.Invoke(new Func<GooseApplication>(() =>
                {
                    var context = new GooseApplication(goose, settings);
                    context.Provider.Send += packet => output.WriteLine(json.Serialize(packet));
                    context.VisibilityChanged += message => Send(output, json, "visibility", message);
                    context.WanderChanged += message => Send(output, json, "wander", message);
                    form.FormClosed += delegate { context.Dispose(); };
                    Send(output, json, "ready", context.VisibilityStatus);
                    Send(output, json, "wander", context.WanderStatus);
                    return context;
                }));
                Listen(input, app, form, command =>
                    Send(output, json, "preview", app.Preview(new IntPtr(command.Window))), form.Close);
            }
        }

        private static string StartupError(Exception error, string stage)
        {
            while (error.InnerException != null &&
                   (error is TargetInvocationException || error is TypeInitializationException))
                error = error.InnerException;
            if (error is FileLoadException && error.HResult == unchecked((int)0x80131515))
                return "Windows blocked a downloaded Desktop Goose file (0x80131515). " +
                       "Open Desktop Pet and click Download & Set Up, or import the official Windows ZIP.";
            var missing = error as FileNotFoundException;
            var failedLoad = error as FileLoadException;
            string file = missing != null ? missing.FileName : failedLoad != null ? failedLoad.FileName : null;
            string component = String.IsNullOrWhiteSpace(file) ? "" : " · " + Path.GetFileName(file);
            return "The desktop pet helper failed while " + stage + " (" + error.GetType().Name +
                   ", 0x" + error.HResult.ToString("X8") + component + ").";
        }

        private static void Listen(StreamReader input, GooseApplication app, Control dispatcher,
            Action<HostMessage> preview, Action stop)
        {
            try
            {
                var json = new JavaScriptSerializer { MaxJsonLength = 256 * 1024 };
                HostMessage command;
                while ((command = Read(input, json)) != null)
                {
                    if (command.Action == "stop") break;
                    if (command.Action == "configure")
                    {
                        HostMessage current = command;
                        dispatcher.BeginInvoke(new MethodInvoker(() => app.Configure(current)));
                    }
                    else if (command.Action == "shots")
                    {
                        HostMessage current = command;
                        dispatcher.BeginInvoke(new MethodInvoker(() => app.ReceiveShots(current)));
                    }
                    else if (command.Action == "chat_reply")
                    {
                        HostMessage current = command;
                        dispatcher.BeginInvoke(new MethodInvoker(() => app.Provider.Receive(current)));
                    }
                    else if (command.Action == "ask")
                        dispatcher.BeginInvoke(new MethodInvoker(app.OpenFromHost));
                    else if (command.Action == "preview")
                    {
                        HostMessage current = command;
                        dispatcher.BeginInvoke(new MethodInvoker(() => preview(current)));
                    }
                }
            }
            catch (IOException) { }
            catch (InvalidOperationException) { }
            catch (ArgumentException) { }
            finally
            {
                try { if (!dispatcher.IsDisposed) dispatcher.Invoke(new MethodInvoker(stop)); }
                catch (InvalidOperationException) { }
            }
        }

        private static HostMessage Read(StreamReader input, JavaScriptSerializer json)
        {
            string line = input.ReadLine();
            return line != null ? json.Deserialize<HostMessage>(line) : null;
        }

        private static void Send(StreamWriter output, JavaScriptSerializer json, string kind, string message)
        {
            output.WriteLine(json.Serialize(new { kind, message }));
        }
    }

    internal sealed class HotkeyWindow : NativeWindow, IDisposable
    {
        private bool registered;
        private readonly Action open;

        internal HotkeyWindow(Action open)
        {
            this.open = open;
            CreateHandle(new CreateParams { Caption = "EveTech desktop pet shortcuts", Parent = new IntPtr(-3) });
        }

        internal void SetEnabled(bool enabled)
        {
            if (enabled == registered) return;
            if (enabled)
                registered = Native.RegisterHotKey(Handle, 1, 0x4000 | 0x0001 | 0x0002, (uint)Keys.G);
            else
            {
                Native.UnregisterHotKey(Handle, 1);
                registered = false;
            }
        }

        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x0312 && message.WParam == new IntPtr(1))
                open();
            else
                base.WndProc(ref message);
        }

        public void Dispose()
        {
            SetEnabled(false);
            DestroyHandle();
        }
    }
}
