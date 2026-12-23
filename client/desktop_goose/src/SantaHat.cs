using System;
using System.Drawing;

namespace ClassroomGoose
{
    internal static class SantaHat
    {
        private static readonly Lazy<Bitmap> sprite = new Lazy<Bitmap>(CreateSprite);

        internal static bool VisibleOn(DateTime localTime)
        {
            return localTime.Year == 2026 && localTime.Month == 12 &&
                localTime.Day >= 23 && localTime.Day <= 25;
        }

        internal static void Draw(Graphics graphics, float x, float y)
        {
            if (VisibleOn(DateTime.Today))
                graphics.DrawImageUnscaled(sprite.Value, (int)x - 17, (int)y - 28);
        }

        // Hard edges avoid a dark fringe on the stock color-keyed desktop window.
        private static Bitmap CreateSprite()
        {
            var image = new Bitmap(30, 22);
            using (var g = Graphics.FromImage(image))
            using (var outline = new Pen(Color.FromArgb(63, 49, 54), 1.5f))
            using (var red = new SolidBrush(Color.FromArgb(228, 40, 53)))
            using (var shade = new SolidBrush(Color.FromArgb(167, 22, 44)))
            using (var crown = new System.Drawing.Drawing2D.GraphicsPath())
            {
                crown.AddBezier(8, 16, 11, 11, 14, 6, 5, 10);
                crown.AddBezier(5, 10, 8, -4, 21, -1, 26, 15);
                crown.CloseFigure();
                g.FillPath(red, crown);
                g.FillPolygon(shade, new[] { new Point(9, 15), new Point(12, 7),
                    new Point(17, 6), new Point(13, 12), new Point(24, 14) });
                g.DrawPath(outline, crown);
                g.FillEllipse(Brushes.White, 1, 7, 7, 7);
                g.DrawEllipse(outline, 1, 7, 7, 7);
                using (var rim = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    rim.AddBezier(8, 15, 11, 13, 23, 12, 27, 14);
                    rim.AddBezier(27, 14, 30, 16, 28, 20, 26, 19);
                    rim.AddBezier(26, 19, 20, 18, 14, 19, 9, 20);
                    rim.AddBezier(9, 20, 6, 21, 5, 16, 8, 15);
                    g.FillPath(Brushes.White, rim);
                    g.DrawPath(outline, rim);
                }
            }
            return image;
        }
    }
}
