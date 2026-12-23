using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Use the v0.31 foot homes: position is the left foot's anchor, not the midpoint.
    internal sealed class WanderStop
    {
        private float alignStart = -1f;
        private Vector2 left, right;
        private bool leftFirst;

        internal const float TailSeconds = 1.4f;

        internal static float SpeedRatio(float seconds, float brakingTime, float falloff, float entrySpeed)
        {
            if (entrySpeed <= 0f || brakingTime <= 0f || seconds >= brakingTime + TailSeconds) return 0f;
            if (seconds <= 0f) return 1f;
            // Roll into the final few pixels without stopping and accelerating again.
            float crawl = Math.Min(.10f, 6f / entrySpeed);
            if (seconds >= brakingTime)
                return crawl * (1f - Ease((seconds - brakingTime) / TailSeconds));
            float elapsed = seconds / brakingTime;
            // Ease into a slow final stride. Retain momentum relative to the
            // incoming speed so a goose already moving slowly never speeds up.
            const float carry = 0.20f;
            if (elapsed < 0.60f)
                return carry + (1f - carry) * (float)Math.Pow(1f - elapsed / 0.60f, falloff);
            if (elapsed < 0.74f) return carry;
            return crawl + (carry - crawl) * (1f - Ease((elapsed - 0.74f) / 0.26f));
        }

        private static float Ease(float t)
        {
            t = Math.Max(0f, Math.Min(1f, t));
            return t * t * (3f - 2f * t);
        }

        private static Vector2 RightHome(ProceduralFeets feet, Vector2 position, float direction)
        {
            return position + Vector2.GetFromAngleDegrees(direction + 90f) * feet.feetDistanceApart;
        }

        internal static void Stand(ProceduralFeets feet, Vector2 position, float direction)
        {
            feet.lFootMoveTimeStart = feet.rFootMoveTimeStart = -1f;
            feet.lFootPos = position;
            feet.rFootPos = RightHome(feet, position, direction);
        }

        internal void Reset() { alignStart = -1f; }

        internal bool Finish(ProceduralFeets feet, Vector2 position, float direction, float now)
        {
            // The stock solver leaves a small overshoot on landing. Let it land
            // before correcting the larger offset first, one planted foot at a time.
            if (feet.lFootMoveTimeStart >= 0f || feet.rFootMoveTimeStart >= 0f)
            {
                Reset();
                return false;
            }
            Vector2 rightHome = RightHome(feet, position, direction);
            if (alignStart < 0f)
            {
                left = feet.lFootPos;
                right = feet.rFootPos;
                float dl = Vector2.Distance(left, position);
                float dr = Vector2.Distance(right, rightHome);
                if (Math.Max(dl, dr) < 0.01f) return true;
                leftFirst = dl >= dr;
                alignStart = now;
            }
            float phase = (now - alignStart) / 0.105f;
            if (phase >= 2f)
            {
                Stand(feet, position, direction);
                return true;
            }
            feet.lFootPos = Vector2.Lerp(left, position, Ease(phase - (leftFirst ? 0f : 1f)));
            feet.rFootPos = Vector2.Lerp(right, rightHome, Ease(phase - (leftFirst ? 1f : 0f)));
            return false;
        }
    }
}
