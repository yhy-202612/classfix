using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Compile with DragFeet.cs, WanderStop.cs and the stock v0.31 SDK.
    internal static class DragFeetTest
    {
        private static void Check(bool condition)
        {
            if (!condition) throw new InvalidOperationException("Unexpected foot position during drag.");
        }

        private static void CheckReversal()
        {
            // A fast pull up and left, a pause, then a diagonal reversal.
            // Each pointer event can be painted before the next physics tick.
            var feet = new ProceduralFeets();
            var motion = new DragFeet();
            var home = new Vector2(1530, 800);
            const float angle = 180f;
            WanderStop.Stand(feet, home, angle);
            motion.Begin(home);
            var side = Vector2.GetFromAngleDegrees(angle + 90f) * feet.feetDistanceApart;
            float now = 0f;
            foreach (var move in new[] {
                new Vector2(-60, -50), new Vector2(-42, -5), new Vector2(-80, 6),
                new Vector2(-65, 14), new Vector2(-51, -8), new Vector2(-76, 16),
                new Vector2(-10, 10), Vector2.zero, new Vector2(52, -28), new Vector2(94, -65)
            })
            {
                home += move;
                now += 0.016f;
                motion.Update(feet, home, angle, now);
                Check(Vector2.Distance(feet.lFootPos, home) <= 9.01f);
                Check(Vector2.Distance(feet.rFootPos, home + side) <= 9.01f);
            }
            // A release can follow the last move without an intervening frame.
            WanderStop.Stand(feet, home, angle);
            Check(Vector2.Distance(feet.lFootPos, home) < 0.01f);
            Check(Vector2.Distance(feet.rFootPos, home + side) < 0.01f);
        }

        public static void Main()
        {
            CheckReversal();
            int cases = 1;
            foreach (int fps in new[] { 15, 30, 60, 144 })
            foreach (float angle in new[] { -179f, -90f, -35f, 0f, 63f, 90f, 180f })
            {
                var motion = new DragFeet();
                var feet = new ProceduralFeets();
                Vector2 home = new Vector2(520, 320);
                Vector2 side = Vector2.GetFromAngleDegrees(angle + 90f);
                Vector2 forward = Vector2.GetFromAngleDegrees(angle);
                motion.Begin(home);
                feet.lFootMoveTimeStart = feet.rFootMoveTimeStart = 1f;
                float low = 0, high = 0;
                for (int i = 0; i < fps; i++)
                {
                    // Large first jump, vertical drag, rapid reversal and a
                    // stationary frame between pointer events.
                    home += i == 0 ? new Vector2(740, -190)
                        : i < fps / 2 ? new Vector2(0, 15) : new Vector2(-18, -3);
                    for (int j = 0; j < 2; j++)
                    {
                        motion.Update(feet, home, angle, (i + j * 0.5f) / fps);
                        Vector2 span = feet.rFootPos - feet.lFootPos;
                        Check(Vector2.Distance(home, feet.lFootPos) <= 9.01f);
                        Check(Vector2.Distance(home + side * feet.feetDistanceApart, feet.rFootPos) <= 9.01f);
                        Check(Math.Abs(span.x * side.x + span.y * side.y - feet.feetDistanceApart) < 0.01f);
                        Check(feet.lFootMoveTimeStart < 0 && feet.rFootMoveTimeStart < 0);
                        float swing = span.x * forward.x + span.y * forward.y;
                        low = Math.Min(low, swing);
                        high = Math.Max(high, swing);
                    }
                }
                Check(low < -1f && high > 1f);
                motion.Update(feet, home, angle, 1.5f);
                Check(Vector2.Distance(home, feet.lFootPos) < 0.01f);
                Check(Vector2.Distance(home + side * feet.feetDistanceApart, feet.rFootPos) < 0.01f);
                cases++;
            }
            Console.WriteLine("Drag feet checks passed: " + cases);
        }
    }
}
