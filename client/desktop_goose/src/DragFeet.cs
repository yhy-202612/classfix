using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // Follow the body in the same frame, even on the first mouse move. Only
    // the small trailing offset has inertia. Foot spacing follows the rig.
    internal sealed class DragFeet
    {
        private Vector2 last, lag;
        private float lastTime, phase;

        internal void Begin(Vector2 position)
        {
            last = position;
            lag = Vector2.zero;
            lastTime = phase = 0f;
        }

        internal void Update(ProceduralFeets feet, Vector2 position, float direction, float now)
        {
            float dt = Math.Max(0f, now - lastTime);
            lastTime = now;
            lag = lag * (float)Math.Exp(-dt / 0.055f) + (last - position);
            last = position;
            float length = Vector2.Magnitude(lag);
            if (length > 6f) lag = lag * (6f / length);
            if (length < 0.05f) lag = Vector2.zero;

            // Never rotate the two legs around the cursor on a reversal.
            // Kick along the goose's forward axis, perpendicular to its stance.
            float strength = Vector2.Magnitude(lag) / 6f;
            phase += Math.Min(dt, 0.1f) * (9f + 12f * strength);
            Vector2 kick = Vector2.GetFromAngleDegrees(direction) * (3f * strength * (float)Math.Sin(phase));
            Vector2 trail = new Vector2(lag.x, lag.y * 0.5f);
            WanderStop.Stand(feet, position, direction);
            feet.lFootPos += trail + kick;
            feet.rFootPos += trail - kick;
        }
    }
}
