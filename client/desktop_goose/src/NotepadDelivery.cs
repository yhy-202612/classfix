using System;
using System.Drawing;
using System.Reflection;
using System.Windows.Forms;
using GooseShared;
using SamEngine;

namespace ClassroomGoose
{
    internal sealed class NotepadDelivery
    {
        private readonly Form window;
        private readonly FieldInfo stage;
        private readonly Rectangle work;
        private DragLayer dragLayer;
        private volatile bool closed;
        private volatile bool closing;
        private bool released;

        internal GooseTaskData Task { get; private set; }

        private static FieldInfo Require(Type type, string name)
        {
            FieldInfo found = type.GetField(name)
                ?? type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if (found == null)
                throw new InvalidOperationException("原版桌鹅缺少字段 " + name + "，无法投递回答。");
            return found;
        }

        internal NotepadDelivery(GooseTaskData task, string answer, Rectangle work, Point origin, IntPtr gooseWindow)
        {
            Task = task;
            this.work = work;
            // CollectNotepad creates and moves this form in the hash-verified v0.31 host.
            // 这些字段是原版私有实现，取不到时给出可读的错误，而不是 NullReferenceException。
            Type type = task.GetType();
            FieldInfo mainForm = Require(type, "mainForm");
            FieldInfo stageField = Require(type, "stage");
            FieldInfo directionField = Require(type, "screenDirection");
            FieldInfo offsetField = Require(type, "windowOffsetToBeak");
            window = mainForm.GetValue(task) as Form;
            if (window == null || window.Controls.Count == 0 || !(window.Controls[0] is TextBox))
            {
                throw new InvalidOperationException("原版桌鹅的便签窗口结构与预期不同，无法投递回答。");
            }
            stage = stageField;
            var direction = (ScreenDirection)directionField.GetValue(task);

            window.Text = "Goose \"Not-epad\" · Answer";
            window.ShowInTaskbar = false;
            // The original task centers its destination using margins based on the window width.
            window.Size = new Size(Math.Min(420, (work.Width - 110) / 2), Math.Min(300, work.Height - 100));
            var text = (TextBox)window.Controls[0];
            text.Text = answer.Replace("\r\n", "\n").Replace("\r", "\n").Replace("\n", "\r\n");
            text.ReadOnly = true;
            text.ScrollBars = ScrollBars.Vertical;
            text.Dock = DockStyle.Fill;
            text.Select(0, 0);

            bool fromRight = direction == ScreenDirection.Right;
            offsetField.SetValue(task, new Vector2(
                (fromRight ? 0 : window.Width) - origin.X, window.Height / 2 - origin.Y));
            window.StartPosition = FormStartPosition.Manual;
            window.Location = new Point(fromRight ? work.Right + 50 : work.Left - window.Width - 50, work.Top);
            ClipToDisplay();
            window.Load += delegate
            {
                Native.SetWindowActivation(window.Handle, false);
                if (closing)
                    window.BeginInvoke(new MethodInvoker(window.Close));
                else
                    dragLayer = new DragLayer(window.Handle, gooseWindow);
            };
            window.LocationChanged += delegate { if (!released) ClipToDisplay(); };
            window.FormClosed += delegate { closed = true; };
        }

        private void ClipToDisplay()
        {
            Rectangle clip = Rectangle.Intersect(window.Bounds, work);
            clip.Offset(-window.Left, -window.Top);
            window.Region = new Region(clip);
        }

        private bool Dispatch(MethodInvoker action)
        {
            // The stock task runs the note's dialog on its own WinForms thread.
            if (closed || !window.IsHandleCreated) return false;
            try
            {
                window.BeginInvoke(action);
                return true;
            }
            catch (InvalidOperationException) { return false; }
        }

        internal bool Release()
        {
            return Dispatch(delegate
            {
                released = true;
                if (dragLayer != null) dragLayer.ReleaseHandle();
                window.Region = null;
                Native.SetWindowActivation(window.Handle, true);
            });
        }

        internal void Close()
        {
            closing = true;
            if (Dispatch(new MethodInvoker(window.Close))) return;
            // A dialog thread may have just started, with no handle to post to yet.
            if (closed || stage.GetValue(Task).ToString() != "DraggingWindowBack")
                window.Dispose();
        }

        private sealed class DragLayer : NativeWindow
        {
            private readonly IntPtr gooseWindow;

            internal DragLayer(IntPtr note, IntPtr gooseWindow)
            {
                this.gooseWindow = gooseWindow;
                AssignHandle(note);
                Native.PlaceBehindWithoutFocus(note, gooseWindow);
            }

            protected override void WndProc(ref Message message)
            {
                // The original Not-epad requests TopMost on each move, just like the goose.
                if (message.Msg == Native.WindowPositionChanging)
                    Native.KeepBehind(message.LParam, gooseWindow);
                base.WndProc(ref message);
            }
        }
    }
}
