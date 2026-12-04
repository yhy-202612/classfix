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
        private volatile FocusReading current;
        private IntPtr knownEditor;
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

        public void Enable(bool value) { enabled = value; }

        public void EditorFocused(IntPtr window) { Interlocked.Exchange(ref knownEditor, window); }

        private void FollowFocus(InputPane pane)
        {
            if (!enabled || stopping)
            {
                if (lastEditor != IntPtr.Zero) pane.Change(lastEditor, false);
                previous = null;
                lastEditor = IntPtr.Zero;
                return;
            }

            FocusReading focus = current;
            IntPtr editor = Interlocked.CompareExchange(ref knownEditor, IntPtr.Zero, IntPtr.Zero);
            IntPtr foreground = Native.GetForegroundWindow();
            if (editor != IntPtr.Zero && Native.IsWindowVisible(editor))
            {
                IntPtr root = Native.GetAncestor(editor, 2);
                int pid;
                uint thread = Native.GetWindowThreadProcessId(root, out pid);
                if (thread != 0 && thread == Native.GetWindowThreadProcessId(foreground, out pid))
                    focus = new FocusReading(FocusKind.Editable, foreground, editor);
            }
            if (focus == null || focus.Kind == FocusKind.Unknown || focus.Kind == FocusKind.Keyboard ||
                focus.Foreground != foreground || focus.SameAs(previous))
                return;

            previous = focus;
            if (focus.Kind == FocusKind.Editable)
            {
                lastEditor = focus.EditorWindow;
                pane.Change(lastEditor, true);
            }
            else if (lastEditor != IntPtr.Zero)
            {
                pane.Change(lastEditor, false);
                lastEditor = IntPtr.Zero;
            }
        }

        private void ControlPane()
        {
            using (var pane = new InputPane())
            using (var timer = new System.Windows.Forms.Timer { Interval = 90 })
            {
                bool ticking = false;
                timer.Tick += delegate
                {
                    // Windows COM and shell activation can pump messages on this STA.
                    if (ticking) return;
                    ticking = true;
                    try
                    {
                        FollowFocus(pane);
                        Rectangle bounds = enabled || stopping || pane.Pending ? pane.Update() : Rectangle.Empty;
                        lock (paneLock) paneBounds = bounds;
                    }
                    catch (ExternalException) { }
                    catch (EntryPointNotFoundException) { }
                    catch (NotImplementedException) { }
                    catch (TypeLoadException) { }
                    catch (InvalidOperationException) { }
                    finally { ticking = false; }
                    if (stopping && !pane.Pending) System.Windows.Forms.Application.ExitThread();
                };
                timer.Start();
                System.Windows.Forms.Application.Run();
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
                else
                {
                    candidate = null;
                    current = null;
                }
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
            bool textControl = view.ControlType == ControlType.Edit || view.ControlType == ControlType.Document ||
                               view.ControlType == ControlType.ComboBox;
            if (textControl && element.TryGetCurrentPattern(ValuePattern.Pattern, out pattern))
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

        private sealed class FocusReading
        {
            internal readonly FocusKind Kind;
            internal readonly IntPtr Foreground;
            internal IntPtr EditorWindow
            {
                get
                {
                    IntPtr root = Native.GetAncestor(window, 2); // GA_ROOT, without crossing an owner.
                    return root == IntPtr.Zero ? Foreground : root;
                }
            }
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
        private bool nativeShowRequested;
        private readonly Stopwatch paneVisibleFor = new Stopwatch();
        private readonly object oskGate = new object();
        private Process oskProcess;
        private bool oskStarting;
        private bool disposed;
        private FallbackKeyboard fallback;
        private readonly int fallbackDelay = TouchCapable() ? 1900 : 1450;

        internal bool Pending { get { return transition.IsRunning; } }

        [DllImport("user32.dll")]
        private static extern int GetSystemMetrics(int index);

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
            if (visible && !EditorThreadIsForeground(owner)) return;
            if (Pending && editor == owner && visible == show) return;
            lock (oskGate) show = visible;
            editor = owner;
            attempt = 0;
            nativeShowRequested = false;
            paneVisibleFor.Reset();
            transition.Restart();
        }

        private static bool EditorThreadIsForeground(IntPtr editor)
        {
            IntPtr foreground = Native.GetForegroundWindow();
            if (editor == foreground) return editor != IntPtr.Zero;
            int pid;
            uint thread = Native.GetWindowThreadProcessId(editor, out pid);
            return thread != 0 && Native.GetWindowThreadProcessId(foreground, out pid) == thread;
        }

        internal Rectangle Update()
        {
            IntPtr legacy = Native.FindWindow("IPTip_Main_Window", null);
            Rectangle touchBounds = TouchBounds(legacy);
            IntPtr osk = OnScreenKeyboardWindow();
            Rectangle oskBounds = WindowBounds(osk);
            if (show && !oskBounds.IsEmpty && Owns(osk) && Native.GetForegroundWindow() == osk)
                Native.SetForegroundWindow(editor);

            if (show && fallback != null && fallback.Visible)
            {
                fallback.Present(editor);
                return fallback.Bounds;
            }
            if (show && Pending)
            {
                if (!touchBounds.IsEmpty || !oskBounds.IsEmpty)
                {
                    if (!paneVisibleFor.IsRunning) paneVisibleFor.Start();
                    if (paneVisibleFor.ElapsedMilliseconds >= 1500) transition.Reset();
                }
                else if (transition.ElapsedMilliseconds >= 10000)
                    transition.Reset();
                else if (EditorThreadIsForeground(editor))
                {
                    paneVisibleFor.Reset();
                    TryShow();
                }
            }
            else if (!show && Pending)
                TryHide(legacy, touchBounds);

            return !touchBounds.IsEmpty ? touchBounds : oskBounds;
        }

        private void TryShow()
        {
            if (attempt == 0)
            {
                nativeShowRequested = SetWinRtVisibility(editor, true);
                if (!nativeShowRequested)
                {
                    nativeShowRequested = TryToggle();
                    if (!nativeShowRequested) StartTabTip();
                }
                attempt++;
            }
            else if (attempt == 1 && transition.ElapsedMilliseconds >= 750)
            {
                if (!nativeShowRequested) TryToggle();
                attempt++;
            }
            else if (attempt == 2 && transition.ElapsedMilliseconds >= fallbackDelay)
            {
                StartOnScreenKeyboard();
                attempt++;
            }
            else if (attempt == 3 && transition.ElapsedMilliseconds >= 3200)
            {
                CloseOwnedOnScreenKeyboard();
                if (fallback == null) fallback = new FallbackKeyboard();
                fallback.Present(editor);
                transition.Reset();
            }
        }

        private void TryHide(IntPtr legacy, Rectangle touchBounds)
        {
            if (fallback != null && fallback.Visible) fallback.ResetAndHide();
            CloseOwnedOnScreenKeyboard();
            if (attempt == 0)
            {
                // Cancel a pending native show too. It may not have drawn a window yet.
                if (!SetWinRtVisibility(editor, false) && !touchBounds.IsEmpty) HideTouchKeyboard(legacy);
                attempt++;
            }
            else if (transition.ElapsedMilliseconds >= 650)
            {
                if (!touchBounds.IsEmpty) HideTouchKeyboard(legacy);
                transition.Reset();
            }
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
            // Some Windows versions expose only a TextInputHost window for the touch keyboard.
            Rectangle window = WindowBounds(legacy);
            if (!window.IsEmpty) return window;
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
                    area.Right > area.Left && area.Bottom > area.Top && HasModernTouchWindow(area.Bounds))
                    return area.Bounds;
            }
            catch (COMException) { }
            return Rectangle.Empty;
        }

        private static bool HasModernTouchWindow(Rectangle area)
        {
            bool visible = false;
            Native.EnumWindows(delegate(IntPtr window, IntPtr unused)
            {
                string kind = Native.ClassName(window);
                if (kind != "Windows.UI.Core.CoreWindow" && kind != "IPTipHost" &&
                    kind != "Microsoft.UI.Content.DesktopChildSiteBridge") return true;
                Rectangle overlap = Rectangle.Intersect(WindowBounds(window), area);
                if (overlap.Width < area.Width * 0.7 || overlap.Height < area.Height * 0.7) return true;
                int pid;
                Native.GetWindowThreadProcessId(window, out pid);
                try
                {
                    using (Process process = Process.GetProcessById(pid))
                        visible = process.ProcessName.Equals("TextInputHost", StringComparison.OrdinalIgnoreCase);
                }
                catch (ArgumentException) { }
                catch (InvalidOperationException) { }
                return !visible;
            }, IntPtr.Zero);
            return visible;
        }

        private static Rectangle WindowBounds(IntPtr window)
        {
            Native.Rect rect;
            if (window != IntPtr.Zero && Native.IsWindowEnabled(window) && Native.Visible(window) && Native.GetWindowRect(window, out rect))
            {
                Rectangle area = rect.Bounds;
                if (area.Width > 0 && area.Height > 0 && System.Windows.Forms.SystemInformation.VirtualScreen.IntersectsWith(area))
                    return area;
            }
            return Rectangle.Empty;
        }

        private IntPtr OnScreenKeyboardWindow()
        {
            lock (oskGate)
            {
                if (oskProcess != null)
                {
                    oskProcess.Refresh();
                    if (!oskProcess.HasExited)
                    {
                        IntPtr window = oskProcess.MainWindowHandle;
                        if (window != IntPtr.Zero) return window;
                        window = WindowByPid(oskProcess.Id);
                        if (window != IntPtr.Zero) return window;
                    }
                    else
                    {
                        oskProcess.Dispose();
                        oskProcess = null;
                    }
                }
            }
            return Native.FindWindow("OSKMainClass", null);
        }

        private static IntPtr WindowByPid(int pid)
        {
            IntPtr found = IntPtr.Zero;
            Native.EnumWindows(delegate(IntPtr window, IntPtr unused)
            {
                int owner;
                Native.GetWindowThreadProcessId(window, out owner);
                if (owner != pid || WindowBounds(window).IsEmpty) return true;
                found = window;
                return false;
            }, IntPtr.Zero);
            return found;
        }

        private bool Owns(IntPtr window)
        {
            int pid;
            Native.GetWindowThreadProcessId(window, out pid);
            lock (oskGate) return oskProcess != null && oskProcess.Id == pid;
        }

        private void StartOnScreenKeyboard()
        {
            lock (oskGate)
            {
                if (disposed || !show || oskStarting || oskProcess != null) return;
                oskStarting = true;
            }
            ThreadPool.QueueUserWorkItem(delegate { LaunchOsk(); });
        }

        private void LaunchOsk()
        {
            Process launched = null;
            try
            {
                string windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                string system = Environment.Is64BitOperatingSystem && !Environment.Is64BitProcess ? "Sysnative" : "System32";
                var info = new ProcessStartInfo(Path.Combine(windows, system, "osk.exe")) { UseShellExecute = true };
                launched = Process.Start(info);
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }
            finally
            {
                lock (oskGate)
                {
                    if (show && !disposed) { oskProcess = launched; launched = null; }
                    oskStarting = false;
                }
                CloseProcess(launched);
            }
        }

        private void CloseOwnedOnScreenKeyboard()
        {
            Process process;
            lock (oskGate)
            {
                process = oskProcess;
                oskProcess = null;
            }
            CloseProcess(process);
        }

        private static void CloseProcess(Process process)
        {
            if (process == null) return;
            using (process)
            {
                try
                {
                    if (!process.HasExited && (!process.CloseMainWindow() || !process.WaitForExit(250)))
                        process.Kill();
                }
                catch (System.ComponentModel.Win32Exception) { }
                catch (InvalidOperationException) { }
            }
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
                using (Process.Start(new ProcessStartInfo(file) { UseShellExecute = false })) { }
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
            lock (oskGate) disposed = true;
            if (fallback != null) fallback.Dispose();
            CloseOwnedOnScreenKeyboard();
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
