using System;
using System.Drawing;
using System.Windows.Forms;

namespace ClassroomGoose
{
    // v0.31 draws into a layered, colour-keyed form. Windows already ignores
    // transparent pixels. WS_EX_TRANSPARENT would also discard a direct press
    // on an opaque pixel before the first hover/paint (especially on touch).
    internal sealed class GooseInput : NativeWindow, IDisposable
    {
        private readonly Form form;
        private readonly Control canvas;
        private bool interactive;
        private bool chatOpen;
        private Point origin;
        private Point last;
        internal bool Pressed { get; private set; }
        internal bool Dragging { get; private set; }
        internal event Action Tap;
        internal event Action ToggleRest;
        internal event Action<Point> StartDrag;
        internal event Action<Point, int, int> MoveDrag;
        internal event Action Drop;

        internal GooseInput(Form form, Control canvas)
        {
            this.form = form;
            this.canvas = canvas;
            form.HandleCreated += Attach;
            canvas.MouseDown += Down;
            canvas.MouseMove += Move;
            canvas.MouseUp += Up;
            canvas.MouseCaptureChanged += CaptureChanged;
            if (form.IsHandleCreated) Attach(form, EventArgs.Empty);
        }

        private void Attach(object sender, EventArgs e)
        {
            AssignHandle(form.Handle);
            ApplyStyle();
        }

        private void ApplyStyle()
        {
            // Fail open to the underlying app if the stock colour key is absent.
            Native.SetGooseWindowStyle(Handle, !interactive || form.TransparencyKey.IsEmpty);
        }

        internal void SetMode(bool visible, bool allowClicks)
        {
            chatOpen = !allowClicks;
            interactive = visible && allowClicks;
            if (!interactive) Reset();
            if (Handle != IntPtr.Zero) ApplyStyle();
        }

        private void Down(object sender, MouseEventArgs e)
        {
            if (!interactive || Pressed) return;
            if (e.Button == MouseButtons.Right)
            {
                if (ToggleRest != null) ToggleRest();
                return;
            }
            if (e.Button != MouseButtons.Left) return;
            origin = last = canvas.PointToScreen(e.Location);
            Pressed = true;
            canvas.Capture = true;
        }

        private void Move(object sender, MouseEventArgs e)
        {
            if (Pressed) Track(canvas.PointToScreen(e.Location));
        }

        private void Track(Point cursor)
        {
            if (cursor == last) return;
            last = cursor;
            int dx = cursor.X - origin.X, dy = cursor.Y - origin.Y;
            if (!Dragging)
            {
                if (Math.Abs(dx) < SystemInformation.DragSize.Width / 2 &&
                    Math.Abs(dy) < SystemInformation.DragSize.Height / 2) return;
                Dragging = true;
                if (StartDrag != null) StartDrag(cursor);
            }
            if (MoveDrag != null) MoveDrag(cursor, dx, dy);
        }

        // A non-activating window can lose mouse moves outside its visible
        // pixels. Only follow a gesture whose down was delivered to this canvas.
        internal void FollowPress()
        {
            if (!Pressed) return;
            Track(Cursor.Position);
            if ((Control.MouseButtons & MouseButtons.Left) == 0) Finish(true);
        }

        private void Up(object sender, MouseEventArgs e)
        {
            if (!Pressed || e.Button != MouseButtons.Left) return;
            Track(canvas.PointToScreen(e.Location));
            Finish(true);
        }

        private void CaptureChanged(object sender, EventArgs e)
        {
            if (Pressed && !canvas.Capture) Finish(false);
        }

        private void Reset()
        {
            // Releasing capture can synchronously raise MouseCaptureChanged.
            Pressed = Dragging = false;
            if (canvas.Capture) canvas.Capture = false;
        }

        private void Finish(bool released)
        {
            bool dragged = Dragging;
            Reset();
            if (dragged)
            {
                if (Drop != null) Drop();
            }
            else if (released && Tap != null) Tap();
        }

        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x0021) // WM_MOUSEACTIVATE
            {
                message.Result = new IntPtr(3); // MA_NOACTIVATE
                return;
            }
            if (chatOpen && message.Msg == Native.WindowPositionChanging && message.LParam != IntPtr.Zero)
                Native.KeepWindowBehindChat(message.LParam);
            base.WndProc(ref message);
        }

        public void Dispose()
        {
            SetMode(false, true);
            form.HandleCreated -= Attach;
            canvas.MouseDown -= Down;
            canvas.MouseMove -= Move;
            canvas.MouseUp -= Up;
            canvas.MouseCaptureChanged -= CaptureChanged;
            ReleaseHandle();
        }
    }
}
