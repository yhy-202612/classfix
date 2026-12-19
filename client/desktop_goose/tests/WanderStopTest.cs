using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Standalone numerical checks. Uses the v0.31 SDK, no desktop or microphone.
    internal static class WanderStopTest
    {
        private static void Check(bool ok)
        {
            if (!ok) throw new InvalidOperationException("Wander stop invariant failed.");
        }

        public static void Main()
        {
            int cases = 0;
            foreach (int fps in new[] { 30, 60, 120, 144 })
            foreach (float falloff in new[] { 1.10f, 1.45f, 2.60f })
            foreach (float angle in new[] { -179f, -90f, -23f, 0f, 47f, 90f, 180f })
            {
                float previous = 1f;
                for (int i = 0; i <= fps; i++)
                {
                    float v = WanderStop.SpeedRatio((float)i / fps, falloff);
                    Check(v <= previous && (i == fps ? v == 0f : v > 0f));
                    previous = v;
                }
                Check(WanderStop.SpeedRatio(0.71f, falloff) == 0.2f);
                Vector2 anchor = new Vector2(416, 297);
                Vector2 forward = Vector2.GetFromAngleDegrees(angle);
                var feet = new ProceduralFeets();
                WanderStop.Stand(feet, anchor, angle);
                Vector2 right = feet.rFootPos;
                feet.lFootPos += forward * 2f;
                feet.rFootPos -= forward * 4f;
                var stop = new WanderStop();
                feet.rFootMoveTimeStart = 0.8f;
                Check(!stop.Finish(feet, anchor, angle, 1f));
                Check(Vector2.Distance(right, feet.rFootPos) > 3.99f);
                feet.rFootMoveTimeStart = -1f;
                bool done = false;
                for (int i = 0; i < fps && !done; i++)
                {
                    float t = (float)i / fps;
                    done = stop.Finish(feet, anchor, angle, 1f + t);
                    if (t < .10f) Check(Vector2.Distance(anchor, feet.lFootPos) > 1.99f);
                    if (done) Check(t >= .21f && t < .25f);
                }
                Vector2 span = feet.rFootPos - feet.lFootPos;
                Check(done && Vector2.Distance(anchor, feet.lFootPos) < .001f);
                Check(Math.Abs(Vector2.Magnitude(span) - feet.feetDistanceApart) < .001f);
                Check(Math.Abs(span.x * forward.x + span.y * forward.y) < .001f);
                cases++;
            }
            Console.WriteLine("Wander stop checks passed: " + cases);
        }
    }
}
