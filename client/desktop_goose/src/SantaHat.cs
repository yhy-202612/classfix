using System;
using System.Drawing;
using System.Reflection;

namespace ClassroomGoose
{
    internal static class SantaHat
    {
        private const int Width = 54, Height = 48, Columns = 12, Frames = 96;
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
            // The head is drawn as a short rounded line. Seat the band inside it
            // even when the bill points away and the top of the nape is exposed.
            double degrees = direction % 360.0;
            if (degrees < 0) degrees += 360.0;
            double angle = degrees * Math.PI / 180;
            double facing = Math.Sin(angle);
            double rear = Math.Max(0, -facing);
            double lift = 6.7 - 0.2 * facing - 2.1 * rear * rear;
            int left = (int)Math.Floor(x + (1.1 + 3.1 * rear) * Math.Cos(angle)) - Width / 2;
            int top = (int)Math.Floor(y - lift) - Height / 2;
            int frame = (int)Math.Round(degrees * Frames / 360.0) % Frames;
            graphics.DrawImage(atlas.Value, new Rectangle(left, top, Width, Height),
                new Rectangle(frame % Columns * Width, frame / Columns * Height, Width, Height),
                GraphicsUnit.Pixel);
        }
    }
}
