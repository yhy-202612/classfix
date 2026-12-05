using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using ClassroomGoose;
using GooseShared;
using SamEngine;

internal static class WanderAngleSmoke
{
    private static GooseTaskInfo wander;
    private static Type wanderData;
    private static GooseEntity.TickFunction stockTick;

    [STAThread]
    private static void Main(string[] paths)
    {
        var stock = Assembly.LoadFrom(Path.Combine(paths[0], "GooseDesktop.exe"));
        var config = stock.GetType("GooseDesktop.GooseConfig", true);
        var configType = config.GetNestedType("ConfigSettings");
        var settings = Activator.CreateInstance(configType);
        configType.GetField("SilenceSounds").SetValue(settings, true);
        config.GetField("settings").SetValue(null, settings);
        var wanderType = stock.GetType("GooseDesktop.Refactor.GooseTasks.Tasks.Wander", true);
        wander = (GooseTaskInfo)Activator.CreateInstance(wanderType);
        wanderData = wanderType.GetNestedType("WanderTaskData");
        var database = stock.GetType("GooseDesktop.Refactor.GooseTasks.GooseTaskDatabase", true);
        database.GetMethod("RegisterTask").Invoke(null, new object[] { wander });
        database.GetMethod("LockDatabase").Invoke(null, null);
        var motion = stock.GetType("GooseDesktop.Refactor.GooseFunctions", true);
        stockTick = (GooseEntity.TickFunction)Delegate.CreateDelegate(typeof(GooseEntity.TickFunction),
            motion.GetMethod("TickGoose"));
        using (var canvas = new Form { Width = 1024, Height = 720 })
        {
            stock.GetType("GooseDesktop.Program", true).GetField("mainForm").SetValue(null, canvas);
            var fix = new StockWanderPause(0, wanderData);
            CheckPause(220, 270, 70, fix);
            CheckPause(620, 270, -165, fix);
            float slowStop = CheckBraking(220, 270, 25, 30, 60, false, fix);
            float fastStop = CheckBraking(620, 270, -165, 80, 60, true, fix);
            if (fastStop <= slowStop + 0.1f)
                throw new InvalidOperationException("The braking time did not respond to the arrival speed");
            CheckBraking(620, 270, -165, 80, 120, true, fix);
            CheckFullscreenWindows();
        }
    }

    private static GooseEntity CreateGoose(float x, float y, float angle)
    {
        var goose = new GooseEntity(stockTick, null, null) { parameters = new GooseEntity.ParametersTable() };
        goose.position = new Vector2(x, y);
        goose.targetPos = new Vector2(x + 13.17f, y + 7.51f);
        goose.direction = angle;
        goose.rig.feets = new ProceduralFeets { lFootPos = goose.position, rFootPos = goose.position };
        Time.time = 1f;
        goose.currentTask = 0;
        goose.currentTaskData = wander.GetNewTaskData(goose);
        wanderData.GetField("pauseStartTime").SetValue(goose.currentTaskData, 1f);
        wanderData.GetField("pauseDuration").SetValue(goose.currentTaskData, 6f);
        wanderData.GetField("wanderingDuration").SetValue(goose.currentTaskData, 40f);
        return goose;
    }

    private static void CheckPause(float x, float y, float angle, StockWanderPause fix)
    {
        var original = CreateGoose(x, y, angle);
        var patched = CreateGoose(x, y, angle);
        float worstOriginalStep = 0, worstFixedStep = 0, fixedDrift = 0;
        for (int frame = 1; frame < 720; frame++)
        {
            Time.time = 1f + frame / 120f;
            float originalAngle = original.direction, fixedAngle = patched.direction;
            stockTick(original);
            fix.Tick(patched, stockTick);
            if (frame > 360)
                worstOriginalStep = Math.Max(worstOriginalStep, AngleBetween(original.direction, originalAngle));
            worstFixedStep = Math.Max(worstFixedStep, AngleBetween(patched.direction, fixedAngle));
            fixedDrift = Math.Max(fixedDrift, AngleBetween(patched.direction, angle));
        }
        if (worstOriginalStep < 3 || worstFixedStep > 0.02f || fixedDrift > 0.06f ||
            Vector2.Distance(patched.position, new Vector2(x, y)) > 0.001f)
            throw new InvalidOperationException(String.Format("Angles, unpatched step {0}, fixed step {1}, fixed drift {2}",
                worstOriginalStep, worstFixedStep, fixedDrift));
        Time.time = 7.01f;
        fix.Tick(patched, stockTick);
        if ((float)wanderData.GetField("pauseStartTime").GetValue(patched.currentTaskData) > 0f ||
            Vector2.Distance(patched.targetPos, patched.position) < 10f ||
            Vector2.Distance(patched.position, new Vector2(x, y)) < 0.01f)
            throw new InvalidOperationException("Stock movement did not resume after the pause");
        Console.WriteLine("Stock pause: original angle jumped {0:F2} degrees per frame; fixed maximum {1:F3}. Walk resumed.",
            worstOriginalStep, worstFixedStep);
    }

    private static float AngleBetween(float a, float b)
    {
        return Math.Abs((a - b + 540f) % 360f - 180f);
    }

    private static float CheckBraking(float x, float y, float angle, float arrivalSpeed, int fps,
        bool expectExtraStep, StockWanderPause fix)
    {
        var goose = CreateGoose(x, y, angle);
        var start = goose.position;
        var feet = goose.rig.feets;
        feet.rFootPos = start + Vector2.GetFromAngleDegrees(angle + 90f) * feet.feetDistanceApart;
        goose.velocity = Vector2.GetFromAngleDegrees(angle) * arrivalSpeed;
        wanderData.GetField("pauseDuration").SetValue(goose.currentTaskData, 1.5f);
        wanderData.GetField("wanderingDuration").SetValue(goose.currentTaskData, 0.1f);
        float previousSpeed = arrivalSpeed;
        float previousDeceleration = float.MaxValue;
        float stoppedAt = 0f;
        bool extraStep = false;
        for (int frame = 1; frame <= 2 * fps; frame++)
        {
            Time.time = 1f + frame / (float)fps;
            fix.Tick(goose, stockTick);
            extraStep |= feet.lFootMoveTimeStart > 0f || feet.rFootMoveTimeStart > 0f;
            float speed = Vector2.Magnitude(goose.velocity);
            if (speed > previousSpeed + 0.01f || AngleBetween(goose.direction, angle) > 0.06f)
                throw new InvalidOperationException("The goose accelerated or turned while braking");
            if (frame == 1 && speed < arrivalSpeed * 0.9f)
                throw new InvalidOperationException("The goose stopped abruptly");
            float deceleration = (previousSpeed - speed) * fps;
            if (deceleration > previousDeceleration + 0.02f)
                throw new InvalidOperationException("The deceleration increased during braking");
            previousSpeed = speed;
            previousDeceleration = deceleration;
            float pauseStart = (float)wanderData.GetField("pauseStartTime").GetValue(goose.currentTaskData);
            if (pauseStart > 1f && speed <= 0.001f) { stoppedAt = pauseStart; break; }
        }
        if (stoppedAt < 2f || stoppedAt > 2.5f + 1f / fps)
            throw new InvalidOperationException("The goose did not brake within 1–1.5s");
        if (previousDeceleration > 0.1f)
            throw new InvalidOperationException("Braking did not ease to zero");
        if (extraStep != expectExtraStep)
            throw new InvalidOperationException("Unexpected stock footstep at " + arrivalSpeed + "px/s");
        var restingPosition = goose.position;
        for (int frame = 1; frame < 5.5f * fps; frame++)
        {
            Time.time = stoppedAt + frame / (float)fps;
            fix.Tick(goose, stockTick);
            if (AngleBetween(goose.direction, angle) > 0.06f ||
                Vector2.Distance(restingPosition, goose.position) > 0.001f)
                throw new InvalidOperationException("The goose moved or turned after standing still");
        }
        bool resumed = false;
        for (int frame = 0; frame < 12; frame++)
        {
            Time.time = stoppedAt + 5.5f + frame / (float)fps;
            fix.Tick(goose, stockTick);
            if (Vector2.Distance(restingPosition, goose.position) < 0.01f) continue;
            resumed = true;
            break;
        }
        float distance = Vector2.Distance(start, restingPosition);
        if (distance < 1 || distance > 40 || !resumed)
            throw new InvalidOperationException(String.Format("Brake fixture: arrival {0}, fps {1}, travel {2:F2}, resumed {3}",
                arrivalSpeed, fps, distance, resumed));
        Console.WriteLine("Stock Goose traveled {0:F1}px while braking from {1:F0}px/s at {2} fps for {3:F2}s. Extra step: {4}. Rested for 5.5s.",
            distance, arrivalSpeed, fps, stoppedAt - 1f, extraStep);
        return stoppedAt - 1f;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct WindowClass
    {
        internal uint Style;
        internal IntPtr Procedure;
        internal int ClassExtra, WindowExtra;
        internal IntPtr Instance, Icon, Cursor, Background;
        internal string Menu, Name;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern ushort RegisterClass(ref WindowClass windowClass);

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateWindowEx(uint exStyle, string windowClass, string title, uint style,
        int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr data);

    [DllImport("user32.dll")]
    private static extern bool DestroyWindow(IntPtr window);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr GetModuleHandle(string name);

    [DllImport("kernel32.dll", CharSet = CharSet.Ansi, ExactSpelling = true)]
    private static extern IntPtr GetProcAddress(IntPtr module, string name);

    private static void CheckFullscreenWindows()
    {
        var thumbnail = new WindowClass {
            Name = "TaskListThumbnailWnd", Instance = GetModuleHandle(null),
            Procedure = GetProcAddress(GetModuleHandle("user32.dll"), "DefWindowProcW")
        };
        if (RegisterClass(ref thumbnail) == 0) throw new System.ComponentModel.Win32Exception();
        var screen = Screen.PrimaryScreen.Bounds;
        IntPtr preview = CreateWindowEx(0, thumbnail.Name, "QA taskbar thumbnail", 0x90000000,
            screen.X, screen.Y, screen.Width, screen.Height, IntPtr.Zero, IntPtr.Zero, thumbnail.Instance, IntPtr.Zero);
        if (preview == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
        try
        {
            using (var player = new Form { FormBorderStyle = FormBorderStyle.None, StartPosition = FormStartPosition.Manual, Bounds = screen })
            {
                player.Show();
                if (!Native.Visible(preview) || Native.IsFullScreenWindow(preview, -1, IntPtr.Zero) ||
                    !Native.IsFullScreenWindow(player.Handle, -1, IntPtr.Zero))
                    throw new InvalidOperationException("Taskbar preview or genuine fullscreen was misclassified");
            }
        }
        finally { DestroyWindow(preview); }
        Console.WriteLine("Full-monitor taskbar thumbnail was ignored; full-monitor player was recognized.");
    }
}
