// Run only on an isolated Windows test desktop. Compile with Native.cs and
// GooseInput.cs. Uses actual Win32 mouse dispatch over a second process.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace ClassroomGoose
{
    internal static class GooseInputTest
    {
        [DllImport("user32.dll")]
        private static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);

        [DllImport("user32.dll")]
        private static extern IntPtr WindowFromPoint(Point point);

        [DllImport("user32.dll")]
        private static extern int GetWindowLong(IntPtr window, int index);

        private static readonly Rectangle Area = new Rectangle(120, 120, 360, 240);
        private static readonly Point Body = new Point(220, 220);
        private static readonly Point Empty = new Point(390, 290);
        private static GooseInput input;

        private static void Wait(int ms)
        {
            Stopwatch timer = Stopwatch.StartNew();
            do
            {
                Application.DoEvents();
                if (input != null) input.FollowPress();
                Thread.Sleep(5);
            } while (timer.ElapsedMilliseconds < ms);
        }

        private static void Check(bool result, string name)
        {
            if (!result) throw new Exception("FAIL: " + name);
            Console.WriteLine("PASS: " + name);
        }

        private static void Button(uint flag)
        {
            mouse_event(flag, 0, 0, 0, UIntPtr.Zero);
        }

        private static void Click(Point point, bool right)
        {
            // No intervening paint or hover before the first down.
            Cursor.Position = point;
            Button(right ? 8u : 2u);
            Button(right ? 16u : 4u);
            Wait(220);
            Console.WriteLine("after click {0}: HWND={1}, foreground={2}, cursor={3}",
                point, WindowFromPoint(point), Native.GetForegroundWindow(), Cursor.Position);
        }

        private static void Place(Point center)
        {
            input.Place(center, new Point(center.X + 9, center.Y - 4),
                        new Point(center.X + 16, center.Y - 30), new Point(center.X + 30, center.Y - 31));
        }

        private static void RunTest(EventWaitHandle underneath, IntPtr target)
        {
            using (var overlay = new Form())
            {
                overlay.FormBorderStyle = FormBorderStyle.None;
                overlay.ShowInTaskbar = false;
                overlay.StartPosition = FormStartPosition.Manual;
                overlay.Bounds = Area;
                overlay.AllowTransparency = true;
                overlay.BackColor = overlay.TransparencyKey = Color.Coral;
                overlay.TopMost = true;
                var canvas = new Panel { Dock = DockStyle.Fill, BackColor = Color.Transparent };
                overlay.Controls.Add(canvas);
                var spot = new Rectangle(78, 85, 44, 30);
                canvas.Paint += delegate(object sender, PaintEventArgs e)
                {
                    e.Graphics.FillEllipse(Brushes.White, spot);
                };
                canvas.MouseDown += delegate(object sender, MouseEventArgs e)
                    { Console.WriteLine("canvas down {0}", e.Location); };
                overlay.Show();
                Native.SetGooseWindowStyle(overlay.Handle, true); // original v0.31
                using (input = new GooseInput(overlay))
                {
                    int taps = 0, starts = 0, drops = 0, right = 0;
                    Point delta = Point.Empty;
                    input.Tap += delegate { taps++; };
                    input.StartDrag += delegate { starts++; };
                    input.MoveDrag += delegate(Point p, int x, int y) { delta = new Point(x, y); };
                    input.Drop += delegate { drops++; };
                    input.ToggleRest += delegate { right++; };
                    input.SetMode(true, true);
                    Place(Body);
                    Native.SetForegroundWindow(target);
                    Cursor.Position = Empty;
                    Wait(300);
                    Check(Native.GetForegroundWindow() == target, "another app is foreground");
                    Console.WriteLine("target={0} overlay={1} style={2:X} canvas={3} rect={4} hitBody={5} hitEmpty={6}",
                        target, overlay.Handle, GetWindowLong(overlay.Handle, -20), canvas.Handle, overlay.Bounds,
                        WindowFromPoint(Body), WindowFromPoint(Empty));
                    Click(Empty, false);
                    Check(underneath.WaitOne(500), "empty space before first tap");
                    Click(Body, false);
                    Check(taps == 1 && !underneath.WaitOne(0), "direct tap stays on body");
                    Check(Native.GetForegroundWindow() == target, "no focus theft");
                    Click(Empty, false);
                    bool emptyPass = underneath.WaitOne(500);
                    Console.WriteLine("emptyPass={0} taps={1} pressed={2}", emptyPass, taps, input.Pressed);
                    Check(emptyPass && taps == 1, "empty space passed through");
                    Click(Body, true);
                    Check(right == 1 && !underneath.WaitOne(0), "right-click stays on body");
                    Cursor.Position = Body;
                    Button(2);
                    Wait(100);
                    Check(input.Pressed, "captured initial press");
                    Cursor.Position = Empty;
                    Wait(150);
                    Button(4);
                    Wait(150);
                    Check(starts == 1 && drops == 1 && delta == new Point(170, 70)
                          && taps == 1 && !input.Pressed && !underneath.WaitOne(0),
                          "drag across transparent area releases once without a tap");
                    input.SetMode(true, false);
                    overlay.Enabled = false;
                    Console.WriteLine("target={0} overlay={1} style={2:X} canvas={3} rect={4} hitBody={5} hitEmpty={6}",
                        target, overlay.Handle, GetWindowLong(overlay.Handle, -20), canvas.Handle, overlay.Bounds,
                        WindowFromPoint(Body), WindowFromPoint(Empty));
                    Click(Empty, false);
                    Check(underneath.WaitOne(500), "empty space before first tap");
                    Click(Body, false);
                    Check(taps == 1 && underneath.WaitOne(500), "chat owns input");
                    input.SetMode(true, true);
                    Place(Body);
                    overlay.Enabled = true;
                    Click(Body, false);
                    Check(taps == 2 && !underneath.WaitOne(0), "first tap after chat closes");
                    input.SetMode(false, true);
                    Click(Body, false);
                    Check(taps == 2 && underneath.WaitOne(500), "hidden canvas passes through");
                    input.SetMode(true, true);
                    Place(Body);
                    spot.Offset(170, 70);
                    Place(Empty);
                    canvas.Refresh();
                    Wait(100);
                    Click(Body, false);
                    Check(underneath.WaitOne(500) && taps == 2, "old body position cleared");
                    Click(Empty, false);
                    Check(taps == 3 && !underneath.WaitOne(0), "moved body receives tap");
                }
                input = null;
            }
        }

        [STAThread]
        private static int Main(string[] args)
        {
            Native.SetProcessDPIAware();
            if (args.Length == 2 && args[0] == "--target")
            {
                using (var signal = EventWaitHandle.OpenExisting(args[1]))
                using (var target = new Form { Text = args[1], StartPosition = FormStartPosition.Manual,
                    FormBorderStyle = FormBorderStyle.None, Bounds = Area })
                {
                    target.MouseDown += delegate { signal.Set(); Console.WriteLine("target down"); };
                    Application.Run(target);
                }
                return 0;
            }
            if (args.Length != 1 || args[0] != "--isolated-desktop") return 2;
            string name = "GooseInput-" + Guid.NewGuid().ToString("N");
            Point before = Cursor.Position;
            using (var signal = new EventWaitHandle(false, EventResetMode.AutoReset, name))
            using (var process = Process.Start(Application.ExecutablePath, "--target " + name))
            {
                try
                {
                    IntPtr target = IntPtr.Zero;
                    for (int i = 0; i < 100 && !process.HasExited; i++)
                    {
                        Wait(60);
                        target = Native.FindWindow(null, name);
                        if (target != IntPtr.Zero && Native.IsWindowVisible(target)) break;
                    }
                    Check(target != IntPtr.Zero, "foreground test program started");
                    RunTest(signal, target);
                    return 0;
                }
                catch (Exception error)
                {
                    Console.Error.WriteLine(error);
                    return 1;
                }
                finally
                {
                    Button(4);
                    Cursor.Position = before;
                    if (!process.HasExited) process.CloseMainWindow();
                    if (!process.WaitForExit(1500)) process.Kill();
                }
            }
        }
    }
}
