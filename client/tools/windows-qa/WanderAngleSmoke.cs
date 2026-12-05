using System;
using System.IO;
using System.Reflection;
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
}
