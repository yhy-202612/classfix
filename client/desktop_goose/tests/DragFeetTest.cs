using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Compile with DragFeet.cs, WanderStop.cs and the stock v0.31 SDK.
    internal static class DragFeetTest
    {
        private static int cases;

        private static void Check(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
            cases++;
        }

        private static void CheckContact()
        {
            var foot = new DragFeet.Foot();
            foot.Position = Vector2.zero;
            Vector2 pull = foot.Pull(new Vector2(3, 0), Vector2.zero, 1f, .002f);
            Check(foot.Position.x == 0 && pull.x > 0, "A planted foot must resist the leg");
            foot.Pull(new Vector2(14, 0), Vector2.zero, 1f, .002f);
            Check(foot.Position.x > 0, "Static friction should break away");
            Vector2 before = foot.Velocity;
            foot.Pull(foot.Position, before, 1f, .002f);
            Check(foot.Velocity.x < before.x && foot.Velocity.x > 0, "Sliding friction should slow a moving foot");
            foot.Velocity = new Vector2(1, 0);
            foot.Pull(foot.Position, foot.Velocity, 1f, .002f);
            Check(foot.Velocity.x == 0, "Friction reversed the foot");
        }

        private static float Throw(int fps, float angle, float speed, bool pause)
        {
            var motion = new DragFeet();
            var feet = new ProceduralFeets();
            Vector2 home = new Vector2(320, 320);
            WanderStop.Stand(feet, home, angle);
            motion.Begin(feet, home, 1920, 1080);
            float low = 0, high = 0, lag = 0;
            for (int i = 1; i <= fps; i++)
            {
                home = new Vector2(320 + speed * i / fps, 320);
                motion.Update(feet, home, angle, (float)i / fps);
                float swing = feet.lFootPos.x - feet.rFootPos.x;
                low = Math.Min(low, swing);
                high = Math.Max(high, swing);
                lag = Math.Max(lag, motion.Position.x - Math.Min(feet.lFootPos.x, feet.rFootPos.x));
            }
            if (speed >= 800f)
            {
                Check(low < -5f && high > 5f, "Alternating kicks lost");
                Check(lag > 16f, "No inertia during drag");
            }
            Vector2 last = motion.Position;
            motion.Update(feet, home, angle, 1f);
            Check(Vector2.Distance(last, motion.Position) < 0.001f, "Double integration on repaint");
            if (pause) motion.Update(feet, home, angle, 1.25f);
            if (pause || speed < 90f)
            {
                Check(!motion.Release(), "A slow or stationary release must not slide");
                return 0;
            }
            Check(motion.Release(), "No glide on throw");
            int frame = 0;
            while (motion.Gliding && frame < fps * 2)
                motion.Update(feet, home, angle, 1f + (float)++frame / fps);
            float travel = motion.Position.x - last.x;
            Check(!motion.Gliding && frame <= fps, "Foot reaction did not stop the body");
            Check(travel > 0 && travel < 240, "Unexpected travel " + travel);
            return travel;
        }

        private static void CheckReversalAndBounds()
        {
            var feet = new ProceduralFeets();
            var motion = new DragFeet();
            Vector2 home = new Vector2(600, 300);
            WanderStop.Stand(feet, home, 180);
            motion.Begin(feet, home, 1000, 600);
            for (int i = 1; i <= 12; i++)
            {
                Vector2 target = i < 7 ? new Vector2(940, 420) : new Vector2(-200, -400);
                motion.Update(feet, target, 180, i * .016f);
                Check(motion.Position.x >= 35 && motion.Position.y >= 50 &&
                      motion.Position.x <= 965 && motion.Position.y <= 590, "Escaped the display");
                Check(Vector2.Distance(feet.lFootPos, motion.Position) < 160 &&
                      Vector2.Distance(feet.rFootPos, motion.Position) < 160, "Unstable leg after reversal");
            }
            motion.Stop();
            Check(!motion.Gliding, "Interrupted glide");
        }

        public static void Main()
        {
            CheckContact();
            CheckReversalAndBounds();
            Throw(60, 180, 60, false);
            Throw(60, 180, 850, true);
            float reference = Throw(60, 180, 850, false);
            Check(Throw(60, 180, 400, false) < reference, "Throw strength ignored");
            foreach (int fps in new[] { 15, 24, 30, 60, 120, 144 })
            foreach (float angle in new[] { -179f, -90f, -35f, 0f, 63f, 90f, 180f })
                Check(Math.Abs(Throw(fps, angle, 850, false) - reference) < 8f, "Frame rate dependent glide");
            Console.WriteLine("Drag feet checks passed: " + cases + ", glide at 850 px/s: " + reference);
        }
    }
}
