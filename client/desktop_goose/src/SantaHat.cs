using System;
using System.Drawing;
using System.Reflection;

namespace ClassroomGoose
{
    internal static class SantaHat
    {
        private const int Width = 44, Height = 42, Columns = 12, Frames = 96;
        private static readonly Lazy<Bitmap> atlas = new Lazy<Bitmap>(Load);

        internal static bool VisibleOn(DateTime localTime)
        {
            return localTime.Year == 2026 && localTime.Month == 12 &&
                localTime.Day >= 23 && localTime.Day <= 25;
        }

        private static Bitmap Load()
        {
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("santa-hat.png"))
            using (var image = new Bitmap(stream))
                return new Bitmap(image);
        }

        internal static void Draw(Graphics graphics, float x, float y, float direction)
        {
            // The v0.31 rig uses degrees with clockwise angles and 0 pointing right.
            // The anchor follows the projected forehead continuously between baked views.
            double degrees = direction % 360.0;
            if (degrees < 0) degrees += 360.0;
            double angle = degrees * Math.PI / 180;
            int left = (int)(x + 1.4 * Math.Cos(angle)) - Width / 2;
            int top = (int)(y - 10.3 + 4.7 * Math.Sin(angle)) - Height / 2;
            int frame = (int)Math.Round(degrees * Frames / 360.0) % Frames;
            graphics.DrawImage(atlas.Value, new Rectangle(left, top, Width, Height),
                new Rectangle(frame % Columns * Width, frame / Columns * Height, Width, Height),
                GraphicsUnit.Pixel);
        }
    }
}
