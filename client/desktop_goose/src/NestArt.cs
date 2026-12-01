using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

namespace ClassroomGoose
{
    internal sealed class NestArt : IDisposable
    {
        internal static readonly Size Size = new Size(165, 114);
        internal static readonly Point Seat = new Point(83, 80);
        private static readonly Color Bark = Color.FromArgb(88, 49, 29);
        private static readonly Color StrawShade = Color.FromArgb(148, 89, 44);
        private static readonly Color Straw = Color.FromArgb(221, 158, 75);
        private static readonly Color Gold = Color.FromArgb(249, 200, 111);
        private static readonly Color StrawLight = Color.FromArgb(255, 224, 154);
        private static readonly Color Leaf = Color.FromArgb(97, 124, 63);
        private static readonly Color LeafLight = Color.FromArgb(185, 190, 97);

        internal readonly Bitmap Back = NewLayer();
        internal readonly Bitmap Front = NewLayer();

        internal NestArt()
        {
            using (var g = Graphics.FromImage(Back))
            using (var rim = new GraphicsPath())
            using (var edge = MakePen(Bark, 2.4f))
            using (var dry = MakePen(StrawShade, 2.6f))
            using (var highlight = MakePen(StrawLight, 1.35f))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                PaintSprig(g, new PointF(50, 85), -140, 1.05f);
                PaintSprig(g, new PointF(126, 81), -39, 0.94f);
                rim.AddBezier(14, 79, 8, 67, 33, 57, 66, 55);
                rim.AddBezier(66, 55, 101, 50, 142, 59, 151, 72);
                rim.AddBezier(151, 72, 162, 84, 122, 96, 86, 98);
                rim.AddBezier(86, 98, 44, 101, 16, 91, 14, 79);
                rim.CloseFigure();
                Weave(g, rim, false);
                g.DrawPath(edge, rim);
                using (var hollow = new SolidBrush(Color.FromArgb(94, 62, 34)))
                    g.FillEllipse(hollow, 25, 64, 116, 31);
                g.DrawArc(dry, 25, 63, 117, 32, 191, 158);
                g.DrawBezier(highlight, 22, 72, 55, 53, 116, 56, 144, 73);
                g.DrawBezier(highlight, 18, 76, 41, 64, 52, 64, 68, 61);
            }

            using (var g = Graphics.FromImage(Front))
            using (var braid = new GraphicsPath())
            using (var edge = MakePen(Bark, 2.2f))
            using (var yellow = MakePen(Gold, 2.1f))
            using (var pale = MakePen(StrawLight, 1.4f))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                braid.AddBezier(14, 77, 23, 85, 60, 89, 86, 88);
                braid.AddBezier(86, 88, 112, 88, 140, 81, 151, 75);
                braid.AddBezier(151, 75, 152, 93, 127, 106, 100, 107);
                braid.AddBezier(100, 107, 60, 111, 17, 101, 14, 77);
                braid.CloseFigure();
                Weave(g, braid, true);
                g.DrawPath(edge, braid);

                g.DrawBezier(yellow, 19, 83, 58, 101, 121, 91, 146, 78);
                g.DrawBezier(pale, 23, 86, 57, 96, 95, 94, 130, 85);
                g.DrawBezier(yellow, 30, 98, 66, 109, 102, 101, 130, 91);
                g.DrawBezier(pale, 42, 94, 70, 105, 116, 98, 140, 87);

                // A few straw ends sit outside the tightly woven rim.
                g.DrawBezier(yellow, 35, 91, 29, 89, 26, 81, 7, 81);
                g.DrawBezier(pale, 38, 99, 14, 89, 19, 89, 12, 87);
                g.DrawBezier(yellow, 125, 100, 136, 95, 144, 95, 161, 89);
                g.DrawBezier(pale, 121, 91, 145, 89, 150, 82, 159, 82);
                PaintSprig(g, new PointF(33, 99), 158, 0.62f);
            }
        }

        private static Bitmap NewLayer()
        {
            return new Bitmap(Size.Width, Size.Height, PixelFormat.Format32bppPArgb);
        }

        private static Pen MakePen(Color color, float width)
        {
            return new Pen(color, width) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round };
        }

        private static void Weave(Graphics g, GraphicsPath shape, bool front)
        {
            var state = g.Save();
            g.SetClip(shape);
            using (var fill = new LinearGradientBrush(shape.GetBounds(), front ? Gold : Straw, StrawShade, 90))
            {
                g.FillPath(fill, shape);
            }
            using (var shadow = MakePen(StrawShade, 2.2f))
            using (var fiber = MakePen(Gold, 1.9f))
            using (var grain = MakePen(StrawLight, 1.05f))
            {
                var random = new Random(front ? 283 : 80);
                for (int i = 0; i < 46; i++)
                {
                    int x = random.Next(9, 149);
                    int y = front ? random.Next(79, 109) : random.Next(55, 82);
                    int extent = random.Next(14, 54);
                    int rise = random.Next(-10, 6);
                    Pen pen = i % 5 == 0 ? shadow : i % 3 == 0 ? grain : fiber;
                    g.DrawBezier(pen, x, y, x + extent * 0.29f, y - 6, x + extent * 0.74f, y - 2, x + extent, y + rise);
                }
            }
            g.Restore(state);
        }

        private static void PaintSprig(Graphics g, PointF start, float angle, float scale)
        {
            var state = g.Save();
            g.TranslateTransform(start.X, start.Y);
            g.RotateTransform(angle);
            g.ScaleTransform(scale, scale);
            using (var twig = MakePen(Bark, 2.2f))
            using (var edge = MakePen(Color.FromArgb(68, 94, 49), 1.1f))
            using (var vein = MakePen(LeafLight, 1.05f))
            using (var green = new SolidBrush(Leaf))
            {
                g.DrawBezier(twig, 0, 0, 19, 0, 37, -4, 56, -8);
                PaintLeaf(g, green, edge, vein, 22, -1, -1, 17);
                PaintLeaf(g, green, edge, vein, 30, -3, 1, 17);
                PaintLeaf(g, green, edge, vein, 41, -5, -1, 16);
                PaintLeaf(g, green, edge, vein, 48, -7, 1, 13);
            }
            g.Restore(state);
        }

        private static void PaintLeaf(Graphics g, Brush fill, Pen edge, Pen vein, int x, int y, int side, int length)
        {
            var tip = new Point(x + length, y + side * 12);
            using (var leaf = new GraphicsPath())
            {
                leaf.AddBezier(x, y, x + 2, y + side * 11, x + length - 7, y + side * 15, tip.X, tip.Y);
                leaf.AddBezier(tip.X, tip.Y, x + length - 3, y + side * 5, x + 5, y + side * 1, x, y);
                leaf.CloseFigure();
                g.FillPath(fill, leaf);
                g.DrawPath(edge, leaf);
                g.DrawLine(vein, x + 3, y + side * 2, tip.X - 3, tip.Y - side * 2);
            }
        }

        public void Dispose()
        {
            Back.Dispose();
            Front.Dispose();
        }
    }
}
