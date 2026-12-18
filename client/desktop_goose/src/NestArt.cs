using System;
using System.Drawing;
using System.IO;
using System.Reflection;

namespace ClassroomGoose
{
    internal sealed class NestArt : IDisposable
    {
        internal static readonly Size Size = new Size(165, 114);
        internal static readonly Point Seat = new Point(83, 80);

        // The two PNGs are embedded by build.ps1 with their file names as
        // manifest resource names. Replacing the old GDI+ paths keeps the
        // 165x114 canvas and the Seat point aligned with the stock rig.
        internal readonly Bitmap Back = Load("nest-back.png");
        internal readonly Bitmap Front = Load("nest-front.png");

        private static Bitmap Load(string name)
        {
            var assembly = Assembly.GetExecutingAssembly();
            using (Stream stream = assembly.GetManifestResourceStream(name))
            {
                if (stream == null)
                {
                    throw new InvalidOperationException("Missing nest resource '" + name +
                        "'. Resources: " + String.Join(", ", assembly.GetManifestResourceNames()));
                }
                using (var image = new Bitmap(stream))
                    return new Bitmap(image);
            }
        }

        public void Dispose()
        {
            Back.Dispose();
            Front.Dispose();
        }
    }
}
