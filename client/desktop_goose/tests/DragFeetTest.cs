using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Compile with DragFeet.cs, WanderStop.cs and the stock v0.31 SDK.
    internal static class DragFeetTest
    {
        private static void Check(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }

        private static void CheckReach(ProceduralFeets feet, Vector2 center)
        {
            Check(Vector2.Distance(feet.lFootPos, center) <= 26.001f, "Left foot detached");
            Check(Vector2.Distance(feet.rFootPos, center) <= 26.001f, "Right foot detached");
            Check(feet.lFootMoveTimeStart < 0 && feet.rFootMoveTimeStart < 0, "Stale walking step");
        }

        private static void CheckReversal()
        {
            var feet = new ProceduralFeets();
            var motion = new DragFeet();
            var home = new Vector2(1530, 800);
            const float angle = 180f;
            WanderStop.Stand(feet, home, angle);
            motion.Configure(26);
            motion.Begin(feet, home);
            float now = 0f;
            // Fast pull up and left, pause and reverse between successive paints.
            foreach (var move in new[] {
                new Vector2(-60, -50), new Vector2(-42, -5), new Vector2(-80, 6),
                new Vector2(-65, 14), new Vector2(-51, -8), new Vector2(-76, 16),
                new Vector2(-10, 10), Vector2.zero, new Vector2(52, -28), new Vector2(94, -65)
            })
            {
                home += move;
                now += 0.016f;
                var center = home + new Vector2(-3, -15);
                motion.Update(feet, home, center, angle, now);
                CheckReach(feet, center);
                var left = feet.lFootPos;
                var right = feet.rFootPos;
                motion.Update(feet, home, center, angle, now);
                Check(Vector2.Distance(left, feet.lFootPos) < 0.001f &&
                      Vector2.Distance(right, feet.rFootPos) < 0.001f, "Double step on repaint");
            }
        }

        private static void CheckDrag(int fps, float angle)
        {
            var motion = new DragFeet();
            var feet = new ProceduralFeets();
            Vector2 home = new Vector2(520, 320);
            Vector2 side = Vector2.GetFromAngleDegrees(angle + 90f) * feet.feetDistanceApart;
            Vector2 offset = new Vector2(0, -14);
            WanderStop.Stand(feet, home, angle);
            motion.Configure(26);
            motion.Begin(feet, home);
            feet.lFootMoveTimeStart = feet.rFootMoveTimeStart = 1f;
            float low = 0, high = 0, lag = 0;
            for (int i = 1; i <= fps; i++)
            {
                home += new Vector2(-850f / fps, 0);
                for (int j = 0; j < 2; j++)
                {
                    motion.Update(feet, home, home + offset, angle, (i + j * 0.5f) / fps);
                    CheckReach(feet, home + offset);
                    float swing = feet.lFootPos.x - feet.rFootPos.x;
                    low = Math.Min(low, swing);
                    high = Math.Max(high, swing);
                    lag = Math.Max(lag, Math.Max(feet.lFootPos.x, feet.rFootPos.x) - home.x);
                }
            }
            Check(low < -5f && high > 5f, "Alternating kicks lost");
            Check(lag > 16f, "Trailing motion lost");
            for (int i = 1; i <= fps; i++)
            {
                home += new Vector2(0, -1600f / fps);
                motion.Update(feet, home, home + offset, angle, 1f + (float)i / fps);
                CheckReach(feet, home + offset);
            }
            motion.Update(feet, home, home + offset, angle, 2.6f);
            Check(Vector2.Distance(home, feet.lFootPos) < 0.01f, "Left foot did not settle");
            Check(Vector2.Distance(home + side, feet.rFootPos) < 0.01f, "Right foot did not settle");
        }

        public static void Main()
        {
            var center = new Vector2(120, -50);
            var near = center + new Vector2(12, 16);
            var motion = new DragFeet();
            Check(Vector2.Distance(motion.Limit(near, center), near) == 0, "In-range foot changed");
            var far = center + new Vector2(30, 40);
            foreach (int? limit in new int?[] { null, -1, 18, 26, 36, 42, 48, 999 })
            {
                motion.Configure(limit);
                float expected = Math.Max(18, Math.Min(48, limit ?? 36));
                Check(Math.Abs(Vector2.Distance(motion.Limit(far, center), center) - expected) < 0.001f,
                      "Changed setting not applied");
            }
            motion.Configure(26);
            Check(Vector2.Distance(motion.Limit(far, center), center + new Vector2(15.6f, 20.8f)) < 0.001f,
                  "Radial clamp changed direction");
            CheckReversal();
            int cases = 11;
            foreach (int fps in new[] { 15, 24, 30, 60, 120, 144 })
            foreach (float angle in new[] { -179f, -90f, -35f, 0f, 63f, 90f, 180f })
            {
                CheckDrag(fps, angle);
                cases++;
            }
            Console.WriteLine("Drag feet checks passed: " + cases);
        }
    }
}
