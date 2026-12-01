using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace ClassroomGoose
{
    internal sealed class NestWindow : Form
    {
        private readonly IGoose goose;
        private readonly Timer transition = new Timer { Interval = 16 };
        private readonly Stopwatch motion = new Stopwatch();
        private Rectangle area;
        private Point placement;
        private Point? draggedOffset;
        private Point dragStart;
        private Point windowStart;
        private Point? occupiedOrigin;
        private bool dragging;
        private double initialOpacity;
        private int initialOffset;
        internal bool IsPresented { get; private set; }

        internal NestWindow(IGoose goose)
        {
            this.goose = goose;
            Text = "Goose Nest";
            AccessibleName = "Goose Nest";
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            ClientSize = new Size(124, 94);
            BackColor = Color.FromArgb(1, 1, 1);
            TransparencyKey = BackColor;
            Cursor = Cursors.SizeAll;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            transition.Tick += delegate { Animate(); };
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

        internal void ShowOn(Rectangle bounds)
        {
            if (IsPresented && area == bounds) return;
            bool opening = !IsPresented;
            bool appearing = !Visible;
            IsPresented = true;
            area = bounds;
            placement = Clamp(draggedOffset.HasValue
                ? new Point(area.Left + draggedOffset.Value.X, area.Top + draggedOffset.Value.Y)
                : new Point(area.Right - Width - 24, area.Bottom - Height - 32));
            if (opening)
            {
                occupiedOrigin = null;
                Invalidate();
                if (appearing)
                {
                    Opacity = Native.AnimationsEnabled() ? 0.08 : 1;
                    Location = Offset(Opacity == 1 ? 0 : 8);
                    Show();
                    Native.RaiseWithoutFocus(Handle);
                }
                StartTransition();
            }
            else Location = placement;
        }

        internal Point RestPoint { get { return new Point(placement.X + 59, placement.Y + 68); } }

        internal void Settle()
        {
            occupiedOrigin = placement;
            Invalidate();
        }

        internal void Dismiss(bool animate)
        {
            if (!Visible || (!IsPresented && animate)) return;
            IsPresented = false;
            dragging = false;
            if (Capture) Capture = false;
            if (animate) StartTransition();
            else FinishTransition();
        }

        private Point Clamp(Point target)
        {
            return new Point(Math.Max(area.Left, Math.Min(target.X, area.Right - Width)),
                             Math.Max(area.Top, Math.Min(target.Y, area.Bottom - Height)));
        }

        private Point Offset(int pixels)
        {
            return Clamp(new Point(placement.X, placement.Y + pixels));
        }

        private void StartTransition()
        {
            if (!Native.AnimationsEnabled())
            {
                FinishTransition();
                return;
            }
            initialOpacity = Opacity;
            initialOffset = Top - placement.Y;
            motion.Restart();
            transition.Start();
        }

        private void Animate()
        {
            double t = Math.Min(1, motion.Elapsed.TotalMilliseconds / (IsPresented ? 180 : 135));
            double progress = IsPresented ? GooseStyle.EaseOut(t) : t * t;
            int offset = (int)Math.Round(initialOffset + ((IsPresented ? 0 : 8) - initialOffset) * progress);
            Opacity = initialOpacity + ((IsPresented ? 1 : 0) - initialOpacity) * progress;
            var position = Offset(offset);
            if (position != Location) Location = position;
            if (t >= 1) FinishTransition();
        }

        private void FinishTransition()
        {
            transition.Stop();
            motion.Reset();
            if (IsPresented)
            {
                Location = placement;
                Opacity = 1;
            }
            else Hide();
        }

        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x0021) // WM_MOUSEACTIVATE
            {
                message.Result = new IntPtr(3); // MA_NOACTIVATE
                return;
            }
            base.WndProc(ref message);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left || !IsPresented) return;
            if (transition.Enabled)
            {
                placement = Location;
                FinishTransition();
            }
            dragStart = Cursor.Position;
            windowStart = Location;
            dragging = true;
            Capture = true;
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (!dragging) return;
            Point pointer = Cursor.Position;
            placement = Clamp(new Point(windowStart.X + pointer.X - dragStart.X, windowStart.Y + pointer.Y - dragStart.Y));
            Location = placement;
            draggedOffset = new Point(Left - area.Left, Top - area.Top);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left) return;
            dragging = false;
            Capture = false;
        }

        protected override void OnMouseCaptureChanged(EventArgs e)
        {
            dragging = false;
            base.OnMouseCaptureChanged(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (var edge = new Pen(GooseStyle.Ink, 2.4f) { LineJoin = LineJoin.Round })
            using (var rim = new SolidBrush(GooseStyle.Gold))
            using (var inside = new SolidBrush(Color.FromArgb(43, 43, 43)))
            using (var frontFill = new SolidBrush(GooseStyle.Orange))
            using (var straw = new Pen(Color.FromArgb(255, 224, 147), 2.2f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                var opening = new Rectangle(6, 51, 112, 34);
                graphics.FillEllipse(rim, opening);
                graphics.DrawEllipse(edge, opening);
                graphics.FillEllipse(inside, 14, 57, 96, 22);
                graphics.DrawArc(straw, 9, 54, 106, 28, 202, 136);
                if (occupiedOrigin.HasValue)
                {
                    var state = graphics.Save();
                    graphics.TranslateTransform(-occupiedOrigin.Value.X, -occupiedOrigin.Value.Y);
                    goose.Draw(graphics);
                    graphics.Restore(state);
                }

                using (var front = new GraphicsPath())
                {
                    front.AddBezier(6, 66, 23, 81, 99, 81, 118, 66);
                    front.AddBezier(118, 66, 114, 88, 90, 91, 62, 91);
                    front.AddBezier(62, 91, 34, 91, 11, 88, 6, 66);
                    front.CloseFigure();
                    graphics.FillPath(frontFill, front);
                    graphics.DrawPath(edge, front);
                }
                graphics.DrawBezier(straw, 21, 77, 41, 88, 51, 81, 68, 84);
                graphics.DrawBezier(straw, 60, 87, 80, 83, 89, 87, 106, 75);
                graphics.DrawBezier(straw, 37, 85, 44, 83, 58, 82, 73, 80);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) transition.Dispose();
            base.Dispose(disposing);
        }
    }
}
