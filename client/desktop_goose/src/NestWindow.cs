using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Windows.Forms;

namespace ClassroomGoose
{
    internal sealed class NestWindow : Form
    {
        private readonly IGoose goose;
        private readonly NestArt art = new NestArt();
        private readonly Timer transition = new Timer { Interval = 16 };
        private readonly Stopwatch motion = new Stopwatch();
        private readonly Stopwatch posture = new Stopwatch();
        // Leave headroom for a north-facing bird, including the walk's 7 px arrival tolerance.
        private const int Headroom = 16;
        private static readonly Point PoseOrigin = new Point(72, 96);
        private Rectangle area;
        private Point placement;
        private Point? draggedOffset;
        private Point dragStart;
        private Point windowStart;
        private Point guestOffset;
        private bool capturedHat;
        private Bitmap standing;
        private Bitmap tucked;
        private Bitmap halfEyes;
        private Bitmap closedEyes;
        private readonly GooseBlink blink;
        private double crouch;
        private double initialCrouch;
        private double targetCrouch;
        private bool pressing;
        private bool dragging;
        private double initialOpacity;
        private int initialOffset;
        internal bool IsPresented { get; private set; }
        internal bool IsResting { get { return tucked != null && crouch == 1 && !posture.IsRunning; } }
        internal bool IsInteracting { get { return pressing; } }
        internal event Action Interacted;
        internal event Action WakeRequested;
        internal event Action<Point> GuestStoodUp;

        internal NestWindow(IGoose goose)
        {
            this.goose = goose;
            blink = new GooseBlink(Invalidate);
            Text = "Goose Nest";
            AccessibleName = "Goose Nest";
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            ClientSize = new Size(NestArt.Size.Width, NestArt.Size.Height + Headroom);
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
                ClearGuest();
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

        internal Point RestPoint { get { return new Point(placement.X + NestArt.Seat.X, placement.Y + Headroom + NestArt.Seat.Y); } }

        internal Point StandAsidePoint
        {
            get
            {
                Point seat = RestPoint;
                bool towardRight = seat.X < area.Left + area.Width / 2;
                return new Point(Math.Max(area.Left + 45, Math.Min(area.Right - 45, seat.X + (towardRight ? 115 : -115))),
                                 Math.Max(area.Top + 52, seat.Y - 30));
            }
        }

        internal void Settle()
        {
            ClearGuest();
            guestOffset = new Point(goose.Position.X - placement.X, goose.Position.Y - placement.Y);
            CapturePoses();
            blink.Start();
            ChangePosture(1);
        }

        private void CapturePoses()
        {
            capturedHat = SantaHat.VisibleOn(DateTime.Today);
            standing = CaptureGoose(false);
            tucked = CaptureGoose(true);
            halfEyes = CaptureGoose(true, GooseBlink.Pose.Half);
            closedEyes = CaptureGoose(true, GooseBlink.Pose.Closed);
        }

        internal void Rise()
        {
            if (tucked != null && targetCrouch != 0) ChangePosture(0);
        }

        private Bitmap CaptureGoose(bool hideFeet, GooseBlink.Pose poseEyes = GooseBlink.Pose.Open)
        {
            // Capture the original renderer once at the end of the walk. The pose then moves with the nest.
            var pose = new Bitmap(144, 111, PixelFormat.Format32bppPArgb);
            using (var graphics = Graphics.FromImage(pose))
            {
                graphics.TranslateTransform(PoseOrigin.X - goose.Position.X, PoseOrigin.Y - goose.Position.Y);
                goose.DrawNestPose(graphics, hideFeet, poseEyes);
            }
            return pose;
        }

        private void ChangePosture(double target)
        {
            initialCrouch = crouch;
            targetCrouch = target;
            if (!Native.AnimationsEnabled()) FinishPosture();
            else
            {
                posture.Restart();
                transition.Start();
                Invalidate();
            }
        }

        private void FinishPosture()
        {
            posture.Reset();
            crouch = targetCrouch;
            if (crouch == 0)
            {
                var start = new Point(placement.X + guestOffset.X, placement.Y + guestOffset.Y);
                ClearGuest();
                if (GuestStoodUp != null) GuestStoodUp(start);
            }
            Invalidate();
        }

        private void ClearGuest()
        {
            posture.Reset();
            crouch = 0;
            targetCrouch = 0;
            blink.Stop();
            DisposePoses();
        }

        private void DisposePoses()
        {
            if (standing != null) standing.Dispose();
            if (tucked != null) tucked.Dispose();
            if (halfEyes != null) halfEyes.Dispose();
            if (closedEyes != null) closedEyes.Dispose();
            standing = tucked = halfEyes = closedEyes = null;
        }

        internal void Dismiss(bool animate)
        {
            if (!Visible || (!IsPresented && animate)) return;
            IsPresented = false;
            pressing = dragging = false;
            posture.Reset();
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
            if (motion.IsRunning)
            {
                double t = Math.Min(1, motion.Elapsed.TotalMilliseconds / (IsPresented ? 180 : 135));
                double progress = IsPresented ? GooseStyle.EaseOut(t) : t * t;
                int offset = (int)Math.Round(initialOffset + ((IsPresented ? 0 : 8) - initialOffset) * progress);
                Opacity = initialOpacity + ((IsPresented ? 1 : 0) - initialOpacity) * progress;
                var position = Offset(offset);
                if (position != Location) Location = position;
                if (t >= 1) FinishTransition();
            }
            if (posture.IsRunning)
            {
                double t = Math.Min(1, posture.Elapsed.TotalMilliseconds / (targetCrouch == 0 ? 220 : 280));
                crouch = initialCrouch + (targetCrouch - initialCrouch) * (t * t * (3 - 2 * t));
                if (t >= 1) FinishPosture();
                else Invalidate();
            }
            if (!motion.IsRunning && !posture.IsRunning) transition.Stop();
        }

        private void FinishTransition()
        {
            motion.Reset();
            if (IsPresented)
            {
                Location = placement;
                Opacity = 1;
            }
            else
            {
                Hide();
                ClearGuest();
            }
            if (!posture.IsRunning) transition.Stop();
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
            if (motion.IsRunning) FinishTransition();
            dragStart = Cursor.Position;
            windowStart = Location;
            pressing = true;
            Capture = true;
            if (Interacted != null) Interacted();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (pressing) MoveWithPointer();
        }

        private void MoveWithPointer()
        {
            Point pointer = Cursor.Position;
            int x = pointer.X - dragStart.X;
            int y = pointer.Y - dragStart.Y;
            Size threshold = SystemInformation.DragSize;
            if (!dragging && Math.Abs(x) < Math.Max(2, threshold.Width / 2) &&
                Math.Abs(y) < Math.Max(2, threshold.Height / 2)) return;
            dragging = true;
            placement = Clamp(new Point(windowStart.X + x, windowStart.Y + y));
            Location = placement;
            draggedOffset = new Point(Left - area.Left, Top - area.Top);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left || !pressing) return;
            MoveWithPointer();
            bool wake = !dragging && tucked != null;
            pressing = dragging = false;
            Capture = false;
            if (Interacted != null) Interacted();
            if (wake && WakeRequested != null) WakeRequested();
        }

        protected override void OnMouseCaptureChanged(EventArgs e)
        {
            if (pressing && Interacted != null) Interacted();
            pressing = dragging = false;
            base.OnMouseCaptureChanged(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var graphics = e.Graphics;
            graphics.DrawImageUnscaled(art.Back, 0, Headroom);
            if (standing != null)
            {
                // The existing blink repaint also updates a goose resting across midnight.
                if (capturedHat != SantaHat.VisibleOn(DateTime.Today))
                {
                    DisposePoses();
                    CapturePoses();
                }
                int offset = (int)Math.Round(crouch * 9);
                var resting = blink.Current == GooseBlink.Pose.Closed ? closedEyes :
                    blink.Current == GooseBlink.Pose.Half ? halfEyes : tucked;
                graphics.DrawImageUnscaled(crouch >= 0.5 ? resting : standing,
                    guestOffset.X - PoseOrigin.X, guestOffset.Y - PoseOrigin.Y + offset);
            }
            graphics.DrawImageUnscaled(art.Front, 0, Headroom);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                transition.Dispose();
                ClearGuest();
                blink.Dispose();
                art.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
