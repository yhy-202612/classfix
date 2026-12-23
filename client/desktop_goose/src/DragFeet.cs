using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    internal sealed class DragFeet
    {
        // Distance from the actual body centre, including the vertical leg length.
        private const int DefaultReach = 36;
        private float maxReach = DefaultReach;

        internal void Configure(int? pixels)
        {
            maxReach = Math.Max(18, Math.Min(48, pixels ?? DefaultReach));
        }

        private Vector2 last, trail, left, right;
        private float lastTime, phase;

        internal void Begin(ProceduralFeets feet, Vector2 position)
        {
            last = position;
            left = feet.lFootPos - position;
            right = feet.rFootPos - position;
            trail = Vector2.zero;
            lastTime = phase = 0f;
        }

        internal Vector2 Limit(Vector2 point, Vector2 center)
        {
            Vector2 offset = point - center;
            float distance = Vector2.Magnitude(offset);
            return distance > maxReach ? center + offset * (maxReach / distance) : point;
        }

        internal void Update(ProceduralFeets feet, Vector2 position, Vector2 center, float direction, float now)
        {
            float dt = Math.Max(0f, now - lastTime);
            lastTime = now;
            // Integrate pointer motion between paints, including multiple moves
            // in one frame. Filter the feet only. The body stays on the cursor.
            const float response = 0.04f;
            trail = trail * (float)Math.Exp(-dt / response) + (last - position);
            last = position;
            float length = Vector2.Magnitude(trail);
            const float maxTrail = 2400f * response;
            if (length > maxTrail)
            {
                trail *= maxTrail / length;
                length = maxTrail;
            }
            float speed = length / response;

            WanderStop.Stand(feet, position, direction);
            Vector2 targetLeft = Vector2.zero;
            Vector2 targetRight = feet.rFootPos - position;
            if (speed > 30f)
            {
                // Keep the original speed-dependent trailing direction, amplitude,
                // phase and alternating kick. Ease into standing as motion dies out.
                Vector2 axis = trail * (1f / length);
                Vector2 side = new Vector2(-axis.y, axis.x) * 4f;
                phase += Math.Min(dt, 0.1f) * (8f + Math.Min(14f, speed / 90f));
                float amplitude = 8f + Math.Min(22f, speed * 0.03f);
                float wave = 0.45f * (float)Math.Sin(phase);
                float weight = Math.Min(1f, (speed - 30f) / 60f);
                targetLeft = (axis * (amplitude * (0.55f + wave)) + side) * weight;
                targetRight = Vector2.Lerp(targetRight, axis * (amplitude * (0.55f - wave)) - side, weight);
            }

            float follow = 1f - (float)Math.Exp(-dt / 0.022f);
            left = Vector2.Lerp(left, targetLeft, follow);
            right = Vector2.Lerp(right, targetRight, follow);
            feet.lFootPos = Limit(position + left, center);
            feet.rFootPos = Limit(position + right, center);
        }
    }
}
