using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;

namespace ClassroomGoose
{
    internal enum FocusKind { Unknown, Other, Editable, Keyboard }

    internal sealed class TouchKeyboard : IKeyboardPane
    {
        private readonly object paneLock = new object();
        private readonly Thread controls;
        private volatile bool stopping;
        private volatile bool enabled;
        private Rectangle paneBounds;
        // ControlPane 里创建的窗口逻辑实例；helper 模式靠 Update() 转发给它做采样。
        private InputPane sharedPane;
        private PaneRequest paneRequest;
        private volatile FocusReading current;
        private FocusReading previous;
        private IntPtr lastEditor;

        internal TouchKeyboard()
        {
            var worker = new Thread(WatchFocus) { IsBackground = true, Name = "Touch keyboard focus" };
            worker.SetApartmentState(ApartmentState.MTA);
            worker.Start();
            controls = new Thread(ControlPane) { IsBackground = true, Name = "Windows touch keyboard" };
            controls.SetApartmentState(ApartmentState.STA);
            controls.Start();
        }

        public Rectangle Bounds
        {
            get { lock (paneLock) return enabled ? paneBounds : Rectangle.Empty; }
        }

        public string BoundsSource
        {
            get
            {
                InputPane pane = sharedPane;
                return pane == null ? "none" : pane.Source;
            }
        }

        // IKeyboardPane.Update：helper 进程里没有鹅的 UI 定时器，由调用方驱动采样。
        public Rectangle Update()
        {
            InputPane pane = sharedPane;
            return pane == null ? Rectangle.Empty : pane.Update();
        }

        public void Enable(bool value)
        {
            if (enabled == value) return;
            current = null;
            enabled = value;
            if (!value)
            {
                Request(lastEditor, false);
                lastEditor = IntPtr.Zero;
            }
            previous = null;
        }

        public void FollowFocus()
        {
            FocusReading focus = current;
            if (!enabled || focus == null || focus.Kind == FocusKind.Unknown || focus.Kind == FocusKind.Keyboard ||
                focus.Foreground != Native.GetForegroundWindow() || focus.SameAs(previous))
                return;

            previous = focus;
            if (focus.Kind == FocusKind.Editable)
            {
                lastEditor = focus.Foreground;
                Request(lastEditor, true);
            }
            else if (lastEditor != IntPtr.Zero)
            {
                Request(lastEditor, false);
                lastEditor = IntPtr.Zero;
            }
        }

        private void Request(IntPtr owner, bool show)
        {
            lock (paneLock) paneRequest = new PaneRequest(owner, show);
        }

        private void ControlPane()
        {
            var pane = new InputPane();
            // helper 模式下没有鹅的 ControlPane 定时器，外部要靠 Update() 自己采样；
            // 把 pane 提升为字段，才能把采样转发给真正的窗口逻辑。
            sharedPane = pane;
            try
            {
                using (var timer = new System.Windows.Forms.Timer { Interval = 90 })
                {
                    timer.Tick += delegate
                    {
                        PaneRequest request;
                        lock (paneLock)
                        {
                            request = paneRequest;
                            paneRequest = null;
                        }
                        try
                        {
                            if (request != null) pane.Change(request.Owner, request.Show);
                            if (enabled || stopping || pane.Pending)
                            {
                                Rectangle bounds = pane.Update();
                                lock (paneLock) paneBounds = bounds;
                            }
                        }
                        catch (ExternalException) { }
                        catch (EntryPointNotFoundException) { }
                        catch (NotImplementedException) { }
                        catch (TypeLoadException) { }
                        catch (InvalidOperationException) { }
                        if (stopping && !pane.Pending) System.Windows.Forms.Application.ExitThread();
                    };
                    timer.Start();
                    System.Windows.Forms.Application.Run();
                }
            }
            finally
            {
                sharedPane = null;
                pane.Dispose();
            }
        }

        private void WatchFocus()
        {
            FocusReading candidate = null;
            bool automationAvailable = true;
            while (!stopping)
            {
                if (enabled)
                {
                    FocusReading result;
                    try { result = ReadFocus(automationAvailable); }
                    catch (FileNotFoundException)
                    {
                        automationAvailable = false;
                        result = ReadFocus(false);
                    }
                    catch (TypeLoadException)
                    {
                        automationAvailable = false;
                        result = ReadFocus(false);
                    }
                    if (result.SameAs(candidate)) current = result;
                    candidate = result;
                }
                else candidate = null;
                Thread.Sleep(120);
            }
        }

        private static FocusReading ReadFocus(bool useAutomation)
        {
            IntPtr foreground = Native.GetForegroundWindow();
            if (foreground == IntPtr.Zero)
                return new FocusReading(FocusKind.Unknown, foreground, IntPtr.Zero);

            int processId;
            Native.GetWindowThreadProcessId(foreground, out processId);
            string windowClass = Native.ClassName(foreground);
            if (windowClass == "IPTip_Main_Window" || windowClass == "IPTipHost" ||
                windowClass == "OSKMainClass" || IsKeyboardProcess(processId))
                return new FocusReading(FocusKind.Keyboard, foreground, IntPtr.Zero);

            IntPtr focus;
            bool caret, inMenu, readOnly;
            bool native = Native.TryReadFocus(foreground, out focus, out caret, out inMenu);
            if (inMenu || (native && focus == IntPtr.Zero))
                return new FocusReading(FocusKind.Other, foreground, focus);
            if (Native.IsNativeEditor(focus, out readOnly))
                return new FocusReading(readOnly ? FocusKind.Other : FocusKind.Editable, foreground, focus);

            if (useAutomation)
            {
                FocusReading automation = ReadAutomationFocus(foreground, focus, processId, caret);
                if (automation != null) return automation;
            }
            // A valid native snapshot with no caret is a focus loss even if UI Automation is unavailable.
            return new FocusReading(caret ? FocusKind.Editable : native ? FocusKind.Other : FocusKind.Unknown,
                                    foreground, focus);
        }

        private static FocusReading ReadAutomationFocus(IntPtr foreground, IntPtr window, int processId, bool caret)
        {
            try
            {
                var element = AutomationElement.FocusedElement;
                if (element == null) return null;
                var view = element.Current;
                if (view.ProcessId != processId && IsKeyboardProcess(view.ProcessId))
                    return new FocusReading(FocusKind.Keyboard, foreground, window);

                // The automation provider can lag behind a recent foreground change.
                if (!view.HasKeyboardFocus || view.ProcessId != processId) return null;
                bool editable = view.IsEnabled && (Writable(element, view) ?? caret);
                return new FocusReading(editable ? FocusKind.Editable : FocusKind.Other,
                                        foreground, window, element.GetRuntimeId());
            }
            catch (ElementNotAvailableException) { }
            catch (COMException) { }
            catch (InvalidOperationException) { }
            catch (UnauthorizedAccessException) { }
            catch (NotImplementedException) { }
            catch (TypeInitializationException) { }
            return null;
        }

        private static bool? Writable(AutomationElement element, AutomationElement.AutomationElementInformation view)
        {
            object pattern;
            if (element.TryGetCurrentPattern(ValuePattern.Pattern, out pattern))
                return !((ValuePattern)pattern).Current.IsReadOnly;
            if (element.TryGetCurrentPattern(TextPattern.Pattern, out pattern))
            {
                // Query the read-only flag without reading the document or the current value.
                var flag = ((TextPattern)pattern).DocumentRange.GetAttributeValue(TextPattern.IsReadOnlyAttribute);
                if (flag is bool) return !(bool)flag;
            }
            if (view.ControlType == ControlType.Edit) return view.IsKeyboardFocusable ? (bool?)true : null;
            return null;
        }

        private static bool IsKeyboardProcess(int id)
        {
            if (id <= 0) return false;
            try
            {
                using (var process = Process.GetProcessById(id))
                {
                    string name = process.ProcessName.ToLowerInvariant();
                    return name == "textinputhost" || name == "tabtip" || name == "inputapp" || name == "osk";
                }
            }
            catch (ArgumentException) { return false; }
            catch (InvalidOperationException) { return false; }
            catch (System.ComponentModel.Win32Exception) { return false; }
        }

        public void Dispose()
        {
            Enable(false);
            stopping = true;
            controls.Join(750);
        }

        private sealed class PaneRequest
        {
            internal readonly IntPtr Owner;
            internal readonly bool Show;

            internal PaneRequest(IntPtr owner, bool show)
            {
                Owner = owner;
                Show = show;
            }
        }

        private sealed class FocusReading
        {
            internal readonly FocusKind Kind;
            internal readonly IntPtr Foreground;
            private readonly IntPtr window;
            private readonly int[] runtimeId;

            internal FocusReading(FocusKind kind, IntPtr foreground, IntPtr window, int[] runtimeId = null)
            {
                Kind = kind;
                Foreground = foreground;
                this.window = window;
                this.runtimeId = runtimeId;
            }

            internal bool SameAs(FocusReading other)
            {
                if (other == null || Kind != other.Kind || Foreground != other.Foreground || window != other.window)
                    return false;
                if (runtimeId == null || other.runtimeId == null)
                    return runtimeId == other.runtimeId;
                if (runtimeId.Length != other.runtimeId.Length)
                    return false;
                for (int index = 0; index < runtimeId.Length; index++)
                    if (runtimeId[index] != other.runtimeId[index]) return false;
                return true;
            }
        }
    }

    internal sealed class InputPane : IDisposable
    {
        // 诊断用：最近一次采样从哪个来源拿到 osk 窗口（owned 进程对象 / proc 进程名 / none）。
        internal string Source = "none";
        private readonly Guid inputPaneInteropId = new Guid("75CF2C57-9195-4931-8332-F0B409E916AF");
        private readonly Guid inputPane2Id = new Guid("8a6b3f26-7090-4793-944c-c3f2cde26276");
        private readonly Guid windowPaneClass = new Guid("D5120AA3-46BA-44C5-822D-CA8092C1FC72");
        private readonly Guid tipClass = new Guid("4CE576FA-83DC-4F88-951C-9D0782B4E376");
        private IFrameworkInputPane view;
        private bool triedView;
        private bool initialized;
        private bool initializedWinRt;
        private readonly Stopwatch transition = new Stopwatch();
        private IntPtr editor;
        private bool show;
        private int attempt;
        private bool toggleRequested;
        // osk 的启动放到线程池 + 只记 pid：ShellExecute 在 UI 线程上会泵消息、重入 90ms 的 Timer tick，
        // 实测曾造成每 tick 拉起一个 osk（1.3 个/秒）并触发 0xc00000fd 栈溢出。
        private volatile int oskPid;
        // 自己启动的 osk 进程句柄：关闭与取窗口都靠它，不依赖 pid 存活判断或窗口类名。
        private Process oskProcess;
        private volatile bool oskStarting;
        private volatile bool oskStarted;
        private volatile bool oskCancelled;
        private DateTime lastOskStart;
        private DateTime changedAt;
        private IntPtr oskEditor;
        private int oskAttempts;
        private readonly int fallbackDelay = TouchCapable() ? 1900 : 1450;

        internal bool Pending { get { return transition.IsRunning; } }

        [DllImport("user32.dll")]
        private static extern int GetSystemMetrics(int index);

        // 官方 Goose 宿主是 32 位进程：访问 System32 会被 WOW64 重定向到 SysWOW64，
        // 而 osk.exe 只在 64 位 System32，必须临时关掉重定向才看得到、启动得了。
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool Wow64DisableWow64FsRedirection(out IntPtr oldValue);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool Wow64RevertWow64FsRedirection(IntPtr oldValue);

        internal static bool TouchCapable()
        {
            const int smDigitizer = 0x5F;
            return (GetSystemMetrics(smDigitizer) & 0x4F) != 0;
        }

        [DllImport("combase.dll")]
        private static extern int RoInitialize(int type);
        [DllImport("combase.dll")]
        private static extern void RoUninitialize();
        [DllImport("combase.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        private static extern int WindowsCreateString(string text, int count, out IntPtr result);
        [DllImport("combase.dll")]
        private static extern int WindowsDeleteString(IntPtr text);
        [DllImport("combase.dll")]
        private static extern int RoGetActivationFactory(IntPtr name, ref Guid type, out IntPtr result);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int GetForWindow(IntPtr self, IntPtr window, ref Guid type, out IntPtr result);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int ChangePane(IntPtr self, out byte changed);

        internal void Change(IntPtr owner, bool visible)
        {
            if (visible && owner != Native.GetForegroundWindow()) return;
            // 启动期宽限的另一半：键盘还没起来时，焦点被启动过程短暂抢走后会先来一条「隐藏」请求，
            // 若照单执行就是「刚启动就被取消」。真正关设置仍由 Enable(false)/Dispose 兜底。
            // 只在「还没真正启动成功」时宽限：一旦持有进程对象，隐藏请求必须立刻执行，
            // 否则 osk 抢走前台后用户根本无法关掉它（CF-193）。
            if (!visible && oskPid == 0 && oskProcess == null && (DateTime.UtcNow - changedAt).TotalMilliseconds < 8000) return;
            if (Pending && editor == owner && visible == show) return;
            editor = owner;
            show = visible;
            changedAt = DateTime.UtcNow;
            attempt = 0;
            oskAttempts = 0;
            oskStarted = false;
            toggleRequested = false;
            transition.Restart();
        }

        public Rectangle Update()
        {
            IntPtr legacy = Native.FindWindow("IPTip_Main_Window", null);
            // 自己启动的 osk 用进程句柄定位主窗口：FindWindow 按类名在部分机器/时序下取不到，
            // oskBounds 一旦恒空，pid 认领与关闭链路就一起失效（CF-193：能弹但关不掉、bounds 恒 0）。
            IntPtr osk = IntPtr.Zero;
            Process owned = oskProcess;
            if (owned != null)
            {
                try
                {
                    owned.Refresh();
                    if (owned.HasExited)
                    {
                        oskProcess = null;
                        oskPid = 0;
                        owned.Dispose();
                    }
                    else
                    {
                        osk = owned.MainWindowHandle;
                        if (oskPid == 0) oskPid = owned.Id;
                    }
                }
                catch (InvalidOperationException) { oskProcess = null; oskPid = 0; }
            }
            if (osk == IntPtr.Zero) osk = Native.FindWindow("OSKMainClass", null);
            // osk 不一定是自己拉起来的（系统 InputPane / 用户手动点），FindWindow 也可能取不到；
            // 再按进程名兜一层，用 osk 自己的 MainWindowHandle（真机实测非 0）。
            if (osk == IntPtr.Zero) osk = OskWindowByProcess();
            // 兜底找到的窗口若是我们自己启动的那只 osk（oskStarted 只是本周期拉过），认领其 pid，
            // 让 Owns() 成立——否则「osk 抢前台 → 把焦点还给编辑器」那段逻辑不会执行（CF-195 遗留）。
            if (osk != IntPtr.Zero && oskPid == 0 && oskStarted)
            {
                int windowPid;
                if (Native.GetWindowThreadProcessId(osk, out windowPid) != 0 && windowPid != 0) oskPid = windowPid;
            }
            Source = owned != null && osk != IntPtr.Zero ? "owned" : (osk != IntPtr.Zero ? "proc" : "none");
            Rectangle touchBounds = TouchBounds(legacy);
            Rectangle oskBounds = WindowBounds(osk);
            if (!oskBounds.IsEmpty && Owns(osk))
            {
                if (Native.GetForegroundWindow() == osk && oskEditor != IntPtr.Zero)
                    Native.SetForegroundWindow(oskEditor);
                if (!touchBounds.IsEmpty) CloseOwnedOnScreenKeyboard(osk);
            }
            if (!Pending) return !touchBounds.IsEmpty ? touchBounds : oskBounds;

            if (show)
            {
                bool focusLost = editor != Native.GetForegroundWindow();
                // 启动期宽限：键盘还没出现时，osk/TabTip 的拉起过程本身会短暂抢前台
                //（早先经 cmd 中转的版本甚至会弹 #32770 对话框），不能当成「用户离开输入框」，
                // 否则启动会被自己取消（CF-189：点了记事本 12 秒内 osk 进程始终 0）。
                if (focusLost && touchBounds.IsEmpty && oskBounds.IsEmpty &&
                    (DateTime.UtcNow - changedAt).TotalMilliseconds < 8000)
                    focusLost = false;
                if ((!touchBounds.IsEmpty || !oskBounds.IsEmpty) || focusLost)
                    transition.Reset();
                else if (attempt == 0)
                {
                    if (!SetWinRtVisibility(editor, true))
                    {
                        toggleRequested = TryToggle();
                        if (!toggleRequested) StartTabTip();
                    }
                    attempt++;
                }
                else if (attempt == 1 && transition.ElapsedMilliseconds >= 750)
                {
                    if (!toggleRequested) TryToggle();
                    attempt++;
                }
                else if (attempt == 2 && transition.ElapsedMilliseconds >= fallbackDelay)
                {
                    // 启动失败（权限、杀软拦截）时保留请求重试，最多三次，避免一次失败就永久没有键盘。
                    if (StartOnScreenKeyboard(osk) || oskAttempts >= 3)
                        transition.Reset();
                    else
                    {
                        oskAttempts++;
                        transition.Restart();
                    }
                }
            }
            else
            {
                CloseOwnedOnScreenKeyboard(osk);
                if (touchBounds.IsEmpty && (oskPid == 0 || transition.ElapsedMilliseconds >= 1100))
                    transition.Reset();
                else if (!touchBounds.IsEmpty && attempt == 0)
                {
                    if (!SetWinRtVisibility(editor, false)) HideTouchKeyboard(legacy);
                    attempt++;
                }
                else if (!touchBounds.IsEmpty && transition.ElapsedMilliseconds >= 350)
                {
                    HideTouchKeyboard(legacy);
                    transition.Reset();
                }
            }
            return !touchBounds.IsEmpty ? touchBounds : oskBounds;
        }

        private void HideTouchKeyboard(IntPtr legacy)
        {
            if (!WindowBounds(legacy).IsEmpty &&
                Native.PostMessage(legacy, 0x0112, new IntPtr(0xF060), IntPtr.Zero))
                return;
            TryToggle();
        }

        private Rectangle TouchBounds(IntPtr legacy)
        {
            // 没有触摸/笔硬件时触摸键盘不可能出现；但 IFrameworkInputPane.Location() 在无触摸设备的
            // 机器上仍会误报一块区域（实测 X=-1,Y=796,1921x285），若直接采信会被当成「触摸键盘已出现」，
            // 进而在 Update 里把刚拉起的 osk 关掉（重开键盘 ~878ms 自杀）。
            if (!TouchCapable()) return Rectangle.Empty;
            // 同理：WinRT 可能先返回区域、IP 触摸键盘窗口后到。窗口没真画出来就不算出现。
            Rectangle window = WindowBounds(legacy);
            if (window.IsEmpty) return Rectangle.Empty;
            if (!triedView)
            {
                triedView = true;
                try { view = (IFrameworkInputPane)CreateComObject(windowPaneClass); }
                catch (InvalidCastException) { }
            }
            try
            {
                Native.Rect area;
                if (view != null && view.Location(out area) >= 0 &&
                    area.Right > area.Left && area.Bottom > area.Top) return area.Bounds;
            }
            catch (COMException) { }
            return window;
        }

        private static Rectangle WindowBounds(IntPtr window)
        {
            Native.Rect rect;
            if (window != IntPtr.Zero && Native.IsWindowEnabled(window) && Native.IsWindowVisible(window) &&
                !Native.IsIconic(window) && Native.GetWindowRect(window, out rect))
            {
                Rectangle area = rect.Bounds;
                if (area.Width > 0 && area.Height > 0 && System.Windows.Forms.SystemInformation.VirtualScreen.IntersectsWith(area))
                    return area;
            }
            return Rectangle.Empty;
        }

        // 按进程名找 osk 主窗口：不依赖窗口类名，也不需要是我们自己启动的（只读，不用于 Kill）。
        // 真机（CF-195）实测：外部 Get-Process 能看到非 0 MainWindowHandle，但进程内直接读可能是 0
        // （刚建窗口 / 属子窗口），所以先 Refresh 再读，仍为 0 就 EnumWindows 按 pid 找可见顶层窗口。
        private static IntPtr OskWindowByProcess()
        {
            Process[] all;
            try { all = Process.GetProcessesByName("osk"); }
            catch (InvalidOperationException) { return IntPtr.Zero; }
            try
            {
                foreach (Process p in all)
                {
                    try
                    {
                        p.Refresh();
                        if (p.MainWindowHandle != IntPtr.Zero) return p.MainWindowHandle;
                    }
                    catch (InvalidOperationException) { }
                }
                foreach (Process p in all)
                {
                    int pid;
                    try { pid = p.Id; }
                    catch (InvalidOperationException) { continue; }
                    IntPtr window = WindowByPid(pid);
                    if (window != IntPtr.Zero) return window;
                }
            }
            finally
            {
                foreach (Process p in all)
                {
                    try { p.Dispose(); }
                    catch (InvalidOperationException) { }
                }
            }
            return IntPtr.Zero;
        }

        private static IntPtr WindowByPid(int pid)
        {
            IntPtr found = IntPtr.Zero;
            try
            {
                Native.EnumWindows(delegate(IntPtr window, IntPtr param)
                {
                    int owner;
                    if (Native.GetWindowThreadProcessId(window, out owner) == 0 || owner != pid) return true;
                    if (!Native.IsWindowVisible(window)) return true;
                    Native.Rect rect;
                    if (!Native.GetWindowRect(window, out rect)) return true;
                    if (rect.Right - rect.Left < 60 || rect.Bottom - rect.Top < 60) return true;
                    found = window;
                    return false;
                }, IntPtr.Zero);
            }
            catch (EntryPointNotFoundException) { }
            return found;
        }

        private bool StartOnScreenKeyboard(IntPtr existing)
        {
            if (existing != IntPtr.Zero) return true;   // 窗口已经在了
            if (oskProcess != null) return true;        // 进程对象还在（窗口可能尚未出现）
            if (oskPid != 0) return true;               // 已经启动过，窗口可能还在路上
            if (oskStarting) return true;               // 后台正在启动
            if (oskStarted) return false;               // 本周期已尝试过，绝不再拉起第二个
            if ((DateTime.UtcNow - lastOskStart).TotalMilliseconds < 2000) return false;
            oskStarted = true;
            oskStarting = true;
            oskCancelled = false;
            lastOskStart = DateTime.UtcNow;
            oskEditor = editor;
            ThreadPool.QueueUserWorkItem(delegate { LaunchOsk(); });
            return true;
        }

        // 宿主按 x64 编译后，ShellExecute 能直接解析 System32\osk.exe：不需要 cmd 中转。
        // 早先经 cmd 中转的版本在部分机器上会弹 #32770 错误对话框（标题就是 osk.exe 路径），
        // 抢走前台焦点后被判成「用户离开编辑器」，启动反而被自己取消（CF-189 实测）。
        // 仍保留 WOW64 关闭：Mod DLL 这类 32 位兜底形态也走同一份代码。
        // 放到线程池执行：避免 ShellExecute 在 UI 线程泵消息、重入 90ms 的 Timer tick（曾致进程风暴与栈溢出）。
        private void LaunchOsk()
        {
            // 32 位宿主必须临时关闭 WOW64 重定向才看得到 64 位 System32 里的 osk.exe（否则 File.Exists 恒为假）。
            string file = null;
            IntPtr old = IntPtr.Zero;
            bool redirected = false;
            try { redirected = Wow64DisableWow64FsRedirection(out old); }
            catch (EntryPointNotFoundException) { }
            catch (DllNotFoundException) { }
            try
            {
                string windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                string candidate = Path.Combine(windows, "System32", "osk.exe");
                if (File.Exists(candidate)) file = candidate;
            }
            finally
            {
                if (redirected)
                {
                    try { Wow64RevertWow64FsRedirection(old); }
                    catch (EntryPointNotFoundException) { }
                    catch (DllNotFoundException) { }
                }
            }
            if (file == null) { oskStarting = false; return; }
            try
            {
                var info = new ProcessStartInfo(file);
                info.UseShellExecute = true;
                Process launcher = Process.Start(info);
                if (launcher != null)
                {
                    // 持有进程对象而不是只记 pid：关闭时靠它 Kill、取主窗口，
                    // pid 存活判断与窗口类名在实测里都靠不住（CF-193）。
                    oskProcess = launcher;
                    try { if (!oskCancelled) oskPid = launcher.Id; }
                    catch (InvalidOperationException) { }

                    // osk 冷启动慢（实测窗口可达 4.7s）：等窗口出现并按窗口 pid 校正。
                    // ShellExecute 返回的进程偶尔只是中间宿主，OSKMainClass 所在进程才是要关的那个；
                    // 这样即使 UI 线程还没来得及 Update，关闭时也能按 pid 精确 Kill。
                    for (int i = 0; i < 80 && !oskCancelled; i++)
                    {
                        IntPtr window = Native.FindWindow("OSKMainClass", null);
                        if (window != IntPtr.Zero)
                        {
                            int pid;
                            if (Native.GetWindowThreadProcessId(window, out pid) != 0 && pid != 0)
                            {
                                if (!oskCancelled) oskPid = pid;
                                break;
                            }
                        }
                        Thread.Sleep(100);
                    }
                }
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }
            finally { oskStarting = false; }
        }

        private void CloseOwnedOnScreenKeyboard(IntPtr window)
        {
            const uint close = 0x0010;
            // 先试优雅关闭；osk 经 ShellExecute 静默提权运行，普通权限的 WM_CLOSE 会被 UIPI 拒绝
            //（实测 PostMessage=False / lastError=5）。所以随后一定用自己持有的 Process 句柄 Kill 兜底，
            // 窗口还没画出来（window=0）时也要杀，否则进程会残留。
            if (window != IntPtr.Zero && Owns(window))
                Native.PostMessage(window, close, IntPtr.Zero, IntPtr.Zero);
            KillOwnedOsk();
        }

        private void KillOwnedOsk()
        {
            oskCancelled = true;
            Process owned = oskProcess;
            oskProcess = null;
            int pid = oskPid;
            bool started = oskStarted;
            oskPid = 0;
            oskStarted = false;
            oskEditor = IntPtr.Zero;
            if (owned != null)
            {
                // 有进程对象就直接关：不再看 pid 是否被认领、窗口是否已出现（CF-193 关不掉的根因）。
                try { if (!owned.HasExited) owned.Kill(); }
                catch (InvalidOperationException) { }
                catch (System.ComponentModel.Win32Exception) { }
                catch (NotSupportedException) { }
                try { owned.Dispose(); }
                catch (InvalidOperationException) { }
                return;
            }
            if (pid == 0 && started)
            {
                // 窗口还没出现时 pid 尚未认领：等后台进程起来，再按窗口 pid 补一次。
                for (int i = 0; i < 10 && oskStarting; i++) Thread.Sleep(100);
                IntPtr window = Native.FindWindow("OSKMainClass", null);
                if (window != IntPtr.Zero)
                {
                    int windowPid;
                    if (Native.GetWindowThreadProcessId(window, out windowPid) != 0) pid = windowPid;
                }
            }
            if (pid != 0) { KillByPid(pid); return; }
            if (started) KillOskByName();
        }

        // 认领不到 pid 时的兜底：只在「本次确实启动过、且刚关掉」的窗口期调用。
        private static void KillOskByName()
        {
            try
            {
                // 直接调 taskkill，不经 cmd：cmd 中转会多一个控制台进程，在部分机器上还会弹窗抢焦点。
                var info = new ProcessStartInfo("taskkill", "/f /im osk.exe");
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
                using (Process process = Process.Start(info)) { if (process != null) process.WaitForExit(1500); }
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }
        }

        private static void KillByPid(int pid)
        {
            try
            {
                using (Process process = Process.GetProcessById(pid))
                {
                    if (!process.HasExited) process.Kill();
                }
            }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
        }

        private static bool ProcessAlive(int pid)
        {
            try
            {
                using (Process process = Process.GetProcessById(pid))
                    return !process.HasExited;
            }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }
            return false;
        }

        private bool Owns(IntPtr window)
        {
            if (window == IntPtr.Zero) return false;
            int pid;
            if (Native.GetWindowThreadProcessId(window, out pid) == 0 || pid == 0) return false;
            if (pid == oskPid) return true;
            if (oskProcess != null)
            {
                try { if (oskProcess.Id == pid) return true; }
                catch (InvalidOperationException) { }
            }
            // ShellExecute 返回的 pid 可能只是 launcher，窗口实际属于另一个 osk.exe；
            // 只在「我们确实启动过」时才认领，避免误杀用户手动打开的系统键盘。
            if (oskPid == 0 && !oskStarted) return false;
            try
            {
                using (Process process = Process.GetProcessById(pid))
                    return string.Equals(process.ProcessName, "osk", StringComparison.OrdinalIgnoreCase);
            }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }
            return false;
        }

        private bool TryToggle()
        {
            try
            {
                var tip = (ITipInvocation)CreateComObject(tipClass);
                if (tip == null) return false;
                try { return tip.Toggle(Native.GetDesktopWindow()) >= 0; }
                finally { Marshal.ReleaseComObject(tip); }
            }
            catch (COMException) { }
            catch (InvalidCastException) { }
            return false;
        }

        private static void StartTabTip()
        {
            // 32 位进程的 SpecialFolder.CommonProgramFiles 会落到 Program Files (x86)，
            // 而 TabTip.exe 只在 64 位目录；x64 宿主下两者一致，这里统一优先取 64 位路径。
            string common = Environment.GetEnvironmentVariable("CommonProgramW6432");
            if (common == null || common.Length == 0)
                common = Environment.GetFolderPath(Environment.SpecialFolder.CommonProgramFiles);
            string file = Path.Combine(common, @"Microsoft Shared\Ink\TabTip.exe");
            if (!File.Exists(file)) return;
            try
            {
                using (Process.Start(file)) { }
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }
        }

        private static object CreateComObject(Guid clsid)
        {
            try { return Activator.CreateInstance(Type.GetTypeFromCLSID(clsid)); }
            catch (COMException) { return null; }
            catch (TargetInvocationException error)
            {
                if (error.InnerException is COMException) return null;
                throw;
            }
        }

        private bool SetWinRtVisibility(IntPtr owner, bool show)
        {
            if (!initialized)
            {
                initialized = true;
                try { initializedWinRt = RoInitialize(0) >= 0; }
                catch (EntryPointNotFoundException) { }
            }
            if (!initializedWinRt) return false;

            const string name = "Windows.UI.ViewManagement.InputPane";
            IntPtr className;
            if (WindowsCreateString(name, name.Length, out className) < 0) return false;
            IntPtr factory = IntPtr.Zero, inputPanel = IntPtr.Zero;
            try
            {
                Guid interop = inputPaneInteropId, version = inputPane2Id;
                if (RoGetActivationFactory(className, ref interop, out factory) < 0) return false;
                var get = (GetForWindow)GetMethod(factory, 6, typeof(GetForWindow));
                if (get(factory, owner, ref version, out inputPanel) < 0 || inputPanel == IntPtr.Zero) return false;
                var change = (ChangePane)GetMethod(inputPanel, show ? 6 : 7, typeof(ChangePane));
                byte changed;
                return change(inputPanel, out changed) >= 0 && changed != 0;
            }
            finally
            {
                if (inputPanel != IntPtr.Zero) Marshal.Release(inputPanel);
                if (factory != IntPtr.Zero) Marshal.Release(factory);
                WindowsDeleteString(className);
            }
        }

        private static Delegate GetMethod(IntPtr instance, int slot, Type signature)
        {
            return Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(Marshal.ReadIntPtr(instance), slot * IntPtr.Size), signature);
        }

        public void Dispose()
        {
            // 不依赖窗口是否存在：osk 是静默提权进程，WM_CLOSE 会被拒，必须按句柄 Kill。
            KillOwnedOsk();
            if (view != null) Marshal.ReleaseComObject(view);
            if (initializedWinRt) RoUninitialize();
        }

        [ComImport, Guid("5752238B-24F0-495A-82F1-2FD593056796"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IFrameworkInputPane
        {
            [PreserveSig] int Advise(IntPtr window, IntPtr handler, out uint cookie);
            [PreserveSig] int AdviseWithHWND(IntPtr window, IntPtr handler, out uint cookie);
            [PreserveSig] int Unadvise(uint cookie);
            [PreserveSig] int Location(out Native.Rect rect);
        }

        [ComImport, Guid("37C994E7-432B-4834-A2F7-DCE1F13B834B"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface ITipInvocation
        {
            [PreserveSig] int Toggle(IntPtr desktop);
        }
    }
}
