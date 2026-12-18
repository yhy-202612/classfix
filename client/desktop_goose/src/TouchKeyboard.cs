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
    internal sealed class TouchKeyboard : IKeyboardPane
    {
        private readonly object paneLock = new object();
        private readonly Thread controls;
        private volatile bool stopping;
        private volatile bool enabled;
        private Rectangle paneBounds;
        private volatile AutomationProbe probe;
        private IntPtr lastForeground;
        private bool keyboardWindow;

        // Only the non-native path consults UIA. A blocked provider must never delay
        // a Win32 caret or publish a result for a field that has since lost focus.
        private sealed class AutomationProbe
        {
            internal readonly IntPtr Foreground, Focus;
            internal volatile int[] WritableElement;

            internal AutomationProbe(IntPtr foreground, IntPtr focus)
            {
                Foreground = foreground;
                Focus = focus;
            }
        }

        internal TouchKeyboard()
        {
            var worker = new Thread(WatchAutomation) { IsBackground = true, Name = "Touch keyboard accessibility" };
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

        private void FollowFocus(InputPane pane)
        {
            if (!enabled || stopping)
            {
                probe = null;
                pane.Cancel();
                return;
            }

            IntPtr foreground = Native.GetForegroundWindow(), focus, caret;
            bool inMenu;
            if (!Native.TryReadFocus(foreground, out focus, out caret, out inMenu) || inMenu)
            {
                probe = null;
                pane.Cancel();
                return;
            }
            if (lastForeground != foreground)
            {
                int pid;
                Native.GetWindowThreadProcessId(foreground, out pid);
                string name = Native.ClassName(foreground);
                keyboardWindow = name == "IPTip_Main_Window" || name == "IPTipHost" ||
                                 name == "OSKMainClass" || IsKeyboardProcess(pid);
                lastForeground = foreground;
            }
            if (keyboardWindow)
            {
                probe = null;
                pane.Cancel();
                return;
            }

            if (caret != IntPtr.Zero)
            {
                probe = null;
                pane.Observe(foreground, focus != IntPtr.Zero ? focus : caret, null);
                return;
            }
            if (focus == IntPtr.Zero || Native.IsNativeEditor(focus))
            {
                // A Win32 edit without a caret is not an invitation to reopen the pane.
                probe = null;
                pane.Cancel();
                return;
            }

            AutomationProbe target = probe;
            if (target == null || target.Foreground != foreground || target.Focus != focus)
                probe = target = new AutomationProbe(foreground, focus);
            int[] element = target.WritableElement;
            if (element != null) pane.Observe(foreground, focus, element);
            else pane.Cancel();
        }

        private void ControlPane()
        {
            using (var pane = new InputPane())
            using (var bar = new SpeechBar())
            using (var dispatcher = new System.Windows.Forms.Control())
            using (var timer = new System.Windows.Forms.Timer { Interval = 40 })
            {
                bool ticking = false;
                System.Windows.Forms.MethodInvoker tick = delegate
                {
                    // COM and shell activation can pump messages on this STA.
                    if (ticking) return;
                    ticking = true;
                    try
                    {
                        FollowFocus(pane);
                        Rectangle area = enabled && !stopping ? pane.Bounds : Rectangle.Empty;
                        lock (paneLock) paneBounds = area;
                        bar.Place(area);
                    }
                    catch (ExternalException) { }
                    catch (EntryPointNotFoundException) { }
                    catch (NotImplementedException) { }
                    catch (TypeLoadException) { }
                    catch (InvalidOperationException) { }
                    finally { ticking = false; }
                    if (stopping) System.Windows.Forms.Application.ExitThread();
                };

                // Post out of the accessibility callback before calling COM. The timer
                // covers existing carets and apps that don't send EVENT_OBJECT_SHOW.
                var handle = dispatcher.Handle;
                const uint objectShow = 0x8002;
                const int caretId = -8;
                Native.WinEventHandler onShow = delegate(IntPtr hook, uint evt, IntPtr window,
                    int objectId, int child, uint thread, uint time)
                {
                    if (objectId == caretId && enabled && !stopping)
                        dispatcher.BeginInvoke(tick);
                };
                IntPtr listener = Native.SetWinEventHook(objectShow, objectShow, IntPtr.Zero, onShow, 0, 0, 0);
                try
                {
                    timer.Tick += delegate { tick(); };
                    timer.Start();
                    System.Windows.Forms.Application.Run();
                }
                finally
                {
                    if (listener != IntPtr.Zero) Native.UnhookWinEvent(listener);
                    GC.KeepAlive(onShow);
                }
            }
        }

        private void WatchAutomation()
        {
            while (!stopping)
            {
                AutomationProbe target = probe;
                if (enabled && target != null)
                {
                    try { target.WritableElement = ReadAutomationFocus(target.Foreground); }
                    catch (FileNotFoundException) { return; }
                    catch (TypeLoadException) { return; }
                }
                Thread.Sleep(75);
            }
        }

        private static int[] ReadAutomationFocus(IntPtr foreground)
        {
            try
            {
                var element = AutomationElement.FocusedElement;
                if (element == null) return null;
                var view = element.Current;
                int processId;
                Native.GetWindowThreadProcessId(foreground, out processId);
                if (view.ProcessId != processId || !view.HasKeyboardFocus || !view.IsEnabled ||
                    Writable(element, view) != true) return null;
                return element.GetRuntimeId();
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

        internal static bool IsKeyboardProcess(int id)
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
        private readonly KeyboardActivation activation = new KeyboardActivation();
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private long nextCheck;
        private Rectangle bounds;
        private bool invoked;
        private bool bootstrapped;

        internal Rectangle Bounds
        {
            get
            {
                if (clock.ElapsedMilliseconds >= nextCheck)
                {
                    bool ignored;
                    RefreshBounds(out ignored);
                }
                return bounds;
            }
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

        internal void Cancel()
        {
            activation.Reset();
        }

        internal void Observe(IntPtr foreground, IntPtr focus, int[] element)
        {
            activation.Observe(foreground, focus, element, clock.ElapsedMilliseconds);
            if (!activation.Pending) return;

            bool knownHidden;
            RefreshBounds(out knownHidden);
            if (Native.GetForegroundWindow() != foreground) { Cancel(); return; }
            KeyboardActivation.Step step = activation.Next(!bounds.IsEmpty, clock.ElapsedMilliseconds);
            if (step == KeyboardActivation.Step.Show)
            {
                invoked = bootstrapped = false;
                if (TryShowWinRt(foreground)) return;
                // An external editor may decline WinRT activation. Try the system
                // touch service immediately if Windows confirms the pane is hidden.
                if (knownHidden && InvokeIfStillHidden(foreground)) return;
                if (Native.GetForegroundWindow() != foreground) return;
                StartTabTip();
                bootstrapped = true;
            }
            else if (step == KeyboardActivation.Step.InvokeIfHidden)
            {
                if (!invoked && knownHidden && InvokeIfStillHidden(foreground)) return;
                if (!bootstrapped && Native.GetForegroundWindow() == foreground) StartTabTip();
            }
            else if (step == KeyboardActivation.Step.RetryShow)
            {
                TryShowWinRt(foreground);
            }
        }

        private void RefreshBounds(out bool knownHidden)
        {
            nextCheck = clock.ElapsedMilliseconds + 160;
            knownHidden = false;
            bounds = WindowBounds(Native.FindWindow("IPTip_Main_Window", null));
            if (!bounds.IsEmpty) return;
            if (!triedView)
            {
                triedView = true;
                try { view = (IFrameworkInputPane)CreateComObject(windowPaneClass); }
                catch (InvalidCastException) { }
            }
            try
            {
                Native.Rect area;
                if (view == null || view.Location(out area) < 0) return;
                // Win11 can report a valid pane without a legacy IPTip window.
                if (area.Right > area.Left && area.Bottom > area.Top) bounds = area.Bounds;
                else knownHidden = true;
            }
            catch (COMException)
            {
                Marshal.ReleaseComObject(view);
                view = null;
                triedView = false;
            }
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

        // A floating keyboard need not occlude the caller's client area. Never
        // toggle while the modern input host has a visible panel of its own.
        private static bool VisibleInputHost()
        {
            bool found = false;
            Native.EnumWindows(delegate(IntPtr window, IntPtr unused)
            {
                string kind = Native.ClassName(window);
                if (kind != "Windows.UI.Core.CoreWindow" && kind != "IPTipHost" &&
                    kind != "Microsoft.UI.Content.DesktopChildSiteBridge") return true;
                if (WindowBounds(window).IsEmpty) return true;
                int pid;
                Native.GetWindowThreadProcessId(window, out pid);
                found = TouchKeyboard.IsKeyboardProcess(pid);
                return !found;
            }, IntPtr.Zero);
            return found;
        }

        private bool InvokeIfStillHidden(IntPtr foreground)
        {
            try
            {
                var tip = (ITipInvocation)CreateComObject(tipClass);
                if (tip == null) return false;
                try
                {
                    bool hidden;
                    RefreshBounds(out hidden);
                    if (!hidden || VisibleInputHost()) return true;
                    if (Native.GetForegroundWindow() != foreground) return false;
                    // Mark the attempt before entering COM, including failed HRESULTs.
                    invoked = true;
                    return tip.Toggle(Native.GetDesktopWindow()) >= 0;
                }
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

        private bool TryShowWinRt(IntPtr owner)
        {
            if (!initialized)
            {
                initialized = true;
                try { initializedWinRt = RoInitialize(0) >= 0; }
                catch (EntryPointNotFoundException) { }
                catch (DllNotFoundException) { }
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
                var change = (ChangePane)GetMethod(inputPanel, 6, typeof(ChangePane));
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
