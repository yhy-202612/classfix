using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace ClassroomGoose
{
    internal static class Native
    {
        internal const int NoActivate = 0x08000000;
        internal const int ToolWindow = 0x00000080;
        internal const int Transparent = 0x00000020;
        private const uint NoMove = 0x0002;
        private const uint NoSize = 0x0001;
        private const uint NoZOrder = 0x0004;
        private const uint NoActivatePosition = 0x0010;
        internal const int WindowPositionChanging = 0x0046;

        internal static void KeepWindowBehindChat(IntPtr placement)
        {
            var position = (WindowPosition)Marshal.PtrToStructure(placement, typeof(WindowPosition));
            position.Flags |= NoZOrder | NoActivatePosition;
            Marshal.StructureToPtr(position, placement, false);
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct Rect
        {
            internal int Left, Top, Right, Bottom;
            internal Rectangle Bounds { get { return Rectangle.FromLTRB(Left, Top, Right, Bottom); } }
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct WindowPosition
        {
            internal IntPtr Window, InsertAfter;
            internal int X, Y, Width, Height;
            internal uint Flags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct GuiThreadInfo
        {
            internal int Size, Flags;
            internal IntPtr Active, Focus, Capture, MenuOwner, MoveSize, Caret;
            internal Rect CaretRectangle;
        }

        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")]
        private static extern bool SystemParametersInfo(uint action, uint parameter, out int value, uint flags);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")]
        internal static extern IntPtr GetAncestor(IntPtr window, uint type);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetDesktopWindow();
        [DllImport("user32.dll")]
        private static extern IntPtr GetShellWindow();
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        internal static extern IntPtr FindWindow(string className, string name);
        [DllImport("user32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        private static extern IntPtr GetPropW(IntPtr window, string name);
        internal delegate bool EnumWindowsProc(IntPtr window, IntPtr param);
        [DllImport("user32.dll")]
        internal static extern bool EnumWindows(EnumWindowsProc callback, IntPtr param);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string className, string name);
        [DllImport("user32.dll")]
        internal static extern bool IsWindowVisible(IntPtr window);
        [DllImport("user32.dll")]
        internal static extern bool IsWindowEnabled(IntPtr window);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongW")]
        private static extern int GetWindowLong(IntPtr window, int index);
        [DllImport("user32.dll", EntryPoint = "SetWindowLongW")]
        private static extern int SetWindowLong(IntPtr window, int index, int value);
        [DllImport("user32.dll")]
        internal static extern bool IsIconic(IntPtr window);
        [DllImport("user32.dll")]
        private static extern bool IsZoomed(IntPtr window);
        [DllImport("user32.dll")]
        internal static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")]
        internal static extern uint GetWindowThreadProcessId(IntPtr window, out int process);
        [DllImport("user32.dll")]
        private static extern bool GetGUIThreadInfo(uint thread, ref GuiThreadInfo info);
        [DllImport("user32.dll")]
        internal static extern bool GetWindowRect(IntPtr window, out Rect rect);
        internal delegate void WinEventHandler(IntPtr hook, uint evt, IntPtr window, int objectId,
                                               int childId, uint thread, uint time);
        [DllImport("user32.dll")]
        internal static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module,
            WinEventHandler callback, uint process, uint thread, uint flags);
        [DllImport("user32.dll")]
        internal static extern bool UnhookWinEvent(IntPtr hook);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr window, StringBuilder name, int size);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr window, int property, out int value, int size);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr window, int property, out Rect value, int size);
        [DllImport("user32.dll")]
        private static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
        [DllImport("user32.dll")]
        internal static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);
        [DllImport("user32.dll")]
        internal static extern bool UnregisterHotKey(IntPtr window, int id);
        [DllImport("user32.dll")]
        internal static extern bool PostMessage(IntPtr window, uint message, IntPtr wParam, IntPtr lParam);
        [DllImport("winmm.dll", CharSet = CharSet.Unicode)]
        internal static extern int mciSendString(string command, StringBuilder response, int length, IntPtr callback);

        internal static bool AnimationsEnabled()
        {
            int enabled;
            const uint clientAreaAnimation = 0x1042;
            return !SystemParametersInfo(clientAreaAnimation, 0, out enabled, 0) || enabled != 0;
        }

        internal static string ClassName(IntPtr window)
        {
            var buffer = new StringBuilder(160);
            GetClassName(window, buffer, buffer.Capacity);
            return buffer.ToString();
        }

        internal static bool TryReadFocus(IntPtr foreground, out IntPtr focus, out IntPtr caret, out bool inMenu)
        {
            focus = caret = IntPtr.Zero;
            inMenu = false;
            var info = new GuiThreadInfo { Size = Marshal.SizeOf(typeof(GuiThreadInfo)) };
            // Thread 0 follows the actual foreground input queue, including attached GUI threads.
            if (foreground == IntPtr.Zero || !GetGUIThreadInfo(0, ref info) ||
                GetForegroundWindow() != foreground) return false;
            const int menuOrMove = 0x1E;
            inMenu = (info.Flags & menuOrMove) != 0;
            focus = info.Focus;
            // hwndCaret may belong to a separate child/host. GUI_CARETBLINKING is not presence.
            if (!inMenu) caret = info.Caret;
            return true;
        }

        internal static bool IsNativeEditor(IntPtr focus)
        {
            string type = ClassName(focus);
            return type.Equals("Edit", StringComparison.OrdinalIgnoreCase) ||
                   type.StartsWith("RichEdit", StringComparison.OrdinalIgnoreCase) ||
                   type.StartsWith("WindowsForms10.EDIT.", StringComparison.OrdinalIgnoreCase) ||
                   type.StartsWith("WindowsForms10.RichEdit", StringComparison.OrdinalIgnoreCase);
        }

        internal static void RaiseWithoutFocus(IntPtr window)
        {
            SetWindowPos(window, new IntPtr(-1), 0, 0, 0, 0, NoMove | NoSize | NoActivatePosition);
        }

        internal static void KeepBehind(IntPtr placement, IntPtr front)
        {
            var position = (WindowPosition)Marshal.PtrToStructure(placement, typeof(WindowPosition));
            if ((position.Flags & NoZOrder) != 0) return;
            position.InsertAfter = front;
            Marshal.StructureToPtr(position, placement, false);
        }

        internal static void PlaceBehindWithoutFocus(IntPtr window, IntPtr front)
        {
            SetWindowPos(window, front, 0, 0, 0, 0, NoMove | NoSize | NoActivatePosition);
        }

        internal static void SetGooseWindowStyle(IntPtr window, bool clickThrough)
        {
            const int extendedStyle = -20;
            int style = GetWindowLong(window, extendedStyle) | NoActivate | ToolWindow;
            SetWindowLong(window, extendedStyle, clickThrough ? style | Transparent : style & ~Transparent);
        }

        internal static void SetWindowActivation(IntPtr window, bool allow)
        {
            const int extendedStyle = -20;
            int style = GetWindowLong(window, extendedStyle);
            SetWindowLong(window, extendedStyle, allow ? style & ~NoActivate : style | NoActivate);
        }

        internal static IntPtr SlideshowWindow()
        {
            IntPtr slide = GetForegroundWindow();
            if (ClassName(slide) == "screenClass" && Visible(slide)) return slide;
            slide = IntPtr.Zero;
            while ((slide = FindWindowEx(IntPtr.Zero, slide, "screenClass", null)) != IntPtr.Zero)
                if (Visible(slide)) return slide;
            return IntPtr.Zero;
        }

        internal static IntPtr FullScreenWindow(int ownPid, IntPtr previewHost)
        {
            IntPtr window = GetForegroundWindow();
            return IsFullScreenWindow(window, ownPid, previewHost) ? window : IntPtr.Zero;
        }

        internal static bool IsFullScreenWindow(IntPtr window, int ownPid, IntPtr previewHost)
        {
            if (window == previewHost || !Visible(window) || GetPropW(window, "EveTech.CaptureOverlay") != IntPtr.Zero)
                return false;
            int pid;
            GetWindowThreadProcessId(window, out pid);
            if (pid == ownPid || IsShellSurface(window, pid)) return false;
            const int windowStyle = -16;
            const int caption = 0x00C00000;
            if (IsZoomed(window) && (GetWindowLong(window, windowStyle) & caption) == caption)
                return false;
            Rect windowRect;
            if (!GetWindowRect(window, out windowRect)) return false;
            Rectangle screen = Screen.FromHandle(window).Bounds;
            Rect frame;
            const int extendedFrameBounds = 9;
            return FitsDisplay(windowRect, screen) ||
                   (DwmGetWindowAttribute(window, extendedFrameBounds, out frame, Marshal.SizeOf(typeof(Rect))) == 0 &&
                    FitsDisplay(frame, screen));
        }

        private static bool IsShellSurface(IntPtr window, int pid)
        {
            string windowClass = ClassName(window);
            if (IsTaskbarSurface(windowClass)) return true;
            const uint rootOwner = 3;
            IntPtr owner = GetAncestor(window, rootOwner);
            if (owner != IntPtr.Zero && owner != window && IsTaskbarSurface(ClassName(owner))) return true;

            int shellPid;
            GetWindowThreadProcessId(GetShellWindow(), out shellPid);
            // Keep real File Explorer windows eligible for F11 while excluding shell-hosted previews.
            return shellPid != 0 && pid == shellPid && windowClass != "CabinetWClass" && windowClass != "ExploreWClass";
        }

        private static bool IsTaskbarSurface(string windowClass)
        {
            return windowClass == "Progman" || windowClass == "WorkerW" ||
                   windowClass == "Shell_TrayWnd" || windowClass == "Shell_SecondaryTrayWnd" ||
                   windowClass == "TaskListThumbnailWnd" || windowClass == "TaskbarThumbnailWindow";
        }

        private static bool FitsDisplay(Rect window, Rectangle screen)
        {
            const int tolerance = 2;
            return Math.Abs(window.Left - screen.Left) <= tolerance && Math.Abs(window.Top - screen.Top) <= tolerance &&
                   Math.Abs(window.Right - screen.Right) <= tolerance && Math.Abs(window.Bottom - screen.Bottom) <= tolerance;
        }

        internal static bool Visible(IntPtr window)
        {
            if (window == IntPtr.Zero || !IsWindowVisible(window) || IsIconic(window)) return false;
            int cloaked;
            return DwmGetWindowAttribute(window, 14, out cloaked, sizeof(int)) != 0 || cloaked == 0;
        }
    }
}
