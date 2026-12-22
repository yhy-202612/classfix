using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;

namespace ClassroomGoose
{
    // No full-size capture, file path or provider credentials enter this control.
    internal sealed class ScreenshotStrip : Control
    {
        internal const int Limit = 4;
        private const int Step = 80;
        private readonly Bitmap[] images = new Bitmap[Limit];
        private readonly string[] previews = new string[Limit];
        internal int Count { get; private set; }
        internal bool InFlight;
        internal event Action<int> Edit, Remove;

        internal ScreenshotStrip()
        {
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
            BackColor = GooseStyle.Paper;
            Bounds = new Rectangle(24, 78, 312, 58);
            Cursor = Cursors.Hand;
            AccessibleName = "Attached screenshots";
        }

        private static Rectangle Tile(int i) { return new Rectangle(i * Step, 1, 72, 56); }

        internal void Replace(string[] values)
        {
            Count = values == null ? 0 : Math.Min(Limit, values.Length);
            for (int i = 0; i < Limit; i++)
            {
                string next = i < Count ? values[i] : null;
                if (previews[i] == next) continue;
                if (images[i] != null) images[i].Dispose();
                images[i] = null;
                previews[i] = next;
                if (next == null) continue;
                using (var stream = new MemoryStream(Convert.FromBase64String(next)))
                using (var source = Image.FromStream(stream))
                    images[i] = new Bitmap(source);
            }
            Invalidate();
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left || !Enabled) return;
            int i = e.X / Step;
            if (i < 0 || i >= Count || !Tile(i).Contains(e.Location)) return;
            if (e.X % Step >= 44 && e.Y < 28)
            {
                if (Remove != null) Remove(i);
            }
            else if (Edit != null) Edit(i);
        }

        private static Rectangle Fit(Image image, Rectangle box)
        {
            double ratio = Math.Min((double)box.Width / image.Width, (double)box.Height / image.Height);
            int w = Math.Max(1, (int)Math.Round(image.Width * ratio));
            int h = Math.Max(1, (int)Math.Round(image.Height * ratio));
            return new Rectangle(box.X + (box.Width - w) / 2, box.Y + (box.Height - h) / 2, w, h);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBilinear;
            using (var stroke = new Pen(GooseStyle.Rule))
            using (var cross = new Pen(GooseStyle.Paper, 1.7f))
            using (var badge = new SolidBrush(GooseStyle.Ink))
            using (var number = new SolidBrush(GooseStyle.Gold))
            using (var field = new SolidBrush(GooseStyle.Field))
            for (int i = 0; i < Count; i++)
            {
                Rectangle r = Tile(i);
                using (var path = GooseStyle.Rounded(new RectangleF(r.X + .5f, r.Y + .5f, 71, 55), 9))
                {
                    g.FillPath(field, path);
                    g.DrawPath(stroke, path);
                    if (InFlight && i == Count - 1) continue;
                    g.DrawImage(images[i], Fit(images[i], Rectangle.Inflate(r, -5, -5)));
                }
                int x = r.Right - 12;
                g.FillEllipse(badge, x - 10, 3, 20, 20);
                g.DrawLine(cross, x - 4, 9, x + 4, 17);
                g.DrawLine(cross, x + 4, 9, x - 4, 17);
                var label = new Rectangle(r.Left + 2, 36, 20, 20);
                g.FillEllipse(number, label);
                TextRenderer.DrawText(g, (i + 1).ToString(), Font, label, GooseStyle.Ink,
                    TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            }
        }

        internal Rectangle Destination { get { return RectangleToScreen(Tile(Count - 1)); } }
        internal Image LastImage { get { return images[Count - 1]; } }

        protected override void Dispose(bool disposing)
        {
            if (disposing) Replace(null);
            base.Dispose(disposing);
        }
    }

    // A single small, non-interactive preview. The bubble owns its animation clock.
    internal sealed class CaptureFlight : Form
    {
        private readonly Image preview;
        private readonly Rectangle origin;
        internal CaptureFlight(Image preview, Rectangle screen, double[] source)
        {
            this.preview = preview;
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            TopMost = true;
            DoubleBuffered = true;
            ResizeRedraw = true;
            BackColor = GooseStyle.Paper;
            Opacity = .97;
            double w = Math.Max(1, screen.Width * source[2]), h = Math.Max(1, screen.Height * source[3]);
            double scale = Math.Min(1, Math.Min(408 / w, 260 / h));
            int width = Math.Max(72, (int)(w * scale)), height = Math.Max(56, (int)(h * scale));
            Bounds = origin = new Rectangle(screen.X + (int)(screen.Width * source[0]) - width / 2,
                screen.Y + (int)(screen.Height * source[1]) - height / 2, width, height);
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams
        {
            get
            {
                var p = base.CreateParams;
                p.ExStyle |= Native.Transparent | Native.ToolWindow | Native.NoActivate;
                return p;
            }
        }
        internal void Step(Rectangle end, double t)
        {
            double u = 1 - t;
            Bounds = new Rectangle((int)Math.Round(origin.X * u + end.X * t),
                (int)Math.Round(origin.Y * u + end.Y * t - 64 * t * u),
                (int)Math.Round(origin.Width * u + end.Width * t),
                (int)Math.Round(origin.Height * u + end.Height * t));
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.InterpolationMode = InterpolationMode.Bilinear;
            double scale = Math.Min((Width - 8.0) / preview.Width, (Height - 8.0) / preview.Height);
            int w = Math.Max(1, (int)(preview.Width * scale)), h = Math.Max(1, (int)(preview.Height * scale));
            g.DrawImage(preview, (Width - w) / 2, (Height - h) / 2, w, h);
            using (var pen = new Pen(GooseStyle.Orange, 2))
                g.DrawRectangle(pen, 1, 1, Width - 2, Height - 2);
        }
    }
}
