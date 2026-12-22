using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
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

    // UpdateLayeredWindow presents pixels, position and size atomically. Resizing
    // a normal Form first can leave the previous, larger image clipped for a frame.
    internal sealed class CaptureFlight : NativeWindow, IDisposable
    {
        private readonly Image preview;
        private readonly Rectangle origin;
        private IntPtr dc, dib, previous;
        private Bitmap surface;
        private Graphics graphics;

        internal CaptureFlight(Image preview, Rectangle screen, double[] source)
        {
            this.preview = preview;
            double w = Math.Max(1, screen.Width * source[2]), h = Math.Max(1, screen.Height * source[3]);
            double scale = Math.Min(1, Math.Min(408 / w, 260 / h));
            int width = Math.Max(72, (int)(w * scale)), height = Math.Max(56, (int)(h * scale));
            origin = new Rectangle(screen.X + (int)(screen.Width * source[0]) - width / 2,
                screen.Y + (int)(screen.Height * source[1]) - height / 2, width, height);
        }

        internal bool Show(Form owner)
        {
            const int layered = 0x80000, topmost = 8;
            CreateHandle(new CreateParams {
                Style = unchecked((int)0x80000000), // WS_POPUP
                ExStyle = layered | topmost | Native.Transparent | Native.ToolWindow | Native.NoActivate,
                Parent = owner.Handle, X = origin.X, Y = origin.Y, Width = origin.Width, Height = origin.Height
            });
            // Reuse one top-down premultiplied buffer for the entire flight.
            dc = CreateCompatibleDC(IntPtr.Zero);
            if (dc == IntPtr.Zero) return false;
            IntPtr pixels;
            var header = new BitmapInfo { Size = 40, Width = origin.Width, Height = -origin.Height,
                Planes = 1, Bits = 32 };
            dib = CreateDIBSection(dc, ref header, 0, out pixels, IntPtr.Zero, 0);
            if (dib == IntPtr.Zero) return false;
            previous = SelectObject(dc, dib);
            if (previous == IntPtr.Zero) return false;
            surface = new Bitmap(origin.Width, origin.Height, origin.Width * 4, PixelFormat.Format32bppPArgb, pixels);
            graphics = Graphics.FromImage(surface);
            graphics.InterpolationMode = InterpolationMode.HighQualityBilinear;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            if (!Step(origin, 0)) return false;
            ShowWindow(Handle, 4); // SW_SHOWNOACTIVATE
            return true;
        }

        internal bool Step(Rectangle end, double t)
        {
            double u = 1 - t;
            var at = new Point((int)Math.Round(origin.X * u + end.X * t),
                (int)Math.Round(origin.Y * u + end.Y * t - 64 * t * u));
            int width = (int)Math.Round(origin.Width * u + end.Width * t);
            int height = (int)Math.Round(origin.Height * u + end.Height * t);
            var size = new Size(width, height);
            var zero = Point.Empty;
            graphics.Clear(Color.Transparent);
            double scale = Math.Min((width - 10.0) / preview.Width, (height - 10.0) / preview.Height);
            int w = Math.Max(1, (int)(preview.Width * scale)), h = Math.Max(1, (int)(preview.Height * scale));
            using (var shape = GooseStyle.Rounded(new RectangleF(1, 1, width - 2, height - 2), 9))
            using (var pen = new Pen(GooseStyle.Orange, 2))
            {
                graphics.FillPath(Brushes.White, shape);
                graphics.DrawImage(preview, (width - w) / 2, (height - h) / 2, w, h);
                graphics.DrawPath(pen, shape);
            }
            graphics.Flush(FlushIntention.Sync);
            var blend = new Blend { Opacity = 255, AlphaFormat = 1 };
            return UpdateLayeredWindow(Handle, IntPtr.Zero, ref at, ref size, dc, ref zero, 0, ref blend, 2);
        }

        public void Dispose()
        {
            if (Handle != IntPtr.Zero) DestroyHandle();
            if (graphics != null) graphics.Dispose();
            if (surface != null) surface.Dispose();
            if (previous != IntPtr.Zero) SelectObject(dc, previous);
            if (dib != IntPtr.Zero) DeleteObject(dib);
            if (dc != IntPtr.Zero) DeleteDC(dc);
            previous = dib = dc = IntPtr.Zero;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct BitmapInfo
        {
            internal int Size, Width, Height;
            internal ushort Planes, Bits;
            internal int Compression, ImageBytes, XScale, YScale, Colors, Important;
        }
        [StructLayout(LayoutKind.Sequential, Pack = 1)]
        private struct Blend { internal byte Operation, Flags, Opacity, AlphaFormat; }
        [DllImport("gdi32.dll")] private static extern IntPtr CreateCompatibleDC(IntPtr source);
        [DllImport("gdi32.dll")] private static extern IntPtr CreateDIBSection(IntPtr dc, ref BitmapInfo info,
            int usage, out IntPtr pixels, IntPtr section, int offset);
        [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
        [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr obj);
        [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr dc);
        [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr window, int command);
        [DllImport("user32.dll")] private static extern bool UpdateLayeredWindow(IntPtr window, IntPtr dst,
            ref Point position, ref Size size, IntPtr src, ref Point from, int key, ref Blend blend, int flags);
    }
}
