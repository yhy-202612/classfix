using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace ClassroomGoose
{
    internal static class GooseStyle
    {
        internal static readonly Color Ink = Color.FromArgb(23, 23, 23);
        internal static readonly Color Paper = Color.White;
        internal static readonly Color Field = Color.FromArgb(246, 246, 246);
        internal static readonly Color Rule = Color.FromArgb(218, 218, 218);
        internal static readonly Color Muted = Color.FromArgb(88, 88, 88);
        internal static readonly Color Orange = Color.FromArgb(255, 165, 0);
        internal static readonly Color Gold = Color.FromArgb(255, 191, 61);

        internal static GraphicsPath Rounded(RectangleF bounds, float radius)
        {
            float d = radius * 2;
            var path = new GraphicsPath();
            path.AddArc(bounds.Left, bounds.Top, d, d, 180, 90);
            path.AddArc(bounds.Right - d, bounds.Top, d, d, 270, 90);
            path.AddArc(bounds.Right - d, bounds.Bottom - d, d, d, 0, 90);
            path.AddArc(bounds.Left, bounds.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        internal static double EaseOut(double t) { return 1 - Math.Pow(1 - t, 3); }
    }

    internal sealed class ChatButton : Button
    {
        internal enum Symbol { None, Frame, Message, Close }
        private readonly Symbol symbol;
        private readonly bool dark;
        private bool highlighted;
        private bool hovered;
        private bool pressed;

        internal ChatButton(string text, Rectangle bounds, Symbol symbol = Symbol.None, bool dark = false, bool primary = false)
        {
            this.symbol = symbol;
            this.dark = dark;
            highlighted = primary;
            Text = text;
            AccessibleName = text;
            Bounds = bounds;
            Cursor = Cursors.Hand;
            SetStyle(ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        }

        internal void Highlight(bool value)
        {
            if (highlighted == value) return;
            highlighted = value;
            Invalidate();
        }

        protected override void OnMouseEnter(EventArgs e) { hovered = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hovered = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { pressed = e.Button == MouseButtons.Left; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            var fill = highlighted ? (pressed ? Color.DarkOrange : hovered ? GooseStyle.Gold : GooseStyle.Orange)
                : dark ? (hovered ? Color.FromArgb(52, 52, 52) : GooseStyle.Ink)
                : (hovered ? GooseStyle.Rule : GooseStyle.Field);
            var ink = dark && !highlighted ? GooseStyle.Paper : GooseStyle.Ink;
            using (var shape = GooseStyle.Rounded(new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f), 10))
            using (var background = new SolidBrush(fill))
            using (var stroke = new Pen(GooseStyle.Rule))
            {
                g.FillPath(background, shape);
                if (!dark && !highlighted) g.DrawPath(stroke, shape);
                if (Focused && ShowFocusCues)
                {
                    stroke.Color = ink;
                    using (var focus = GooseStyle.Rounded(new RectangleF(3, 3, Width - 7, Height - 7), 7))
                        g.DrawPath(stroke, focus);
                }
            }

            int x = symbol == Symbol.Close ? Width / 2 - 7 : 12;
            int y = Height / 2 - 7;
            using (var pen = new Pen(ink, 1.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
            {
                if (symbol == Symbol.Frame)
                {
                    g.DrawLines(pen, new[] { new Point(x, y + 5), new Point(x, y), new Point(x + 5, y) });
                    g.DrawLines(pen, new[] { new Point(x + 9, y), new Point(x + 14, y), new Point(x + 14, y + 5) });
                    g.DrawLines(pen, new[] { new Point(x, y + 9), new Point(x, y + 14), new Point(x + 5, y + 14) });
                    g.DrawLines(pen, new[] { new Point(x + 9, y + 14), new Point(x + 14, y + 14), new Point(x + 14, y + 9) });
                }
                else if (symbol == Symbol.Message)
                {
                    g.DrawLines(pen, new[] { new Point(x + 1, y + 1), new Point(x + 14, y + 1),
                        new Point(x + 14, y + 10), new Point(x + 6, y + 10), new Point(x + 1, y + 14), new Point(x + 1, y + 1) });
                    g.DrawLine(pen, x + 4, y + 5, x + 11, y + 5);
                }
                else if (symbol == Symbol.Close)
                {
                    g.DrawLine(pen, x + 3, y + 3, x + 11, y + 11);
                    g.DrawLine(pen, x + 11, y + 3, x + 3, y + 11);
                    return;
                }
            }
            var textBounds = symbol == Symbol.None ? ClientRectangle : new Rectangle(34, 0, Width - 39, Height);
            TextRenderer.DrawText(g, Text, Font, textBounds, ink, TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine | TextFormatFlags.NoPadding |
                (symbol == Symbol.None ? TextFormatFlags.HorizontalCenter : TextFormatFlags.Left));
        }
    }
}
