// Optional art tool: compile with csc /r:System.Drawing.dll tools\BakeSantaHat.cs
// and run BakeSantaHat.exe in client/desktop_goose. No 3D work runs in the mod.
using System;
using System.Drawing;
using System.Drawing.Imaging;

internal static class BakeSantaHat
{
    const int Width = 44, Height = 42, Columns = 12, Rows = 8, Scale = 5;
    const int W = Scale * Width, H = Scale * Height;
    const double Tau = 2 * Math.PI;
    static readonly double[] depth = new double[W * H];
    static readonly Color[] colors = new Color[W * H];
    static double right, toward;
    static double Cos(double a) { return Math.Cos(a); }
    static double Sin(double a) { return Math.Sin(a); }

    // Orthographic projection. The long axis points over the goose's left shoulder.
    // Only solid edge pixels survive downsampling on the color-keyed desktop.
    static void Point(double u, double v, double z, double light, bool fur)
    {
        double x = u * right - v * toward, y = u * toward + v * right;
        int i = (int)((Width/2 + x) * Scale), j = (int)((Height/2 + .23*y - .973*z) * Scale);
        if (i < 1 || i >= W - 1 || j < 1 || j >= H - 1)
            throw new InvalidOperationException("Hat outside tile");
        double d = .973*y + .23*z + 30;
        double value = Math.Min(1, Math.Max(0, light));
        Color color = fur
            ? Color.FromArgb((int)(155+100*value), (int)(170+85*value), (int)(198+57*value))
            : Color.FromArgb((int)(141+114*value), (int)(7+51*value*value), (int)(35+31*value));
        int k = j*W+i;
        for (int dy = 0; dy < 2; dy++)
        for (int dx = 0; dx < 2; dx++)
        {
            int p = k + dy*W + dx;
            if (d <= depth[p]) continue;
            depth[p] = d;
            colors[p] = color;
        }
    }

    static void Knit()
    {
        // Sweep tapering rings normal to a cubic centreline. A pair of diagonal
        // creases at the bend are part of the cloth, not painted on the screen.
        for (int i = 0; i <= 210; i++)
        {
            double t = i/210.0, q = 1-t;
            double u = 3*q*t*t*12.7 + t*t*t*14.5;
            double z = -q*q*q + 3*q*t*18 + t*t*t*6.3;
            double du = 2*q*t*12.7 + t*t*1.8, dz = q*q*19 - t*t*11.7;
            double len = Math.Sqrt(du*du+dz*dz);
            for (int j = 0; j < 320; j++)
            {
                double a = Tau*j/320, ca = Cos(a), sa = Sin(a);
                double fold = Math.Pow(.5+.5*Cos(5*a+4*t), 6);
                double radius = (.95 + 8.6*q*q) * (1 - .11*fold);
                double nx = ca*dz/len, nz = -ca*du/len;
                double light = .51 + .42*(nx*toward + sa*right) - .36*(nx*right - sa*toward)
                    + .39*nz - .30*fold - .35*Math.Max(0,1-5*t);
                Point(u+radius*nx, radius*sa, z+radius*nz, light, false);
            }
        }
    }

    static void Trim()
    {
        for (int j = 0; j < 410; j++)
        {
            double a = Tau*j/410, ca = Cos(a), sa = Sin(a);
            double sun = .34*(ca*toward + sa*right) - .31*(ca*right - sa*toward);
            for (int i = 0; i < 128; i++)
            {
                double b = Tau*i/128, cb = Cos(b), sb = Sin(b);
                double pile = .24*Cos(13*a + 2*b) + .19*Sin(19*a - 3*b);
                double r = 8.2 + (2.7+pile)*cb;
                Point(r*ca, r*sa, (2.9+pile)*sb - .1*ca - 1.2*sa,
                    .57 + sun*cb + .55*sb + .38*pile, true);
                // A ball of wool at the drooping tip. Depth hides it behind
                // the crown when the bird turns towards the viewer.
                double ball = 4.1 + .40*Cos(9*a)*cb + .35*Sin(8*b+2*a);
                Point(15.1+ball*cb*ca, ball*cb*sa, 4.4+ball*sb,
                    .60 + sun*cb + .49*sb + .32*(ball-4.1), true);
            }
        }
    }

    static void Finish(Bitmap atlas, int frame)
    {
        for (int y = 1; y < Height-1; y++)
        for (int x = 1; x < Width-1; x++)
        {
            int r = 0, g = 0, b = 0, n = 0;
            for (int j = 0; j < Scale; j++)
            for (int i = 0; i < Scale; i++)
            {
                int k = (y*Scale+j)*W + x*Scale+i;
                Color c = colors[k];
                if (depth[k] == 0)
                {
                    const int edge = 4;
                    if (depth[k-edge]+depth[k+edge]+depth[k-W*edge]+depth[k+W*edge] == 0) continue;
                    c = Color.FromArgb(93, 81, 95);
                }
                r += c.R; g += c.G; b += c.B; n++;
            }
            if (n >= (Scale*Scale+1)/2)
                atlas.SetPixel(frame%Columns*Width+x, frame/Columns*Height+y, Color.FromArgb(r/n,g/n,b/n));
        }
    }

    static void Main()
    {
        using (var atlas = new Bitmap(Width*Columns, Height*Rows))
        {
            for (int frame = 0; frame < Columns*Rows; frame++)
            {
                double angle = Tau*(frame/(double)(Columns*Rows) + 136.0/360);
                right = Cos(angle);
                toward = Sin(angle);
                Array.Clear(depth, 0, depth.Length);
                Knit();
                Trim();
                Finish(atlas, frame);
            }
            atlas.Save("assets/santa-hat.png", ImageFormat.Png);
        }
    }
}
