// Offline artwork. From client/desktop_goose run
// csc /r:System.Drawing.dll tools\BakeSantaHat.cs && BakeSantaHat.exe
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

internal static class BakeSantaHat
{
    const int Width = 54, Height = 48, Columns = 12, Rows = 8, Scale = 8;
    const double Tau = 2 * Math.PI;
    const int Ink = 0x502139, Berry = 0xb20e34, Ruby = 0xe41c36, Scarlet = 0xff3942;
    const int FurEdge = 0x514c63, Blue = 0xa1afc9, Pearl = 0xe3ebfa, White = 0xfffdf4;

    // Coordinates in desktop pixels relative to the centre of the turned-up cuff.
    // Each six-tuple is a cubic: first handle, second handle, end point.
    static GraphicsPath Curve(float x, float y, params float[] segments)
    {
        var p = new GraphicsPath();
        for (int i = 0; i < segments.Length; i += 6)
        {
            p.AddBezier(x, y, segments[i], segments[i+1], segments[i+2], segments[i+3],
                segments[i+4], segments[i+5]);
            x = segments[i+4];
            y = segments[i+5];
        }
        p.CloseFigure();
        return p;
    }

    static Color Paint(int rgb) { return Color.FromArgb(rgb | unchecked((int)0xff000000)); }

    static void Fill(Graphics g, GraphicsPath p, int fill, int edge = 0, float width = 1.15f)
    {
        using (p)
        using (var brush = new SolidBrush(Paint(fill)))
        {
            g.FillPath(brush, p);
            if (edge == 0) return;
            using (var pen = new Pen(Paint(edge), width) { LineJoin = LineJoin.Round })
                g.DrawPath(pen, p);
        }
    }

    static void Oval(Graphics g, int color, float x, float y, float w, float h)
    {
        using (var brush = new SolidBrush(Paint(color))) g.FillEllipse(brush, x, y, w, h);
    }

    // The crown's apex is asymmetric in profile. Centre its outer contour
    // as the pom crosses the middle so the silhouette cannot flip sideways.
    static float Apex(float lean)
    {
        return -8.2f*lean - 2.1f*(1-lean)*(1-lean);
    }

    // The felt bulges above the band, with a deep tuck on the inside of the bend.
    static void Crown(Graphics g, float lean, float top)
    {
        float x = Apex(lean);
        Fill(g, Curve(-10.4f,1,
            -10.8f,-4, x-5+2*lean,top+7, x-3.6f,top+3,
            x-2.7f,top-2, x+4.5f,top-1, x+7.4f,top+3.4f,
            8,-8, 10.5f,-5.2f, 10,1,
            5,.4f, -6,.4f, -10.4f,1), Berry, Ink, 1.4f);
        Fill(g, Curve(-8,-2,
            -8.5f,-5, x+1,top+7, x-2.8f,top+3,
            x-1,top-1.7f, x+4,top-.1f, x+6.6f,top+3.8f,
            8,-8, 8,-5.6f, 9,-2,
            2,-1, -2,-2, -8,-2), Ruby);
        Fill(g, Curve(x-2.7f,top+3,
            x+1,top-2.6f, x+6.8f,top+3, 7.8f,-5.5f,
            3,-7.8f, x+1,top+3.5f, x-2.7f,top+3), Scarlet);
        Fill(g, Curve(-9.3f,-1,
            -9,-6, x+4,top+5, x+1,top+4,
            x+7,top+5.5f, -4,-5, -2,-2,
            -5,-3,-6,-1,-9.3f,-1), 0x960f30);
        Fill(g, Curve(-7.5f,-3,
            -4.5f,-7, -1,-9, .8f,-9.5f,
            -1.8f,-7.7f, -2.7f,-6.1f, -3,-3), 0xff4543);
        Fill(g, Curve(1,-1,
            2.5f,-3.8f, 6.6f,-5, 8.3f,-5.2f,
            6.3f,-4.5f, 5,-3, 4.8f,-1.3f), Berry);
        Oval(g, 0xff9380, x+.8f, top+1.1f, 3.6f, 1.1f);
    }

    // The falling tail folds over the crown towards the viewer, behind it otherwise.
    static void Fold(Graphics g, float lean, float top, float end, float drop, bool near)
    {
        float x = Apex(lean);
        var tail = Curve(end,drop,
            end-1.4f,drop-7, end-5+6*lean,top-1.6f, x+2,top+.1f,
            x+5,top+1, x+6,top+2, x+6,top+3.7f,
            x+2,top+2.9f, end+4,drop-5, end+1,drop+.9f);
        Fill(g, tail, Ruby, Ink, 1.4f);
        Fill(g, Curve(end+.1f,drop-.4f,
            end+1,drop-5, x-3,top+3, x+4.4f,top+3.5f,
            x+1,top+4, end+5,drop-5, end+.6f,drop+.3f), Berry);
        Fill(g, Curve(end+.1f,drop-4,
            end+.3f,top+1, x-4,top, x+1,top+.8f,
            end+3,top+2, end+2.1f,drop-5, end+.1f,drop-4), 0xff6055);
        if (near)
            Fill(g, Curve(x+6,top+4, x+5,top-.4f, x-1,top-.5f, x-2,top+1,
                x+1,top+1, x+3,top+2, x+6,top+4), Scarlet);
    }

    static void Pom(Graphics g, float x, float y)
    {
        var state = g.Save();
        g.TranslateTransform(x,y);
        Fill(g, Curve(-5.4f,-.5f,
            -5.9f,-2, -4.6f,-3.8f, -3,-3.7f,
            -2.5f,-5.4f, .5f,-6.1f, 1.6f,-4.7f,
            3.4f,-5.1f, 5,-3.7f, 4.8f,-2.2f,
            6.6f,-1, 5.8f,1.2f, 5,1.9f,
            5,3.9f, 3.6f,4.6f, 2.1f,4.4f,
            1,5.9f, -1.8f,5.6f, -2.7f,4.1f,
            -4.8f,4.5f, -6.2f,2.7f, -5.2f,1.1f,
            -6,.7f, -6,-.2f, -5.4f,-.5f), Blue, FurEdge, 1.25f);
        Fill(g, Curve(-5,-1,
            -4.6f,-3.5f,-3,-3.6f,-2.6f,-3.2f,
            -.3f,-6.5f,1.2f,-3.6f,2.6f,-4,
            4.2f,-4.5f,4,-1.9f,4.4f,-1.4f,
            5.9f,.6f,3.6f,3.5f,2.2f,2,
            2.2f,4,-.9f,4.1f,-1.6f,2.3f,
            -3,3.6f,-5.4f,1.8f,-5,-1), Pearl);
        Oval(g,White,-4.9f,-2.9f,6,4.8f);
        Oval(g,White,-2.6f,-4.6f,5.4f,5.4f);
        Oval(g,White,.6f,-3,3.1f,4.2f);
        Oval(g,Pearl,-4.1f,1.6f,2.4f,1.9f);
        Oval(g,White,-3.5f,.6f,2.4f,1.9f);
        Oval(g,White,.4f,.2f,2.4f,2.1f);
        g.Restore(state);
    }

    static void Cuff(Graphics g, float facing, float side)
    {
        var state = g.Save();
        g.RotateTransform(-8*side);
        float arc = .55f + .65f*facing;
        Fill(g, Curve(-11.8f,1,
            -13,-1, -11.8f,-4.3f, -10,-4.1f,
            -8.6f,-5.3f, -6.7f,-4.6f, -6,-4.6f,
            -4,-5.6f+arc,-2,-4.4f+arc,0,-4.9f+arc,
            2,-5.7f+arc,4,-4.3f+arc,5.4f,-4.5f,
            7,-5.2f,8.5f,-4.6f,9.3f,-4.5f,
            12.6f,-4.7f,13,1.5f,10.7f,2.3f,
            10,3.6f,8.5f,3.3f,7.6f,3.2f,
            6.5f,4+arc,4,3.7f+arc,3,3.25f+arc,
            1.5f,4.4f+arc,-1.3f,3.8f+arc,-2.4f,3.4f+arc,
            -4,4.5f+arc,-7,3.7f,-8,3.1f,
            -9,3.8f,-11.8f,3,-11.8f,1), Blue, FurEdge, 1.2f);
        Fill(g, Curve(-11.4f,0,
            -12,-2.7f,-10.4f,-3.8f,-9.4f,-3.6f,
            -7,-5.4f,-4.5f,-3.8f+arc,-2.4f,-4.4f+arc,
            0,-4,1,-4.7f+arc,4,-3.9f+arc,
            7,-3.7f,10,-5,11,-2.7f,
            12.3f,-.6f,10,1.6f,8.5f,.6f,
            8,2.8f,5,2.9f+arc,4,1.6f+arc,
            2.7f,3.3f+arc,-.5f,2+arc,-1.1f,1.8f+arc,
            -3,2.8f+arc,-6,2.2f,-7,1.1f,
            -9,2.8f,-11.5f,2,-11.4f,0), Pearl);
        // Individual tufts break up the white band at 1x.
        for (int i=-2; i<=2; i++)
        {
            float y = arc*(1-i*i*.25f);
            Oval(g,White,4*i-3.1f,-4+y,6.7f,4.9f-.5f*i);
            Oval(g,White,4*i-2.4f,-1.8f+y,3.4f,3.6f-.25f*i);
            Oval(g,Pearl,4*i+.9f,-1.2f+y,1.5f,2.8f);
        }
        g.Restore(state);
    }

    // A small sprig pinned into the seam, turning out of sight at the temple.
    static void Holly(Graphics g, double yaw, float side, float facing)
    {
        double turn = yaw - .57;
        float depth = (float)Math.Sin(turn);
        if (depth <= 0) return;
        float x = 10*(float)Math.Cos(turn);
        var state = g.Save();
        g.TranslateTransform(x,-2.4f + facing - side*x*.14f);
        g.ScaleTransform(Math.Min(1,depth*2.8f),Math.Min(1,depth*4));
        g.RotateTransform(-8*side);
        const int pine = 0x103f38;
        Fill(g, Curve(0,.4f, -2,-1,-2,-3,-1,-4,
            .1f,-4.1f, .4f,-6.1f,1,-6.4f,
            1.4f,-5,2.3f,-4.9f,3.1f,-4.5f,
            2.1f,-2.9f,3.4f,-1.8f,0,.4f),0x158057,pine,.9f);
        Fill(g, Curve(.2f,.2f, 1.1f,-2.1f,2.3f,-3.1f,3.7f,-2.1f,
            4.1f,-1.2f,5.1f,-2,6.4f,-1.6f,
            5.3f,-.8f,4.9f,.3f,5,1.1f,
            2.5f,.9f,2.4f,2.7f,.2f,.2f),0x199667,pine,.9f);
        Oval(g,0x6fc983,.3f,-4.4f,1.1f,2);
        Oval(g,0x89da87,2.2f,-1.4f,1.9f,.9f);
        Oval(g,Ink,-3,-1.9f,5,4.6f);
        Oval(g,0xda0724,-2.2f,-1.5f,3.6f,3.3f);
        Oval(g,0xffcf7e,-1.6f,-1,1.3f,1.2f);
        g.Restore(state);
    }

    static void PaintHat(Graphics g, double yaw)
    {
        float side = (float)Math.Cos(yaw), facing = (float)Math.Sin(yaw);
        double bend = yaw + Tau*142/360;
        float swing = (float)Math.Cos(bend), depth = (float)Math.Sin(bend);
        float lean = Math.Abs(swing)*(1.42f-.42f*swing*swing);
        float end = -18.5f*lean, drop = -3 + 3.1f*depth*lean, top = -17 + 1.3f*depth;
        bool near = depth > 0;
        var state = g.Save();
        g.ScaleTransform(swing > 0 ? -1 : 1, 1);
        if (!near)
        {
            Fold(g,lean,top,end,drop,false);
            Pom(g,end,drop);
        }
        Crown(g,lean,top);
        if (near) Fold(g,lean,top,end,drop,true);
        g.Restore(state);
        Cuff(g,facing,side);
        Holly(g,yaw,side,facing);
        if (near) Pom(g,swing > 0 ? -end : end,drop);
    }

    // Supersample the interior but keep the silhouette binary for the
    // transparency-keyed Windows canvas. Never average the background into it.
    static void Bake(Bitmap atlas, int frame)
    {
        using (var tile = new Bitmap(Width*Scale, Height*Scale))
        using (var g = Graphics.FromImage(tile))
        {
            g.ScaleTransform(Scale,Scale);
            g.TranslateTransform(Width/2,Height/2);
            PaintHat(g,Tau*frame/(Columns*Rows));
            for (int y=0; y<Height; y++)
            for (int x=0; x<Width; x++)
            {
                int r=0,b=0,green=0,n=0;
                for (int j=0; j<Scale; j++)
                for (int i=0; i<Scale; i++)
                {
                    var c=tile.GetPixel(x*Scale+i,y*Scale+j);
                    if (c.A==0) continue;
                    r+=c.R; green+=c.G; b+=c.B; n++;
                }
                if (n*2>=Scale*Scale)
                    atlas.SetPixel(frame%Columns*Width+x,frame/Columns*Height+y,Color.FromArgb(r/n,green/n,b/n));
            }
        }
    }

    static void Main()
    {
        using (var atlas = new Bitmap(Width*Columns,Height*Rows))
        {
            for (int frame=0; frame<Columns*Rows; frame++) Bake(atlas,frame);
            atlas.Save("assets/santa-hat.png", ImageFormat.Png);
        }
    }
}
