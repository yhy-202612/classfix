using System;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // World-space foot contacts. Forces use pixels, seconds and a unit foot mass.
    internal sealed class DragFeet
    {
        internal sealed class Foot
        {
            internal Vector2 Position, Velocity;

            internal Vector2 Pull(Vector2 home, Vector2 bodyVelocity, float load, float dt)
            {
                // The leg stiffens as it stretches. Damping depends on relative
                // velocity, so moving the whole bird doesn't create extra drag.
                Vector2 stretch = home - Position;
                float stiffness = 1900f + 85f * Vector2.Magnitude(stretch);
                float damping = 1.5f * (float)Math.Sqrt(stiffness);
                Vector2 pull = (stretch * stiffness + (bodyVelocity - Velocity) * damping)
                    * (1f / (1f + dt * (damping + dt * stiffness)));
                const float staticFriction = 13000f, slidingFriction = 8600f;
                if (Vector2.Magnitude(Velocity) < 0.1f && Vector2.Magnitude(pull) <= staticFriction * load)
                {
                    Velocity = Vector2.zero;
                }
                else
                {
                    Vector2 next = Velocity + pull * dt;
                    float speed = Vector2.Magnitude(next);
                    // Friction can stop a sliding foot, never reverse its velocity.
                    float loss = slidingFriction * load * dt;
                    Velocity = speed <= loss ? Vector2.zero : next * (1f - loss / speed);
                    Position += Velocity * dt;
                }
                return pull;
            }
        }

        private readonly Foot left = new Foot(), right = new Foot();
        private Vector2 target, velocity;
        private float lastTime, lastMove, phase, releasedAt;
        private float maxX, maxY;
        internal Vector2 Position { get; private set; }
        internal bool Gliding { get; private set; }

        internal void Begin(ProceduralFeets feet, Vector2 position, int width, int height)
        {
            Position = target = position;
            maxX = width - 35;
            maxY = height - 10;
            left.Position = feet.lFootPos;
            right.Position = feet.rFootPos;
            velocity = left.Velocity = right.Velocity = Vector2.zero;
            lastTime = lastMove = phase = 0f;
            Gliding = false;
        }

        internal void Stop() { Gliding = false; }

        internal bool Release()
        {
            float speed = Vector2.Magnitude(velocity);
            if (speed < 110f || lastTime - lastMove > .09f) return false;
            // Avoid converting a single large cursor jump into a screen-wide throw.
            float scale = Math.Min(1f, 900f / speed);
            velocity *= scale;
            left.Velocity *= scale;
            right.Velocity *= scale;
            releasedAt = lastTime;
            Gliding = true;
            return true;
        }

        internal void Update(ProceduralFeets feet, Vector2 cursor, float direction, float now)
        {
            // Substep long paint intervals and interpolate pointer samples.
            // Duplicate move/paint events at the same timestamp apply no force.
            float duration = Math.Min(.1f, Math.Max(0f, now - lastTime));
            Vector2 next = new Vector2(Math.Max(35f, Math.Min(maxX, cursor.x)),
                                       Math.Max(50f, Math.Min(maxY, cursor.y)));
            if (!Gliding && Vector2.Distance(target, next) > 0f) lastMove = now;
            int steps = (int)Math.Ceiling(duration * 400f);
            Vector2 stance = Vector2.GetFromAngleDegrees(direction + 90f) * feet.feetDistanceApart;
            for (int i = 1; i <= steps; i++)
                Step(Vector2.Lerp(target, next, (float)i / steps), stance, duration / steps);
            target = next;
            lastTime = now;

            if (Gliding && (now - releasedAt > 1f || (Vector2.Magnitude(velocity) < 8f &&
                Vector2.Magnitude(left.Velocity) < 10f && Vector2.Magnitude(right.Velocity) < 10f)))
                Gliding = false;

            feet.lFootMoveTimeStart = feet.rFootMoveTimeStart = -1f;
            feet.lFootPos = left.Position;
            feet.rFootPos = right.Position;
        }

        private void Step(Vector2 cursor, Vector2 stance, float dt)
        {
            float speed = Vector2.Magnitude(velocity);
            Vector2 a = Position, b = Position + stance;
            float load = 0f;
            if (!Gliding && speed > 90f)
            {
                // Alternate the trailing leg and transfer weight to the other foot.
                float moving = Math.Min(1f, (speed - 90f) / 240f);
                phase += dt * (8f + Math.Min(14f, speed / 90f));
                float wave = (float)Math.Sin(phase);
                Vector2 axis = velocity * (-1f / speed);
                Vector2 side = new Vector2(-axis.y, axis.x) * 4f;
                float stride = 8f + Math.Min(22f, speed * .03f);
                a += (axis * (stride * (.55f + .45f * wave)) + side) * moving;
                b += (axis * (stride * (.55f - .45f * wave)) - side - stance) * moving;
                load = .55f * wave * moving;
            }

            Vector2 legs = left.Pull(a, velocity, 1f + load, dt) + right.Pull(b, velocity, 1f - load, dt);
            // The hand pulls the body while held. On release the two equal and
            // opposite leg reactions are the only horizontal force on it.
            Vector2 grip = cursor - Position;
            float strain = Vector2.Magnitude(grip) / 80f;
            // A large mouse jump can't supply unlimited force through the hand.
            Vector2 hand = Gliding ? Vector2.zero :
                grip * (16000f / (float)Math.Sqrt(1f + strain * strain)) - velocity * 220f;
            velocity += (hand - legs * .2f) * dt;
            Vector2 pos = Position + velocity * dt;
            if (pos.x < 35f || pos.x > maxX) velocity.x = 0f;
            if (pos.y < 50f || pos.y > maxY) velocity.y = 0f;
            Position = new Vector2(Math.Max(35f, Math.Min(maxX, pos.x)), Math.Max(50f, Math.Min(maxY, pos.y)));
        }
    }
}
