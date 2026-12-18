using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Speech.Recognition;
using System.Windows.Forms;

namespace ClassroomGoose
{
    // A small no-activate bar above the Windows touch keyboard. Clicking it
    // starts the installed System.Speech dictation recognizer (zh-CN is
    // preferred) and injects recognized text into the original input field.
    // If no recognizer or microphone is usable it falls back to Win+H, the
    // system Voice Typing panel.
    internal sealed class SpeechBar : Form
    {
        private const int BarWidth = 110;
        private const int BarHeight = 30;
        private const int WsExNoActivate = 0x08000000;
        private const int WsExToolWindow = 0x00000080;
        private const uint SwpNoActivate = 0x0010;
        private const uint SwpShowWindow = 0x0040;
        private const uint SwpHideWindow = 0x0080;
        private const uint SwpNoMove = 0x0002;
        private const uint SwpNoSize = 0x0001;
        private const uint SwpNoZOrder = 0x0004;
        private const uint KeyEventUnicode = 0x0004;
        private const uint KeyEventKeyUp = 0x0002;
        private const uint InputKeyboard = 1;

        private readonly Timer transientTimer = new Timer { Interval = 2500 };
        private readonly Timer listenTimer = new Timer { Interval = 1000 };
        private readonly Stopwatch listenClock = new Stopwatch();
        private SpeechRecognitionEngine engine;
        private bool listening;
        private bool barVisible;
        private IntPtr focusTarget;
        private string transientText;
        private Rectangle lastBounds;

        internal SpeechBar()
        {
            Text = "EveTech speech input";
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            TopMost = true;
            StartPosition = FormStartPosition.Manual;
            Size = new Size(BarWidth, BarHeight);
            BackColor = Color.FromArgb(35, 36, 41);
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.UserPaint, true);
            transientTimer.Tick += delegate
            {
                transientTimer.Stop();
                transientText = null;
                if (!IsDisposed) Invalidate();
            };
            listenTimer.Tick += delegate
            {
                if (listening && listenClock.Elapsed.TotalSeconds > 30.0) StopListening("已停止");
            };
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams value = base.CreateParams;
                value.ExStyle |= WsExNoActivate | WsExToolWindow;
                return value;
            }
        }

        protected override void WndProc(ref Message message)
        {
            // Never let a click on the bar activate it or steal the caret.
            if (message.Msg == 0x0021)
            {
                message.Result = new IntPtr(3);
                return;
            }
            base.WndProc(ref message);
        }

        internal void Place(Rectangle keyboard)
        {
            if (IsDisposed) return;
            if (keyboard.IsEmpty || keyboard.Width <= 0 || keyboard.Height <= 0)
            {
                HideBar();
                return;
            }
            Rectangle work = Screen.FromRectangle(keyboard).WorkingArea;
            int x = keyboard.Right - Width - 10;
            int y = keyboard.Top - Height - 6;
            if (x < work.Left) x = work.Left;
            if (x + Width > work.Right) x = work.Right - Width;
            if (y < work.Top) y = work.Top;
            if (y + Height > work.Bottom) y = work.Bottom - Height;
            Rectangle target = new Rectangle(x, y, Width, Height);
            if (!barVisible || target != lastBounds)
            {
                SetWindowPos(Handle, new IntPtr(-1), x, y, Width, Height,
                    SwpNoActivate | SwpShowWindow | SwpNoZOrder);
                barVisible = true;
                lastBounds = target;
                Invalidate();
            }
        }

        private void HideBar()
        {
            if (listening) StopListening(null);
            if (!barVisible) return;
            SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0,
                SwpNoActivate | SwpHideWindow | SwpNoMove | SwpNoSize | SwpNoZOrder);
            barVisible = false;
            lastBounds = Rectangle.Empty;
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left || !barVisible) return;
            IntPtr foreground = Native.GetForegroundWindow();
            if (foreground != Handle && foreground != IntPtr.Zero) focusTarget = foreground;
            // Our window is no-activate; if Windows activated it anyway, hand
            // the foreground back before recognition starts.
            if (focusTarget != IntPtr.Zero && Native.GetForegroundWindow() != focusTarget)
                Native.SetForegroundWindow(focusTarget);
            Toggle();
        }

        private void Toggle()
        {
            if (listening)
            {
                StopListening("已停止");
                return;
            }
            transientTimer.Stop();
            transientText = null;
            if (EnsureEngine() && StartListening()) return;
            TriggerWinH();
            SetTransient("已呼出系统语音输入");
        }

        private bool EnsureEngine()
        {
            if (engine != null) return true;
            SpeechRecognitionEngine created = null;
            try
            {
                var recognizers = SpeechRecognitionEngine.InstalledRecognizers();
                if (recognizers == null || recognizers.Count == 0) return false;
                RecognizerInfo chosen = null;
                foreach (RecognizerInfo info in recognizers)
                {
                    if (info.Culture != null &&
                        String.Equals(info.Culture.Name, "zh-CN", StringComparison.OrdinalIgnoreCase))
                    {
                        chosen = info;
                        break;
                    }
                }
                if (chosen == null)
                {
                    foreach (RecognizerInfo info in recognizers)
                    {
                        if (info.Culture != null && info.Culture.TwoLetterISOLanguageName == "zh")
                        {
                            chosen = info;
                            break;
                        }
                    }
                }
                if (chosen == null) chosen = recognizers[0];
                created = new SpeechRecognitionEngine(chosen);
                created.LoadGrammar(new DictationGrammar());
                created.SetInputToDefaultAudioDevice();
                created.SpeechRecognized += OnSpeechRecognized;
                created.RecognizeCompleted += OnRecognizeCompleted;
                engine = created;
                return true;
            }
            catch (Exception)
            {
                if (created != null)
                {
                    try { created.Dispose(); }
                    catch (Exception) { }
                }
                engine = null;
                return false;
            }
        }

        private bool StartListening()
        {
            try
            {
                listening = true;
                listenClock.Restart();
                listenTimer.Start();
                engine.RecognizeAsync(RecognizeMode.Multiple);
                Invalidate();
                return true;
            }
            catch (Exception)
            {
                listening = false;
                listenTimer.Stop();
                listenClock.Reset();
                return false;
            }
        }

        private void StopListening(string message)
        {
            listenTimer.Stop();
            listenClock.Reset();
            if (engine != null)
            {
                try { engine.RecognizeAsyncCancel(); }
                catch (Exception) { }
            }
            listening = false;
            if (!String.IsNullOrEmpty(message)) SetTransient(message);
            else if (!IsDisposed) Invalidate();
        }

        private void SetTransient(string message)
        {
            transientText = message;
            transientTimer.Stop();
            transientTimer.Start();
            if (!IsDisposed) Invalidate();
        }

        private void OnSpeechRecognized(object sender, SpeechRecognizedEventArgs e)
        {
            if (e == null || e.Result == null || String.IsNullOrEmpty(e.Result.Text)) return;
            string text = e.Result.Text;
            if (IsDisposed) return;
            try { BeginInvoke(new MethodInvoker(delegate { InjectText(text); })); }
            catch (InvalidOperationException) { }
        }

        private void OnRecognizeCompleted(object sender, RecognizeCompletedEventArgs e)
        {
            if (IsDisposed) return;
            try
            {
                BeginInvoke(new MethodInvoker(delegate
                {
                    if (listening) StopListening("已停止");
                }));
            }
            catch (InvalidOperationException) { }
        }

        private void InjectText(string text)
        {
            if (String.IsNullOrEmpty(text)) return;
            IntPtr foreground = Native.GetForegroundWindow();
            if (focusTarget != IntPtr.Zero && (foreground == Handle || foreground == IntPtr.Zero))
            {
                Native.SetForegroundWindow(focusTarget);
                foreground = Native.GetForegroundWindow();
            }
            SendUnicode(text);
        }

        private static void TriggerWinH()
        {
            const byte win = 0x5B, h = 0x48;
            keybd_event(win, 0, 0, UIntPtr.Zero);
            keybd_event(h, 0, 0, UIntPtr.Zero);
            keybd_event(h, 0, 2, UIntPtr.Zero);
            keybd_event(win, 0, 2, UIntPtr.Zero);
        }

        private static void SendUnicode(string text)
        {
            Input[] inputs = new Input[text.Length * 2];
            for (int i = 0; i < text.Length; i++)
            {
                ushort scan = (ushort)text[i];
                inputs[i * 2].type = InputKeyboard;
                inputs[i * 2].data.keyboard.wVk = 0;
                inputs[i * 2].data.keyboard.wScan = scan;
                inputs[i * 2].data.keyboard.dwFlags = KeyEventUnicode;
                inputs[i * 2 + 1].type = InputKeyboard;
                inputs[i * 2 + 1].data.keyboard.wVk = 0;
                inputs[i * 2 + 1].data.keyboard.wScan = scan;
                inputs[i * 2 + 1].data.keyboard.dwFlags = KeyEventUnicode | KeyEventKeyUp;
            }
            if (inputs.Length > 0)
                SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Input)));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            graphics.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
            using (var path = new GraphicsPath())
            {
                int r = 12;
                var rect = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
                path.AddArc(rect.X, rect.Y, r, r, 180, 90);
                path.AddArc(rect.Right - r, rect.Y, r, r, 270, 90);
                path.AddArc(rect.Right - r, rect.Bottom - r, r, r, 0, 90);
                path.AddArc(rect.X, rect.Bottom - r, r, r, 90, 90);
                path.CloseFigure();
                using (var brush = new SolidBrush(listening ? Color.FromArgb(214, 64, 72)
                                                            : Color.FromArgb(35, 36, 41)))
                    graphics.FillPath(brush, path);
                using (var pen = new Pen(Color.FromArgb(120, 255, 255, 255), 1f))
                    graphics.DrawPath(pen, path);
            }
            string text = listening ? "正在听…" : (transientText ?? "语音输入");
            using (var font = new Font("Microsoft YaHei UI", 9f, FontStyle.Bold))
            using (var brush = new SolidBrush(Color.White))
            using (var format = new StringFormat { Alignment = StringAlignment.Center,
                                                    LineAlignment = StringAlignment.Center })
                graphics.DrawString(text, font, brush, new RectangleF(0, 0, Width, Height), format);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                transientTimer.Stop();
                transientTimer.Dispose();
                listenTimer.Stop();
                listenTimer.Dispose();
                if (engine != null)
                {
                    try { engine.RecognizeAsyncCancel(); }
                    catch (Exception) { }
                    try { engine.Dispose(); }
                    catch (Exception) { }
                    engine = null;
                }
            }
            base.Dispose(disposing);
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct MouseInput
        {
            public int dx, dy;
            public uint mouseData, dwFlags, time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct KeyboardInput
        {
            public ushort wVk, wScan;
            public uint dwFlags, time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Explicit)]
        private struct InputUnion
        {
            [FieldOffset(0)] public MouseInput mouse;
            [FieldOffset(0)] public KeyboardInput keyboard;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct Input
        {
            public uint type;
            public InputUnion data;
        }

        [DllImport("user32.dll", SetLastError = true)]
        private static extern uint SendInput(uint count, Input[] inputs, int size);

        [DllImport("user32.dll")]
        private static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);

        [DllImport("user32.dll")]
        private static extern bool SetWindowPos(IntPtr window, IntPtr insertAfter, int x, int y,
            int width, int height, uint flags);
    }
}
