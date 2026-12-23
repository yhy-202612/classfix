using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace ClassroomGoose
{
    // The full-screen stock canvas always passes input through. Only the small
    // owned window over the goose accepts a down, including a touch without hover.
    internal sealed class GooseInput : NativeWindow, IDisposable
    {
        private readonly Form form;
        private readonly HitSurface surface = new HitSurface();
        private bool interactive;
        private bool chatOpen;
        private Point origin;
        private Point last;
        internal bool Pressed { get; private set; }
        internal bool Dragging { get; private set; }
        internal event Action Tap;
        internal event Action ToggleRest;
        internal event Action Press;
        internal event Action<Point> StartDrag;
        internal event Action<Point, int, int> MoveDrag;
        internal event Action<bool> Drop;

        internal GooseInput(Form form)
        {
            this.form = form;
            form.HandleCreated += Attach;
            surface.MouseDown += Down;
            surface.MouseMove += Move;
            surface.MouseUp += Up;
            surface.MouseCaptureChanged += CaptureChanged;
            if (form.IsHandleCreated) Attach(form, EventArgs.Empty);
        }

        private void Attach(object sender, EventArgs e)
        {
            AssignHandle(form.Handle);
            Native.SetGooseWindowStyle(Handle, true);
        }

        internal void SetMode(bool visible, bool allowClicks)
        {
            chatOpen = !allowClicks;
            interactive = visible && allowClicks;
            if (!interactive)
            {
                Reset();
                surface.Hide();
            }
        }

        internal void Place(Point body, Point neck, Point head, Point beak)
        {
            // Mouse capture keeps delivering the gesture. Repositioning this
            // transparent window on every captured move queues more mouse
            // messages and window updates ahead of the next canvas paint.
            if (!interactive || (Dragging && surface.Capture)) return;
            surface.Follow(body, neck, head, beak);
            if (!surface.Visible) surface.Show(form);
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
            origin = last = surface.PointToScreen(e.Location);
            Pressed = true;
            surface.Capture = true;
            if (Press != null) Press();
        }

        private void Move(object sender, MouseEventArgs e)
        {
            if (Pressed) Track(Cursor.Position);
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
        // pixels. Only follow a gesture whose down was delivered to this surface.
        internal void FollowPress()
        {
            if (!Pressed) return;
            Track(Cursor.Position);
            if ((Control.MouseButtons & MouseButtons.Left) == 0) Finish(true);
        }

        private void Up(object sender, MouseEventArgs e)
        {
            if (!Pressed || e.Button != MouseButtons.Left) return;
            Track(Cursor.Position);
            Finish(true);
        }

        private void CaptureChanged(object sender, EventArgs e)
        {
            if (Pressed && !surface.Capture) Finish(false);
        }

        private void Reset()
        {
            // Releasing capture can synchronously raise MouseCaptureChanged.
            Pressed = Dragging = false;
            if (surface.Capture) surface.Capture = false;
        }

        private void Finish(bool released)
        {
            bool dragged = Dragging;
            Reset();
            if (dragged)
            {
                if (Drop != null) Drop(released);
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

        private sealed class HitSurface : Form
        {
            private const int Radius = 96;
            private Point lastNeck, lastHead, lastBeak;

            internal HitSurface()
            {
                AutoScaleMode = AutoScaleMode.None;
                FormBorderStyle = FormBorderStyle.None;
                StartPosition = FormStartPosition.Manual;
                ShowInTaskbar = false;
                TopMost = true;
                ClientSize = new Size(2 * Radius, 2 * Radius);
                BackColor = Color.White;
                Opacity = 1.0 / 255; // Alpha zero would make the target itself click-through.
            }

            protected override bool ShowWithoutActivation { get { return true; } }

            protected override CreateParams CreateParams
            {
                get
                {
                    CreateParams value = base.CreateParams;
                    value.ExStyle |= Native.NoActivate | Native.ToolWindow;
                    return value;
                }
            }

            protected override void WndProc(ref Message message)
            {
                if (message.Msg == 0x0021) // WM_MOUSEACTIVATE
                {
                    message.Result = new IntPtr(3); // MA_NOACTIVATE, keep the press
                    return;
                }
                base.WndProc(ref message);
            }

            internal void Follow(Point body, Point neck, Point head, Point beak)
            {
                var corner = new Point(body.X - Radius, body.Y - Radius);
                neck.Offset(-corner.X, -corner.Y);
                head.Offset(-corner.X, -corner.Y);
                beak.Offset(-corner.X, -corner.Y);
                // Pure translation reuses the existing native region.
                if (Region == null || neck != lastNeck || head != lastHead || beak != lastBeak)
                {
                    using (var shape = new GraphicsPath(FillMode.Winding))
                    {
                        shape.AddEllipse(Radius - 23, Radius - 14, 46, 33);
                        shape.AddEllipse(head.X - 10, head.Y - 10, 20, 20);
                        var region = new Region(shape);
                        using (var line = new GraphicsPath())
                        using (var pen = new Pen(Color.White, 17))
                        {
                            pen.StartCap = pen.EndCap = LineCap.Round;
                            pen.LineJoin = LineJoin.Round;
                            line.AddLine(neck, head);
                            line.AddLine(head, beak);
                            line.Widen(pen);
                            region.Union(line);
                        }
                        Region = region;
                    }
                    lastNeck = neck;
                    lastHead = head;
                    lastBeak = beak;
                }
                if (Location != corner) Location = corner;
            }
        }

        public void Dispose()
        {
            SetMode(false, true);
            form.HandleCreated -= Attach;
            surface.MouseDown -= Down;
            surface.MouseMove -= Move;
            surface.MouseUp -= Up;
            surface.MouseCaptureChanged -= CaptureChanged;
            surface.Dispose();
            ReleaseHandle();
        }
    }
}
