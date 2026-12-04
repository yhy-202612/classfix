using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace ClassroomGoose
{
    // Keystrokes use the active Windows input layout and IME. The keyboard never takes focus.
    internal sealed class FallbackKeyboard : Form
    {
        private sealed class KeyButton : Button
        {
            internal KeyButton() { SetStyle(ControlStyles.Selectable, false); }
        }

        private readonly Button shiftButton;
        private bool shifted;

        internal FallbackKeyboard(string title = "EveTech · 屏幕键盘")
        {
            Text = title;
            AccessibleName = Text;
            BackColor = Color.FromArgb(30, 38, 48);
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            TopMost = true;
            AutoScaleMode = AutoScaleMode.None;
            var rows = new TableLayoutPanel
            {
                RowCount = 4, ColumnCount = 1, Dock = DockStyle.Fill, Padding = new Padding(7)
            };
            Controls.Add(rows);
            for (int i = 0; i < rows.RowCount; i++) rows.RowStyles.Add(new RowStyle(SizeType.Percent, 25));
            AddLetters(AddRow(rows, 0, 12), "1234567890");
            var numbers = (TableLayoutPanel)rows.GetControlFromPosition(0, 0);
            AddKey(numbers, "-", Keys.OemMinus);
            AddKey(numbers, "⌫", Keys.Back);
            var top = AddRow(rows, 1, 12);
            AddLetters(top, "QWERTYUIOP");
            AddKey(top, "[", Keys.OemOpenBrackets);
            AddKey(top, "]", Keys.OemCloseBrackets);
            var middle = AddRow(rows, 2, 12);
            AddLetters(middle, "ASDFGHJKL");
            AddKey(middle, ";", Keys.OemSemicolon);
            AddKey(middle, "'", Keys.OemQuotes);
            AddKey(middle, "回车", Keys.Enter);
            var bottom = AddRow(rows, 3, 15);
            shiftButton = AddButton(bottom, "Shift");
            shiftButton.Click += delegate { SetShift(!shifted); };
            AddLetters(bottom, "ZXCVBNM");
            AddKey(bottom, ",", Keys.Oemcomma);
            AddKey(bottom, ".", Keys.OemPeriod);
            AddKey(bottom, "/", Keys.OemQuestion);
            bottom.SetColumnSpan(AddKey(bottom, "空格", Keys.Space), 3);
            AddKey(bottom, "←", Keys.Left);
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override CreateParams CreateParams
        {
            get
            {
                var parameters = base.CreateParams;
                parameters.ExStyle |= Native.NoActivate | Native.ToolWindow;
                return parameters;
            }
        }

        internal static Rectangle BoundsFor(IntPtr editor)
        {
            Rectangle area = Screen.FromHandle(editor).WorkingArea;
            int width = Math.Min(area.Width, 960);
            int height = Math.Min(248, area.Height / 3);
            return new Rectangle(area.Left + (area.Width - width) / 2, area.Bottom - height, width, height);
        }

        internal void Present(IntPtr editor) { Present(BoundsFor(editor)); }

        internal void Present(Rectangle bounds)
        {
            Bounds = bounds;
            if (!Visible) Show();
        }

        internal void ResetAndHide()
        {
            SetShift(false);
            Hide();
        }

        protected override void WndProc(ref Message message)
        {
            const int mouseActivate = 0x0021;
            if (message.Msg == mouseActivate)
            {
                message.Result = new IntPtr(3); // MA_NOACTIVATE
                return;
            }
            base.WndProc(ref message);
        }

        private static TableLayoutPanel AddRow(TableLayoutPanel rows, int index, int columns)
        {
            var row = new TableLayoutPanel
            {
                RowCount = 1, ColumnCount = columns, Dock = DockStyle.Fill, Margin = Padding.Empty
            };
            for (int i = 0; i < columns; i++) row.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f / columns));
            rows.Controls.Add(row, 0, index);
            return row;
        }

        private void AddLetters(TableLayoutPanel row, string text)
        {
            foreach (char letter in text) AddKey(row, letter.ToString(), (Keys)letter);
        }

        private Button AddKey(TableLayoutPanel row, string label, Keys key)
        {
            Button button = AddButton(row, label);
            button.Click += delegate
            {
                if (shifted) SendKey(Keys.ShiftKey, false);
                SendKey(key, false);
                SendKey(key, true);
                if (shifted)
                {
                    SendKey(Keys.ShiftKey, true);
                    SetShift(false);
                }
            };
            return button;
        }

        private static Button AddButton(TableLayoutPanel row, string label)
        {
            var button = new KeyButton
            {
                Text = label, AccessibleName = label, Dock = DockStyle.Fill,
                Margin = new Padding(2), TabStop = false, FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(53, 65, 78), ForeColor = Color.White
            };
            button.FlatAppearance.BorderSize = 0;
            row.Controls.Add(button);
            return button;
        }

        private void SetShift(bool value)
        {
            shifted = value;
            shiftButton.BackColor = value ? Color.FromArgb(45, 112, 193) : Color.FromArgb(53, 65, 78);
        }

        [DllImport("user32.dll")]
        private static extern void keybd_event(byte key, byte scanCode, uint flags, UIntPtr extraInfo);

        private static void SendKey(Keys key, bool up)
        {
            uint flags = key == Keys.Left ? 1u : 0u;
            if (up) flags |= 2u;
            keybd_event((byte)key, 0, flags, UIntPtr.Zero);
        }
    }

    // WinForms can set focus within its own thread even when a window is non-activating.
    // Keeping the keyboard on a different UI thread preserves focus in the Goose editor.
    internal sealed class ChatKeyboard : IDisposable
    {
        private readonly object gate = new object();
        private Rectangle requested;
        private Control dispatcher;
        private MethodInvoker updateWindow;
        private bool closed;

        internal ChatKeyboard()
        {
            var worker = new Thread(Run) { IsBackground = true, Name = "EveTech Goose keyboard" };
            worker.SetApartmentState(ApartmentState.STA);
            worker.Start();
        }

        internal void Update(Rectangle bounds)
        {
            lock (gate)
            {
                if (closed || requested == bounds) return;
                requested = bounds;
                if (dispatcher != null) dispatcher.BeginInvoke(updateWindow);
            }
        }

        private void Run()
        {
            using (var keyboard = new FallbackKeyboard("EveTech · 桌鹅键盘"))
            using (var queue = new Control())
            {
                MethodInvoker apply = delegate
                {
                    Rectangle bounds;
                    lock (gate) bounds = requested;
                    if (bounds.IsEmpty) keyboard.ResetAndHide();
                    else keyboard.Present(bounds);
                };
                lock (gate)
                {
                    if (closed) return;
                    dispatcher = queue;
                    updateWindow = apply;
                    var handle = queue.Handle;
                    queue.BeginInvoke(apply);
                }
                Application.Run();
            }
        }

        public void Dispose()
        {
            lock (gate)
            {
                closed = true;
                if (dispatcher == null) return;
                dispatcher.BeginInvoke(new MethodInvoker(Application.ExitThread));
                dispatcher = null;
            }
        }
    }
}
