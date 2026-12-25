using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using Symbol = ClassroomGoose.ChatButton.Symbol;

namespace ClassroomGoose
{
    internal sealed class ChatWindow : Form
    {
        private const int BubbleWidth = 360;
        private const int CompactHeight = 72;
        private const int ComposeHeight = 242;
        private const int AnswerHeight = 381;
        private const int Inset = 24;
        private const int ContentWidth = BubbleWidth - 2 * Inset;
        private readonly TextBox editor;
        private readonly Label status;
        private readonly RichTextBox answer;
        private readonly Label questionTitle;
        private readonly Label answerTitle;
        private readonly Panel editorBox;
        private readonly Panel answerBox;
        private readonly ChatButton send;
        private readonly ChatButton cancel;
        private readonly ChatButton type;
        private readonly ChatButton circle;
        private readonly ScreenshotStrip shots = new ScreenshotStrip();
        private readonly Stopwatch flightClock = new Stopwatch();
        private CaptureFlight flight;
        internal int ShotCount { get { return shots.Count; } }
        private readonly Timer timer = new Timer { Interval = 15 };
        private readonly Stopwatch revealClock = new Stopwatch();
        private readonly Stopwatch sizeClock = new Stopwatch();
        private Point anchor;
        private Rectangle keyboardBounds;
        private int startHeight;
        private int targetHeight;
        private double startReveal;
        private double reveal = 1;
        private int tailY = 35;
        private GraphicsPath outline;
        private Size outlineSize;
        private int outlineTailY;
        private bool tailAtLeft;
        private bool outlineTailAtLeft;
        private bool closing;
        private bool attached;
        private bool typing;
        private bool waiting;
        private string historyNotice = "";
        internal event Action<string> Submitted;
        internal event Action CancellationRequested;
        internal event Action<int> CircleRequested, RemoveRequested;
        internal event Action BubbleHidden;

        internal ChatWindow()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            AutoScaleMode = AutoScaleMode.None;
            Font = new Font("Segoe UI", 10);
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            Text = "EveTech · Ask Goose";
            KeyPreview = true;
            BackColor = GooseStyle.Paper;
            ForeColor = GooseStyle.Ink;
            ClientSize = new Size(BubbleWidth, CompactHeight);

            circle = new ChatButton("Circle Screen", new Rectangle(Inset, 14, 122, 44), Symbol.Frame, dark: true);
            circle.Click += delegate { if (!closing && CircleRequested != null) CircleRequested(-1); };
            shots.Edit += i => { if (!closing && CircleRequested != null) CircleRequested(i); };
            shots.Remove += i =>
            {
                if (closing || RemoveRequested == null) return;
                shots.Enabled = send.Enabled = false;
                RemoveRequested(i);
            };
            type = new ChatButton("Type Question", new Rectangle(154, 14, 132, 44), Symbol.Message, primary: true);
            type.Click += delegate
            {
                if (closing) return;
                typing = true;
                UpdateContent(true);
                FocusEditor();
            };
            var close = new ChatButton("Close", new Rectangle(294, 14, 42, 44), Symbol.Close);
            close.Click += delegate { Dismiss(true); };

            questionTitle = new Label { Text = "Question", Bounds = new Rectangle(Inset, 76, ContentWidth, 21) };
            editorBox = new Panel { Bounds = new Rectangle(Inset, 103, ContentWidth, 76), BackColor = GooseStyle.Field };
            editor = new TextBox
            {
                Multiline = true, AcceptsReturn = true, ScrollBars = ScrollBars.Vertical,
                MaxLength = GooseConversation.QuestionLimit, Bounds = new Rectangle(10, 9, ContentWidth - 20, 58),
                AccessibleName = "Question", ForeColor = GooseStyle.Ink, BackColor = GooseStyle.Field,
                BorderStyle = BorderStyle.None
            };
            editorBox.Controls.Add(editor);
            editor.Enter += delegate { editorBox.Invalidate(); };
            editor.Leave += delegate { editorBox.Invalidate(); };
            editorBox.Paint += (sender, e) => PaintField(e.Graphics, editorBox, editor.Focused);

            status = new Label { Bounds = new Rectangle(Inset, 190, 198, 45), ForeColor = GooseStyle.Muted, AutoEllipsis = true };
            send = new ChatButton("Send", new Rectangle(242, 188, 94, 42), primary: true);
            send.Click += delegate { Submit(); };
            cancel = new ChatButton("Cancel", send.Bounds);
            cancel.Click += delegate { if (CancellationRequested != null) CancellationRequested(); };
            answerTitle = new Label { Text = "Latest answer", Bounds = new Rectangle(Inset, 249, ContentWidth, 22) };
            answerBox = new Panel { Bounds = new Rectangle(Inset, 276, ContentWidth, 91), BackColor = GooseStyle.Field };
            answer = new RichTextBox
            {
                ReadOnly = true, DetectUrls = false, WordWrap = true, ScrollBars = RichTextBoxScrollBars.Vertical,
                AccessibleName = "Latest answer", Bounds = new Rectangle(10, 9, ContentWidth - 20, 73),
                BackColor = GooseStyle.Field, ForeColor = GooseStyle.Ink, BorderStyle = BorderStyle.None
            };
            answerBox.Controls.Add(answer);
            answerBox.Paint += (sender, e) => PaintField(e.Graphics, answerBox, false);
            Controls.AddRange(new Control[] { circle, type, close, shots, questionTitle, editorBox, status, send, cancel, answerTitle, answerBox });
            UpdateContent(false);
            timer.Tick += delegate { Animate(); };
        }

        private static void PaintField(Graphics graphics, Panel panel, bool focused)
        {
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (var path = GooseStyle.Rounded(new RectangleF(0.5f, 0.5f, panel.Width - 1, panel.Height - 1), 9))
            using (var pen = new Pen(focused ? GooseStyle.Orange : GooseStyle.Rule, focused ? 1.7f : 1))
            {
                graphics.Clear(GooseStyle.Paper);
                using (var field = new SolidBrush(GooseStyle.Field)) graphics.FillPath(field, path);
                graphics.DrawPath(pen, path);
            }
        }

        internal bool IsAttached { get { return attached; } }
        private void FocusEditor()
        {
            // Promote the bubble before handing focus to its editor.
            Native.SetForegroundWindow(Handle);
            ActiveControl = editor;
            editor.Focus();
        }

        internal void Present(Point source, bool nearGoose, Rectangle keyboard, bool compose = false)
        {
            bool wasVisible = Visible;
            bool opening = !wasVisible || closing;
            anchor = source;
            attached = nearGoose;
            closing = false;
            if (!wasVisible)
            {
                typing = compose;
                UpdateContent(false);
                reveal = Native.AnimationsEnabled() ? 0.08 : 1;
                Opacity = reveal;
            }
            Place(keyboard);
            if (opening)
            {
                if (!wasVisible) Show();
                StartReveal();
            }
            Native.RaiseWithoutFocus(Handle);
            Native.SetForegroundWindow(Handle);
            Activate();
            if (compose) FocusEditor();
            else if (!wasVisible) type.Focus();
        }

        internal void SetState(bool waiting, Reply reply)
        {
            this.waiting = waiting;
            status.Text = waiting ? "Thinking…" : reply != null && !reply.CanDeliver ? reply.Text : historyNotice;
            string text = reply != null && reply.CanDeliver ? reply.Text : "";
            if (answer.Text != text) answer.Text = text;
            UpdateContent(Visible && !closing);
        }

        internal void SetHistoryNotice(bool local, string apiHost)
        {
            bool showingNotice = status.Text == historyNotice;
            historyNotice = local ? "Ollama uses local chat history." :
                String.IsNullOrEmpty(apiHost) ? "Set up a model in AI settings." : "Chat history goes to " + apiHost + ".";
            if (showingNotice) status.Text = historyNotice;
        }

        internal void SetShots(string[] previews)
        {
            FinishFlight();
            shots.Replace(previews);
            send.Enabled = true;
            UpdateContent(Visible && !closing);
        }

        internal void LandShot(double[] source, string error)
        {
            if (!String.IsNullOrEmpty(error)) status.Text = error;
            if (source == null || source.Length != 4 || shots.Count == 0 || !Native.AnimationsEnabled()) return;
            shots.InFlight = true;
            shots.Invalidate();
            flight = new CaptureFlight(shots.LastImage, Screen.FromPoint(anchor).Bounds, source);
            if (!flight.Show(this)) { FinishFlight(); return; }
            flightClock.Restart();
            timer.Start();
        }

        private void FinishFlight()
        {
            if (flight == null) return;
            flightClock.Reset();
            flight.Dispose();
            flight = null;
            shots.InFlight = false;
            shots.Invalidate();
        }

        private void UpdateContent(bool animate)
        {
            int extra = typing && shots.Count > 0 ? 68 : 0;
            shots.Visible = extra != 0;
            shots.Enabled = !waiting;
            circle.Enabled = !waiting && shots.Count < ScreenshotStrip.Limit;
            circle.Text = shots.Count == 0 ? "Circle Screen" : shots.Count == ScreenshotStrip.Limit ? "4 / 4" : "Add shot";
            type.Text = shots.Count == 0 ? "Type Question" : "Question";
            questionTitle.Text = extra == 0 ? "Question" : "Question  ·  Tap an image to mark it";
            questionTitle.Top = 76 + extra;
            editorBox.Top = 103 + extra;
            status.Top = 190 + extra;
            send.Top = cancel.Top = 188 + extra;
            answerTitle.Top = 249 + extra;
            answerBox.Top = 276 + extra;
            editor.ReadOnly = waiting;
            questionTitle.Visible = typing;
            editorBox.Visible = typing;
            status.Visible = typing;
            send.Visible = typing && !waiting;
            cancel.Visible = typing && waiting;
            var hasAnswer = typing && answer.TextLength != 0;
            answerTitle.Visible = hasAnswer;
            answerBox.Visible = hasAnswer;
            int nextHeight = (hasAnswer ? AnswerHeight : typing ? ComposeHeight : CompactHeight) + extra;
            if (!animate || !Native.AnimationsEnabled())
            {
                sizeClock.Reset();
                ClientSize = new Size(BubbleWidth, nextHeight);
                Place(keyboardBounds);
            }
            else if (nextHeight != ClientSize.Height && (!sizeClock.IsRunning || targetHeight != nextHeight))
            {
                startHeight = ClientSize.Height;
                targetHeight = nextHeight;
                sizeClock.Restart();
                timer.Start();
            }
        }

        internal void Place(Rectangle keyboard)
        {
            keyboardBounds = keyboard;
            Rectangle work = Screen.FromPoint(anchor).WorkingArea;
            Rectangle blocked = Rectangle.Intersect(work, keyboard);
            const int margin = 8;
            const int gap = 15;
            int right = anchor.X + gap;
            tailAtLeft = right + Width <= work.Right - margin ||
                (anchor.X - Width - gap < work.Left + margin && work.Right - anchor.X >= anchor.X - work.Left);
            int left = tailAtLeft ? right : anchor.X - Width - gap;
            int top = Math.Max(work.Top + margin, Math.Min(work.Bottom - Height - margin, anchor.Y - 35));
            left = Math.Max(work.Left + margin, Math.Min(work.Right - Width - margin, left));
            if (blocked.IntersectsWith(new Rectangle(left, top, Width, Height)))
            {
                int above = blocked.Top - Height - margin;
                int below = blocked.Bottom + margin;
                if (above >= work.Top + margin) top = above;
                else if (below + Height <= work.Bottom - margin) top = below;
                else top = work.Top + margin;
            }
            int slide = (int)Math.Round((1 - reveal) * 12);
            int x = left + slide * (tailAtLeft ? -1 : 1);
            int y = top + (int)Math.Round((1 - reveal) * 5);
            var position = new Point(Math.Max(work.Left, Math.Min(work.Right - Width, x)),
                Math.Max(work.Top, Math.Min(work.Bottom - Height, y)));
            if (Location != position) Location = position;
            tailY = Math.Max(25, Math.Min(Height - 25, anchor.Y - position.Y));
            UpdateShape();
        }

        internal void Dismiss(bool animate, bool immediate = false)
        {
            if (!Visible || (closing && animate && !immediate)) return;
            if (!animate || immediate)
            {
                FinishClosing();
                return;
            }
            closing = true;
            sizeClock.Reset();
            StartReveal();
        }

        private void StartReveal()
        {
            if (Native.AnimationsEnabled())
            {
                startReveal = reveal;
                revealClock.Restart();
                timer.Start();
            }
            else if (closing) FinishClosing();
            else
            {
                reveal = Opacity = 1;
                Place(keyboardBounds);
            }
        }

        private void Animate()
        {
            if (revealClock.IsRunning)
            {
                double duration = closing ? 140 : 185;
                double t = Math.Min(1, revealClock.Elapsed.TotalMilliseconds / duration);
                reveal = closing ? startReveal * (1 - t * t) : startReveal + (1 - startReveal) * GooseStyle.EaseOut(t);
                Opacity = reveal;
                if (t >= 1)
                {
                    revealClock.Reset();
                    if (closing) { FinishClosing(); return; }
                }
            }
            if (sizeClock.IsRunning)
            {
                double t = Math.Min(1, sizeClock.Elapsed.TotalMilliseconds / 200.0);
                int height = startHeight + (int)Math.Round((targetHeight - startHeight) * GooseStyle.EaseOut(t));
                if (height != Height) ClientSize = new Size(BubbleWidth, height);
                if (t >= 1) sizeClock.Reset();
            }
            Place(keyboardBounds);
            if (flight != null)
            {
                double t = Math.Min(1, flightClock.Elapsed.TotalMilliseconds / 285.0);
                if (t >= 1 || !flight.Step(shots.Destination, t * t * (3 - 2 * t))) FinishFlight();
            }
            if (!sizeClock.IsRunning && !revealClock.IsRunning && flight == null) timer.Stop();
        }

        private void FinishClosing()
        {
            timer.Stop();
            FinishFlight();
            revealClock.Reset();
            sizeClock.Reset();
            Hide();
            closing = false;
            if (BubbleHidden != null) BubbleHidden();
        }

        private void UpdateShape()
        {
            if (outline != null && outlineSize == ClientSize && outlineTailY == tailY && outlineTailAtLeft == tailAtLeft)
                return;
            outlineSize = ClientSize;
            outlineTailY = tailY;
            outlineTailAtLeft = tailAtLeft;
            float left = tailAtLeft ? 11 : 1;
            float right = Width - (tailAtLeft ? 1 : 11);
            const int d = 30;
            if (outline != null) outline.Dispose();
            outline = new GraphicsPath();
            outline.AddArc(left, 1, d, d, 180, 90);
            outline.AddArc(right - d, 1, d, d, 270, 90);
            if (!tailAtLeft)
                outline.AddLines(new[] { new PointF(right, tailY - 8), new PointF(Width - 1, tailY), new PointF(right, tailY + 8) });
            outline.AddArc(right - d, Height - d - 1, d, d, 0, 90);
            outline.AddArc(left, Height - d - 1, d, d, 90, 90);
            if (tailAtLeft)
                outline.AddLines(new[] { new PointF(left, tailY + 8), new PointF(1, tailY), new PointF(left, tailY - 8) });
            outline.CloseFigure();
            var previous = Region;
            Region = new Region(outline);
            if (previous != null) previous.Dispose();
            Invalidate(false);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            if (outline == null) return;
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (var pen = new Pen(GooseStyle.Ink, 2)) e.Graphics.DrawPath(pen, outline);
            if (Height > CompactHeight)
                using (var rule = new Pen(GooseStyle.Rule))
                    e.Graphics.DrawLine(rule, Inset, 68, Width - Inset, 68);
        }

        private void Submit()
        {
            if (closing || !send.Visible || !send.Enabled || waiting) return;
            string text = editor.Text.Trim();
            if (text.Length == 0)
            {
                editor.Focus();
                return;
            }
            if (Submitted != null) Submitted(text);
        }

        internal void ClearQuestion() { editor.Clear(); }

        protected override bool ProcessCmdKey(ref Message message, Keys keys)
        {
            if (keys == (Keys.Control | Keys.Enter))
            {
                Submit();
                return true;
            }
            if (keys == Keys.Escape)
            {
                Dismiss(true);
                return true;
            }
            return base.ProcessCmdKey(ref message, keys);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                FinishFlight();
                timer.Dispose();
                if (outline != null) outline.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
