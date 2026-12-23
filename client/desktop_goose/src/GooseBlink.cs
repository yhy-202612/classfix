using System;
using System.Drawing;
using System.Windows.Forms;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Wake only at eyelid transitions, including when the stock idle loop is paused.
    internal sealed class GooseBlink : IDisposable
    {
        internal enum Pose { Open, Half, Closed }
        private readonly Timer timer = new Timer();
        private readonly Random random = new Random();
        private readonly Action repaint;
        private bool opening;
        internal Pose Current { get; private set; }

        internal GooseBlink(Action repaint)
        {
            this.repaint = repaint;
            timer.Tick += delegate { Advance(); };
        }

        internal void Start()
        {
            if (!timer.Enabled) Schedule();
        }

        private void Schedule()
        {
            timer.Interval = random.Next(3000, 7501);
            timer.Start();
        }

        internal void Advance()
        {
            timer.Stop();
            if (Current == Pose.Half && opening)
            {
                Current = Pose.Open;
                Schedule();
            }
            else
            {
                opening = Current == Pose.Closed;
                Current = Current == Pose.Half ? Pose.Closed : Pose.Half;
                timer.Interval = Current == Pose.Closed ? random.Next(60, 91) : opening ? 55 : 35;
                timer.Start();
            }
            repaint();
        }

        internal void Stop()
        {
            timer.Stop();
            Current = Pose.Open;
            opening = false;
        }

        internal static void Draw(GooseEntity goose, Graphics graphics, Pose pose, bool restoreOpenEyes)
        {
            if (pose == Pose.Open && !restoreOpenEyes) return;
            // Desktop Goose v0.31 projects each eye separately, then truncates to pixels.
            var forward = Vector2.GetFromAngleDegrees(goose.direction);
            var across = Vector2.GetFromAngleDegrees(goose.direction + 90f);
            var scale = new Vector2(1.3f, 0.4f);
            var head = goose.rig.neckHeadPoint + new Vector2(0, -3);
            var left = head + -across * scale * 5f + forward * 5f;
            var right = head + across * scale * 5f + forward * 5f;
            // In profile the far eye meets the fur. Keep both dots in front of the brim.
            if (pose == Pose.Open)
            {
                graphics.FillEllipse(Brushes.Black, (int)left.x - 2, (int)left.y - 2, 4, 4);
                graphics.FillEllipse(Brushes.Black, (int)right.x - 2, (int)right.y - 2, 4, 4);
                return;
            }
            var feathers = goose.renderData.brushGooseWhite;
            // Clear both dots first: they can overlap when the head turns sideways.
            graphics.FillEllipse(feathers, (int)left.x - 2, (int)left.y - 2, 4, 4);
            graphics.FillEllipse(feathers, (int)right.x - 2, (int)right.y - 2, 4, 4);
            DrawLid(graphics, left, pose);
            DrawLid(graphics, right, pose);
        }

        private static void DrawLid(Graphics graphics, Vector2 point, Pose pose)
        {
            int x = (int)point.x, y = (int)point.y;
            if (pose == Pose.Closed) graphics.FillRectangle(Brushes.Black, x - 2, y, 4, 1);
            else graphics.FillRectangle(Brushes.Black, x - 2, y - 1, 4, 2);
        }

        public void Dispose() { timer.Dispose(); }
    }
}
