using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Reflection;
using System.Windows.Forms;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    // This DLL is loaded by the v0.31 mod loader inside GooseDesktop.exe.
    public sealed class EveTechMod : IMod
    {
        public void Init()
        {
            string pipe = Environment.GetEnvironmentVariable("EVETECH_GOOSE_PIPE");
            if (String.IsNullOrEmpty(pipe)) return;

            var stock = Assembly.GetEntryAssembly();
            var database = stock.GetType("GooseDesktop.Refactor.GooseTasks.GooseTaskDatabase", true);
            // The SDK queries the task pool but has no setter. This field is pinned to v0.31.
            var random = (List<int>)database.GetField("randomlyPickableTaskIndices",
                BindingFlags.NonPublic | BindingFlags.Static).GetValue(null);
            random.Clear();
            random.Add(API.TaskDatabase.getTaskIndexByID("Wander"));

            var program = stock.GetType("GooseDesktop.Program", true);
            var form = (Form)program.GetField("mainForm").GetValue(null);
            var idle = (EventHandler)Delegate.CreateDelegate(typeof(EventHandler),
                program.GetMethod("HandleApplicationIdle", BindingFlags.NonPublic | BindingFlags.Static));
            var config = stock.GetType("GooseDesktop.GooseConfig", true).GetField("settings").GetValue(null);
            config.GetType().GetField("FirstWanderTimeSeconds").SetValue(config, 20f);
            config.GetType().GetField("MinWanderingTimeSeconds").SetValue(config, 20f);
            config.GetType().GetField("MaxWanderingTimeSeconds").SetValue(config, 40f);
            InjectionPoints.PreTickEventHandler attach = null;
            attach = entity =>
            {
                InjectionPoints.PreTickEvent -= attach;
                var goose = new StockGoose(entity, form, idle);
                Program.StartMod(pipe, goose, form);
            };
            InjectionPoints.PreTickEvent += attach;
        }
    }

    public sealed class ClassroomWalk : GooseTaskInfo
    {
        internal const string Id = "EveTechWalk";
        public ClassroomWalk()
        {
            taskID = Id;
            canBePickedRandomly = false;
        }

        private sealed class WalkData : GooseTaskData { }

        public override GooseTaskData GetNewTaskData(GooseEntity goose)
        {
            API.Goose.setSpeed(goose, GooseEntity.SpeedTiers.Walk);
            return new WalkData();
        }

        public override void RunTask(GooseEntity goose) { }
    }

    internal interface IGoose : IDisposable
    {
        Point Position { get; }
        Point Beak { get; }
        bool Visible { get; }
        event Action<Point> Tapped;
        event Action Frame;
        void TargetScreen(Rectangle area);
        void ResetPosition(Point point, bool facesRight);
        void Relocate(Point point);
        bool Move(Point target);
        void Wander();
        string ConfigureWander(HostMessage value);
        void Show();
        void Hide();
        void AllowClicks(bool value);
        void DrawNestPose(Graphics graphics, bool hideFeet, GooseBlink.Pose pose);
        void BringNotepad(string answer, Rectangle work);
        bool IsBringingNotepad { get; }
        void FinishNotepad();
        void CloseNotepad();
    }

    internal sealed class StockGoose : IGoose
    {
        private readonly GooseEntity goose;
        private readonly Form form;
        private readonly Control canvas;
        private readonly GooseBlink blink;
        private readonly EventHandler stockIdle;
        private readonly DesktopWindow desktopWindow;
        private readonly GooseEntity.RenderFunction draw;
        private readonly int classroomWalk;
        private readonly GooseEntity.TickFunction stockTick;
        private readonly StockWanderPause wanderPause;
        private readonly string honkPath;
        private NotepadDelivery notepad;
        private bool audioOpen;
        private bool shown;
        private bool clickThrough = true;
        private bool allowClicks = true;
        private bool pressed;
        private bool dragging;
        private Point pressCursor;
        private Point pressPosition;
        private Point origin;
        private readonly System.Windows.Forms.Timer dragTimer = new System.Windows.Forms.Timer { Interval = 30 };
        private readonly Stopwatch dragClock = new Stopwatch();
        private Point dragLastCursor;
        private Vector2 dragDirection = Vector2.zero;
        private float dragSpeed;
        private float dragPhase;
        private float dragLastSample;
        private float dragTickSample;
        private float dragLastMove;
        private bool resting;
        public event Action<Point> Tapped;
        public event Action Frame;

        internal StockGoose(GooseEntity goose, Form form, EventHandler stockIdle)
        {
            this.goose = goose;
            this.form = form;
            this.stockIdle = stockIdle;
            canvas = form.Controls[0];
            honkPath = System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,
                @"Assets\Sound\NotEmbedded\Honk1.mp3");
            classroomWalk = API.TaskDatabase.getTaskIndexByID(ClassroomWalk.Id);
            var wanderData = Assembly.GetEntryAssembly()
                .GetType("GooseDesktop.Refactor.GooseTasks.Tasks.Wander+WanderTaskData", true);
            wanderPause = new StockWanderPause(API.TaskDatabase.getTaskIndexByID("Wander"), wanderData);
            stockTick = goose.tick;
            goose.tick = Tick;
            draw = goose.render;
            blink = new GooseBlink(delegate
            {
                if (allowClicks || !shown) return;
                var head = goose.rig.neckHeadPoint;
                canvas.Invalidate(new Rectangle((int)head.x - 20, (int)head.y - 30, 40, 46));
            });
            goose.render = (entity, graphics) =>
            {
                if (!shown) return;
                draw(entity, graphics);
                DrawFace(entity, graphics, blink.Current);
            };
            // Capture the press on the goose so a moving body can still be clicked or dragged.
            canvas.MouseDown += Click;
            canvas.MouseMove += Drag;
            canvas.MouseUp += Release;
            canvas.MouseCaptureChanged += CaptureChanged;
            dragTimer.Tick += DragTick;
            desktopWindow = new DesktopWindow();
            form.ShowInTaskbar = false;
            form.Text = "EveTech · Desktop Goose";
            Native.SetGooseWindowStyle(form.Handle, true);
            desktopWindow.AssignHandle(form.Handle);
            InjectionPoints.PostUpdateRigEvent += RenderFrame;
        }

        private Point ScreenPoint(Vector2 value)
        {
            return new Point(origin.X + (int)Math.Round(value.x), origin.Y + (int)Math.Round(value.y));
        }

        private Vector2 LocalPoint(Point value) { return new Vector2(value.X - origin.X, value.Y - origin.Y); }
        public Point Position { get { return ScreenPoint(goose.position); } }
        public Point Beak { get { return ScreenPoint(goose.rig.head2EndPoint); } }
        public bool Visible { get { return shown; } }

        public void TargetScreen(Rectangle area)
        {
            if (form.Bounds == area) return;
            // Preserve the goose's position on the desktop when moving the native canvas.
            Point last = Position;
            origin = area.Location;
            form.Bounds = area;
            Relocate(last);
        }

        public void ResetPosition(Point point, bool facesRight)
        {
            goose.direction = facesRight ? 0 : 180;
            Relocate(point);
        }

        public void Relocate(Point point)
        {
            goose.position = LocalPoint(point);
            goose.velocity = Vector2.zero;
            // Clear a step that was in progress before moving between monitors or starting a preview.
            goose.rig.feets = new ProceduralFeets();
            wanderPause.Interrupt();
            WanderStop.Stand(goose.rig.feets, goose.position, goose.direction);
            goose.updateRig(goose.rig, goose.position, goose.direction);
        }

        public bool Move(Point target)
        {
            if (goose.currentTask != classroomWalk)
                API.Goose.setCurrentTaskByID(goose, ClassroomWalk.Id, false);
            goose.targetPos = LocalPoint(target);
            goose.currentAcceleration = goose.parameters.AccelerationNormal;
            if (!API.Goose.isGooseAtTarget(goose, 7)) return false;
            goose.velocity = Vector2.zero;
            goose.currentAcceleration = 0;
            return true;
        }

        public void Wander()
        {
            goose.targetPos = goose.position;
            API.Goose.setTaskRoaming(goose);
        }
        public string ConfigureWander(HostMessage value) { return wanderPause.Configure(value); }
        public void Show() { shown = true; blink.Start(); }
        public void Hide()
        {
            shown = false;
            blink.Stop();
            pressed = false;
            dragging = false;
            resting = false;
            dragTimer.Stop();
            dragSpeed = 0f;
            canvas.Capture = false;
            goose.velocity = Vector2.zero;
            SetClickThrough(true);
        }

        public void AllowClicks(bool value)
        {
            if (allowClicks == value) return;
            allowClicks = value;
            desktopWindow.ChatOpen = !value;
            if (!value)
            {
                // Finish the stop in a standing pose instead of freezing the
                // stock foot solver halfway through a step.
                SettleToStand();
                // The stock idle handler raises the full-screen canvas on every pass.
                Application.Idle -= stockIdle;
                // Exclude the time spent chatting from stock task and footstep timers.
                Time.timeStopwatch.Stop();
                SetClickThrough(true);
            }
            // WS_EX_TRANSPARENT controls hit testing, but a disabled overlay also
            // cannot become the foreground window while the user edits the chat.
            form.Enabled = value;
            if (value)
            {
                resting = false;
                Time.timeStopwatch.Start();
                Application.Idle += stockIdle;
            }
        }

        private void RenderFrame(GooseEntity entity)
        {
            if (!allowClicks) return;
            if (!dragging && Frame != null) Frame();
            Point center = ScreenPoint(entity.rig.bodyCenter);
            Point beak = Beak;
            var body = Rectangle.FromLTRB(Math.Min(center.X, beak.X) - 19, Math.Min(center.Y, beak.Y) - 12,
                Math.Max(center.X, beak.X) + 19, Position.Y + 7);
            SetClickThrough(!shown || (!pressed && !body.Contains(Cursor.Position)));
        }

        private void Tick(GooseEntity entity)
        {
            // Windows can still repaint the canvas while the chat owns input.
            if (!allowClicks) return;
            if (resting || (pressed && dragging)) return;
            if (shown) wanderPause.Tick(entity, stockTick);
            else stockTick(entity);
        }

        private void SetClickThrough(bool value)
        {
            if (value != clickThrough)
            {
                clickThrough = value;
                Native.SetGooseWindowStyle(form.Handle, value);
            }
        }

        private void SettleToStand()
        {
            dragTimer.Stop();
            pressed = false;
            dragging = false;
            canvas.Capture = false;
            dragSpeed = 0f;
            dragDirection = Vector2.zero;
            goose.velocity = Vector2.zero;
            goose.targetPos = goose.position;
            wanderPause.Interrupt();
            WanderStop.Stand(goose.rig.feets, goose.position, goose.direction);
            goose.updateRig(goose.rig, goose.position, goose.direction);
            if (shown)
            {
                canvas.Invalidate();
                canvas.Update();
            }
        }

        private void UpdateDragFeet(float dt)
        {
            float now = (float)dragClock.Elapsed.TotalSeconds;
            if (now - dragLastMove > 0.18f) dragSpeed = 0f;
            ProceduralFeets feet = goose.rig.feets;
            if (dragSpeed > 30f && (dragDirection.x != 0f || dragDirection.y != 0f))
            {
                float rate = 8f + Math.Min(14f, dragSpeed / 90f);
                dragPhase += dt * rate;
                float amplitude = 8f + Math.Min(22f, dragSpeed * 0.03f);
                float wave = (float)Math.Sin(dragPhase);
                float px = -dragDirection.y;
                float py = dragDirection.x;
                float left = amplitude * (0.55f + 0.45f * wave);
                float right = amplitude * (0.55f - 0.45f * wave);
                feet.lFootPos = goose.position + new Vector2(
                    dragDirection.x * left + px * 4f, dragDirection.y * left + py * 4f);
                feet.rFootPos = goose.position + new Vector2(
                    dragDirection.x * right - px * 4f, dragDirection.y * right - py * 4f);
            }
            else
            {
                WanderStop.Stand(feet, goose.position, goose.direction);
            }
            goose.velocity = Vector2.zero;
            goose.updateRig(goose.rig, goose.position, goose.direction);
            canvas.Invalidate();
        }

        private void DragTick(object sender, EventArgs e)
        {
            if (!dragging)
            {
                dragTimer.Stop();
                return;
            }
            float now = (float)dragClock.Elapsed.TotalSeconds;
            float dt = Math.Max(0.01f, Math.Min(0.1f, now - dragTickSample));
            dragTickSample = now;
            UpdateDragFeet(dt);
            if (dragSpeed <= 30f && now - dragLastMove > 0.25f) dragTimer.Stop();
        }

        private void Click(object sender, MouseEventArgs e)
        {
            if (!allowClicks || !shown || clickThrough) return;
            if (e.Button == MouseButtons.Right)
            {
                if (resting)
                {
                    resting = false;
                    Wander();
                }
                else
                {
                    resting = true;
                    SettleToStand();
                }
                return;
            }
            if (e.Button != MouseButtons.Left) return;
            pressed = true;
            dragging = false;
            pressCursor = Cursor.Position;
            pressPosition = Position;
            canvas.Capture = true;
        }

        private void Drag(object sender, MouseEventArgs e)
        {
            if (!pressed) return;
            Point cursor = Cursor.Position;
            int dx = cursor.X - pressCursor.X;
            int dy = cursor.Y - pressCursor.Y;
            if (!dragging && Math.Abs(dx) < SystemInformation.DragSize.Width / 2 &&
                Math.Abs(dy) < SystemInformation.DragSize.Height / 2) return;
            if (!dragging)
            {
                dragging = true;
                resting = false;
                dragPhase = 0f;
                dragSpeed = 0f;
                dragDirection = Vector2.zero;
                dragClock.Restart();
                dragLastSample = 0f;
                dragTickSample = 0f;
                dragLastMove = 0f;
                dragLastCursor = cursor;
                dragTimer.Start();
            }
            Rectangle area = form.Bounds;
            Point next = new Point(
                Math.Max(area.Left + 35, Math.Min(area.Right - 35, pressPosition.X + dx)),
                Math.Max(area.Top + 50, Math.Min(area.Bottom - 10, pressPosition.Y + dy)));
            float now = (float)dragClock.Elapsed.TotalSeconds;
            float elapsed = now - dragLastSample;
            if (elapsed > 0.002f &&
                (cursor.X != dragLastCursor.X || cursor.Y != dragLastCursor.Y))
            {
                float vx = (cursor.X - dragLastCursor.X) / elapsed;
                float vy = (cursor.Y - dragLastCursor.Y) / elapsed;
                float speed = (float)Math.Sqrt(vx * vx + vy * vy);
                if (speed > 1f)
                {
                    dragSpeed = Math.Min(2400f, speed);
                    dragDirection = new Vector2(-vx / speed, -vy / speed);
                    dragLastMove = now;
                }
                dragLastSample = now;
                dragLastCursor = cursor;
            }
            goose.position = LocalPoint(next);
            goose.velocity = Vector2.zero;
            if (!dragTimer.Enabled)
            {
                dragTickSample = now;
                dragTimer.Start();
            }
            canvas.Invalidate();
        }

        private void Release(object sender, MouseEventArgs e)
        {
            if (!pressed || e.Button != MouseButtons.Left) return;
            bool wasDragging = dragging;
            pressed = false;
            canvas.Capture = false;
            dragging = false;
            if (wasDragging)
            {
                SettleToStand();
                return;
            }
            Point beak = Beak;
            form.BeginInvoke(new MethodInvoker(delegate
            {
                if (allowClicks && shown && Tapped != null) Tapped(beak);
            }));
        }

        private void CaptureChanged(object sender, EventArgs e)
        {
            if (!canvas.Capture)
            {
                if (dragging) SettleToStand();
                pressed = false;
                dragging = false;
            }
        }

        private static void DrawFace(GooseEntity entity, Graphics graphics, GooseBlink.Pose pose)
        {
            GooseBlink.Draw(entity, graphics, pose);
            var head = entity.rig.neckHeadPoint;
            SantaHat.Draw(graphics, head.x, head.y);
        }

        public void DrawNestPose(Graphics graphics, bool hideFeet, GooseBlink.Pose pose)
        {
            var saved = graphics.Save();
            graphics.TranslateTransform(origin.X, origin.Y);
            var left = goose.rig.feets.lFootPos;
            var right = goose.rig.feets.rFootPos;
            var groundShadow = goose.renderData.shadowBrush;
            using (var pixel = new Bitmap(1, 1))
            using (var transparent = new TextureBrush(pixel))
            {
                try
                {
                    goose.renderData.shadowBrush = transparent;
                    if (hideFeet)
                    {
                        var offscreen = new Vector2(-100000, -100000);
                        goose.rig.feets.lFootPos = offscreen;
                        goose.rig.feets.rFootPos = offscreen;
                    }
                    draw(goose, graphics);
                    DrawFace(goose, graphics, pose);
                }
                finally
                {
                    goose.renderData.shadowBrush = groundShadow;
                    goose.rig.feets.lFootPos = left;
                    goose.rig.feets.rFootPos = right;
                    graphics.Restore(saved);
                }
            }
        }

        public void BringNotepad(string answer, Rectangle work)
        {
            CloseNotepad();
            API.Goose.setCurrentTaskByID(goose, "CollectNotepad", false);
            notepad = new NotepadDelivery(goose.currentTaskData, answer, work, origin, form.Handle);
        }

        public bool IsBringingNotepad
        {
            get { return notepad != null && ReferenceEquals(goose.currentTaskData, notepad.Task); }
        }

        public void FinishNotepad()
        {
            if (notepad != null && notepad.Release()) Honk();
        }

        public void CloseNotepad()
        {
            if (notepad == null) return;
            if (IsBringingNotepad) Wander();
            notepad.Close();
            notepad = null;
        }

        private void Honk()
        {
            if (!audioOpen)
            {
                audioOpen = Native.mciSendString("open \"" + honkPath + "\" type mpegvideo alias evetechDelivery",
                    null, 0, IntPtr.Zero) == 0;
                if (audioOpen) Native.mciSendString("setaudio evetechDelivery volume to 240", null, 0, IntPtr.Zero);
            }
            if (audioOpen)
            {
                Native.mciSendString("seek evetechDelivery to start", null, 0, IntPtr.Zero);
                Native.mciSendString("play evetechDelivery", null, 0, IntPtr.Zero);
            }
        }

        public void Dispose()
        {
            AllowClicks(true);
            CloseNotepad();
            dragTimer.Stop();
            dragTimer.Tick -= DragTick;
            dragTimer.Dispose();
            blink.Dispose();
            goose.render = draw;
            goose.tick = stockTick;
            InjectionPoints.PostUpdateRigEvent -= RenderFrame;
            canvas.MouseDown -= Click;
            canvas.MouseMove -= Drag;
            canvas.MouseUp -= Release;
            canvas.MouseCaptureChanged -= CaptureChanged;
            desktopWindow.ReleaseHandle();
            if (audioOpen) Native.mciSendString("close evetechDelivery", null, 0, IntPtr.Zero);
        }

        private sealed class DesktopWindow : NativeWindow
        {
            internal bool ChatOpen;

            protected override void WndProc(ref Message message)
            {
                if (message.Msg == 0x0021) // WM_MOUSEACTIVATE
                {
                    message.Result = new IntPtr(3); // MA_NOACTIVATE
                    return;
                }
                if (ChatOpen && message.Msg == Native.WindowPositionChanging && message.LParam != IntPtr.Zero)
                    Native.KeepWindowBehindChat(message.LParam);
                base.WndProc(ref message);
            }
        }
    }

    internal sealed class StockWanderPause
    {
        private readonly int task;
        private readonly FieldInfo pauseStartTime;
        private readonly FieldInfo pauseDuration;
        private readonly FieldInfo wanderStartTime;
        private readonly FieldInfo wanderDuration;
        private GooseTaskData currentPause;
        private float currentPauseStart;
        private Vector2 arrivalVelocity;
        private float brakingTime;
        private float activeFalloff;
        private bool settlingFeet;
        private readonly WanderStop stop = new WanderStop();
        private bool stockStop;
        private float maxBrakingTime = 1.5f;
        private float falloff = 1.45f;
        private float restMin = 4f;
        private float restMax = 7f;

        internal StockWanderPause(int task, Type dataType)
        {
            this.task = task;
            pauseStartTime = dataType.GetField("pauseStartTime");
            pauseDuration = dataType.GetField("pauseDuration");
            wanderStartTime = dataType.GetField("wanderingStartTime");
            wanderDuration = dataType.GetField("wanderingDuration");
        }

        internal string Configure(HostMessage value)
        {
            stockStop = value.GooseStockStop;
            maxBrakingTime = Math.Max(600, Math.Min(2600, value.GooseBrakeMs ?? 1500)) / 1000f;
            falloff = Math.Max(110, Math.Min(260, value.GooseBrakeFalloff ?? 145)) / 100f;
            restMin = Math.Max(1000, Math.Min(15000, value.GooseRestMinMs ?? 4000)) / 1000f;
            restMax = Math.Max(restMin, Math.Min(20f, (value.GooseRestMaxMs ?? 7000) / 1000f));
            return stockStop ? "Mod 已连接 · 原版停步 · 驻足 1–2 秒" :
                String.Format("Mod 已连接 · EveTech 停步 · 全速减速 {0:0.##} 秒 · 驻足 {1:0.##}–{2:0.##} 秒",
                              maxBrakingTime, restMin, restMax);
        }

        internal void Interrupt()
        {
            brakingTime = 0f;
            settlingFeet = false;
            stop.Reset();
        }

        internal void Tick(GooseEntity entity, GooseEntity.TickFunction stockTick)
        {
            if (stockStop)
            {
                currentPause = null;
                stockTick(entity);
                return;
            }
            var data = entity.currentTask == task ? entity.currentTaskData : null;
            float start = data == null ? -1f : (float)pauseStartTime.GetValue(data);
            if (start <= 0f)
            {
                currentPause = null;
                stockTick(entity);
                return;
            }

            if (!ReferenceEquals(currentPause, data) || currentPauseStart != start)
            {
                currentPause = data;
                currentPauseStart = start;
                arrivalVelocity = entity.velocity;
                float speed = Vector2.Magnitude(arrivalVelocity);
                float speedRatio = Math.Min(1f, speed / Math.Max(1f, entity.currentSpeed));
                brakingTime = speed > 0f ? maxBrakingTime * (2f + speedRatio) / 3f : 0f;
                activeFalloff = falloff;
                stop.Reset();
                settlingFeet = true;
                float duration = (float)pauseDuration.GetValue(data);
                if (duration >= 1f && duration <= 2f)
                    pauseDuration.SetValue(data, restMin + (restMax - restMin) * (duration - 1f));
                KeepWanderUntil(data, start + (float)pauseDuration.GetValue(data));
            }

            if (brakingTime > 0f)
            {
                float elapsed = (Time.time - start) / brakingTime;
                if (elapsed < 1f)
                {
                    entity.velocity = arrivalVelocity * WanderStop.SpeedRatio(elapsed, activeFalloff);
                    KeepWanderUntil(data, Time.time);
                    BrakeWithStockSteps(entity, stockTick, data, start);
                    return;
                }
                brakingTime = 0f;
            }

            if (settlingFeet)
            {
                currentPauseStart = Time.time;
                pauseStartTime.SetValue(data, currentPauseStart);
                KeepWanderUntil(data, currentPauseStart + (float)pauseDuration.GetValue(data));
            }

            // The paused stock tick must not steer toward the old waypoint. At the end
            // of the pause it picks a new waypoint and resumes movement itself.
            entity.targetPos = entity.position;
            entity.velocity = Vector2.zero;
            stockTick(entity);
            if (settlingFeet)
            {
                settlingFeet = !stop.Finish(entity.rig.feets, entity.position, entity.direction, Time.time);
            }
        }

        private void KeepWanderUntil(GooseTaskData data, float end)
        {
            // The stock task checks its own expiry before it checks the current pause.
            float untilPauseEnds = end + 0.12f - (float)wanderStartTime.GetValue(data);
            if ((float)wanderDuration.GetValue(data) < untilPauseEnds)
                wanderDuration.SetValue(data, untilPauseEnds);
        }

        private void BrakeWithStockSteps(GooseEntity entity, GooseEntity.TickFunction stockTick,
            GooseTaskData data, float start)
        {
            // The temporary waypoint is beyond Wander's arrival radius and directly ahead.
            // The stock tick moves the original feet without turning toward the old waypoint.
            entity.targetPos = entity.position + Vector2.GetFromAngleDegrees(entity.direction) * 32f;
            float acceleration = entity.currentAcceleration;
            entity.currentAcceleration = 0f;
            pauseStartTime.SetValue(data, -1f);
            try { stockTick(entity); }
            finally
            {
                pauseStartTime.SetValue(data, start);
                if (ReferenceEquals(data, entity.currentTaskData)) entity.currentAcceleration = acceleration;
            }
        }
    }
}
