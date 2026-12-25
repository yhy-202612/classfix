using System;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Timer = System.Windows.Forms.Timer;

namespace ClassroomGoose
{
    internal sealed class GooseApplication : ApplicationContext
    {
        private enum Motion
        {
            Hidden, Entering, Wandering, Departing, Fetching, Delivering,
            WalkingToNest, InNest, WalkingOutOfNest, AwakeNearNest
        }

        private readonly int ownPid = Process.GetCurrentProcess().Id;
        private readonly IGoose goose;
        private readonly NestWindow nest;
        private readonly ChatWindow chat;
        internal readonly ProviderChat Provider = new ProviderChat();
        private GooseConversation conversation;
        private string apiSession;
        private string historyScope;
        private readonly IKeyboardPane keyboard;
        private DeepSeek api;
        private Ollama ollama;
        private readonly HotkeyWindow hotkey;
        private readonly Timer policy = new Timer { Interval = 180 };
        private readonly Stopwatch previewClock = new Stopwatch();
        private readonly Stopwatch nestIdle = new Stopwatch();
        
        private Motion phase;
        private Point target;
        private bool enabled;
        private bool paused;
        private bool slideshow;
        private bool hasNativeSlideshow;
        private bool weekends;
        private bool debugAlwaysShow;
        private bool fullScreen;
        private bool pendingDelivery;
        private bool closed;
        private int? captureAfterClose;
        private bool capturing;
        private string shotSession;
        private string apiKey;
        private bool useOllama;
        private string ollamaUrl;
        private string ollamaModel;
        private CancellationTokenSource request;
        private Reply latest;
        private IntPtr returnFocus;
        private IntPtr previewHost;
        private Rectangle previewWork;
        internal event Action<string> VisibilityChanged;
        internal string VisibilityStatus { get; private set; }
        internal event Action<string> WanderChanged;
        internal string WanderStatus { get; private set; }

        internal GooseApplication(IGoose original, HostMessage configuration)
        {
            if (original != null)
            {
                goose = original;
                goose.Frame += Advance;
                nest = new NestWindow(goose);
                nest.Interacted += RegisterNestActivity;
                nest.WakeRequested += WakeFromNest;
                nest.GuestStoodUp += WalkOutOfNest;
                goose.Tapped += point =>
                {
                    if (nest.IsPresented)
                        RegisterNestActivity();
                    else if (CanAppear && phase != Motion.Delivering && phase != Motion.Fetching)
                        ShowChat(point, true);
                };
            }

            // 64 位宿主自己管；32 位 mod（官方 GooseDesktop 里）转发给同目录的 x64 helper。
            keyboard = KeyboardPane.Create();

            chat = new ChatWindow();
            chat.Submitted += Submit;
            chat.CancellationRequested += CancelQuestion;
            chat.CircleRequested += index =>
            {
                if (request != null || capturing || String.IsNullOrEmpty(shotSession)) return;
                captureAfterClose = index;
                chat.Dismiss(true);
            };
            chat.RemoveRequested += index => Provider.ShotEvent("remove_shot", shotSession, index);
            chat.BubbleHidden += () =>
            {
                if (captureAfterClose.HasValue && enabled)
                {
                    int index = captureAfterClose.Value;
                    captureAfterClose = null;
                    capturing = true;
                    // Leave stock physics paused. Neither the goose nor its bubble
                    // should end up inside the selected screen pixels.
                    if (goose != null) goose.SetCapturing(true);
                    Provider.ShotEvent("circle_screen", shotSession, index);
                    return;
                }
                if (chat.ShotCount != 0)
                {
                    CancelQuestion();
                    Provider.ShotEvent("clear_shots", shotSession);
                    chat.SetShots(null);
                }
                if (goose != null) goose.AllowClicks(true);
                if (returnFocus != IntPtr.Zero && OwnForeground())
                    Native.SetForegroundWindow(returnFocus);
                returnFocus = IntPtr.Zero;
            };

            hotkey = new HotkeyWindow(OpenFromHost);

            policy.Tick += delegate { ApplyPolicy(); };
            Configure(configuration);
            policy.Start();
        }

        private bool Previewing { get { return previewClock.IsRunning && previewClock.Elapsed.TotalSeconds < 30; } }
        private bool InSchedule { get { return Schedule.IsOpen(DateTime.Now, weekends, debugAlwaysShow || Previewing); } }
        private bool CanAppear { get { return goose != null && enabled && InSchedule && !paused && !fullScreen; } }
        private Rectangle Work { get { return Previewing ? previewWork : Screen.PrimaryScreen.WorkingArea; } }

        internal void Configure(HostMessage value)
        {
            bool wasEnabled = enabled;
            enabled = value.Goose;
            paused = value.Paused;
            slideshow = value.Slideshow;
            weekends = value.Weekends;
            debugAlwaysShow = value.DebugAlwaysShow;
            if (goose != null)
            {
                string status = goose.ConfigureWander(value);
                if (status != WanderStatus)
                {
                    WanderStatus = status;
                    if (WanderChanged != null) WanderChanged(status);
                }
            }
            string updatedKey = value.Token ?? "";
            if (!enabled || apiKey != updatedKey || useOllama != value.UseOllama || apiSession != value.ApiSession ||
                ollamaUrl != value.OllamaUrl || ollamaModel != value.OllamaModel)
                CancelQuestion();
            if (shotSession != value.ShotSession)
            {
                if (chat.ShotCount != 0) CancelQuestion();
                shotSession = value.ShotSession;
                captureAfterClose = null;
                chat.SetShots(null);
                if (capturing)
                {
                    capturing = false;
                    if (goose != null) { goose.SetCapturing(false); goose.AllowClicks(true); }
                }
            }
            apiSession = value.ApiSession;
            if (conversation == null || historyScope != value.HistoryScope)
            {
                historyScope = value.HistoryScope;
                string path = Environment.GetEnvironmentVariable("EVETECH_GOOSE_HISTORY");
                if (!String.IsNullOrEmpty(apiSession))
                    path = !String.IsNullOrEmpty(path) && System.Text.RegularExpressions.Regex.IsMatch(
                        historyScope ?? "", "^[0-9a-f]{24}$") ? path + "." + historyScope + ".jsonl" : null;
                conversation = new GooseConversation(path);
                pendingDelivery = false;
                latest = null;
                chat.SetState(false, null);
            }
            apiKey = updatedKey;
            useOllama = value.UseOllama;
            ollamaUrl = value.OllamaUrl;
            ollamaModel = value.OllamaModel;
            chat.SetHistoryNotice(useOllama, String.IsNullOrWhiteSpace(apiKey) ? value.ApiHost : "DeepSeek");
            keyboard.Enable(value.Keyboard);
            if (wasEnabled != enabled)
            {
                hotkey.SetEnabled(enabled);
                if (!enabled)
                {
                    previewClock.Reset();
                    chat.Dismiss(false);
                }
            }
            ApplyPolicy();
        }

        internal void ReceiveShots(HostMessage message)
        {
            if (closed || !enabled || message.ShotSession != shotSession || message.Resume != capturing) return;
            chat.SetShots(message.Thumbnails);
            if (!capturing) return;
            capturing = false;
            if (goose != null) goose.SetCapturing(false);
            bool near = CanAppear && goose.Visible && phase != Motion.Delivering;
            ShowChat(near ? goose.Beak : Cursor.Position, near, true);
            chat.LandShot(message.Source, message.Answer);
        }

        internal void OpenFromHost()
        {
            if (!enabled || capturing) return;
            RegisterNestActivity();
            bool nearGoose = CanAppear && goose.Visible && phase != Motion.Delivering && phase != Motion.Fetching;
            ShowChat(nearGoose ? goose.Beak : Cursor.Position, nearGoose);
        }

        internal string Preview(IntPtr window)
        {
            if (!enabled || goose == null || paused || IsPresenting(Native.SlideshowWindow()) ||
                Native.FullScreenWindow(ownPid, window) != IntPtr.Zero)
            {
                ApplyPolicy();
                return VisibilityStatus;
            }
            previewHost = window;
            previewWork = (window == IntPtr.Zero ? Screen.PrimaryScreen : Screen.FromHandle(window)).WorkingArea;
            previewClock.Restart();
            ApplyPolicy();
            if (CanAppear && (!goose.Visible || !Work.Contains(goose.Position)))
            {
                StopDelivery(CanRetainDelivery());
                int x = Work.Right - Math.Min(160, Work.Width / 2);
                goose.TargetScreen(Work);
                goose.ResetPosition(new Point(x, WalkY()), false);
                goose.Show();
                ChooseWander();
            }
            return VisibilityStatus;
        }

        private void UpdateVisibilityStatus(string message)
        {
            if (message == VisibilityStatus) return;
            VisibilityStatus = message;
            if (VisibilityChanged != null) VisibilityChanged(message);
        }

        private void ShowChat(Point anchor, bool nearGoose, bool compose = false)
        {
            if (!compose && !OwnForeground()) returnFocus = Native.GetForegroundWindow();
            if (goose != null && phase != Motion.Fetching) goose.AllowClicks(false);
            chat.SetState(request != null, latest);
            chat.Present(anchor, nearGoose, keyboard.Bounds, compose);
        }

        private bool OwnForeground()
        {
            int pid;
            Native.GetWindowThreadProcessId(Native.GetForegroundWindow(), out pid);
            return pid == ownPid;
        }

        private void ApplyPolicy()
        {
            if (capturing) return;
            IntPtr slide = Native.SlideshowWindow();
            if (slide != IntPtr.Zero) hasNativeSlideshow = true;
            else if (!slideshow) hasNativeSlideshow = false;
            bool presenting = IsPresenting(slide);
            IntPtr fullScreenWindow = presenting ? slide : Native.FullScreenWindow(ownPid, Previewing ? previewHost : IntPtr.Zero);
            fullScreen = presenting || fullScreenWindow != IntPtr.Zero;
            if (fullScreen) previewClock.Reset();
            // After a preview on another display, resume the normal primary-screen route.
            if (!Previewing && previewClock.IsRunning)
            {
                previewClock.Reset();
                if (previewWork != Work && !fullScreen)
                {
                    StopDelivery(CanRetainDelivery());
                    HideGoose();
                }
            }
            if (chat.Visible)
            {
                if (chat.IsAttached && !CanAppear) chat.Dismiss(false);
                else chat.Place(keyboard.Bounds);
            }

            if (goose == null)
            {
                UpdateVisibilityStatus(enabled
                    ? "The original goose files could not be loaded. Choose the extracted Desktop Goose v0.31 folder."
                    : "Desktop Goose is off.");
                return;
            }
            if (fullScreen && enabled && !paused)
            {
                var screen = fullScreenWindow != IntPtr.Zero ? Screen.FromHandle(fullScreenWindow) : Screen.PrimaryScreen;
                Rectangle bounds = screen.Bounds;
                bool newNest = !nest.IsPresented;
                goose.TargetScreen(bounds);
                nest.ShowOn(bounds);
                if (newNest)
                {
                    StopDelivery(CanRetainDelivery());
                    if (!goose.Visible || !bounds.Contains(goose.Position))
                    {
                        Point rest = nest.RestPoint;
                        bool fromLeft = rest.X < bounds.Left + bounds.Width / 2;
                        goose.ResetPosition(new Point(fromLeft ? bounds.Left - 104 : bounds.Right + 104,
                                                      rest.Y), fromLeft);
                    }
                    StartMotion(Motion.WalkingToNest);
                    goose.Show();
                }
                string nestType = presenting ? "PowerPoint nest." : "full-screen nest.";
                UpdateVisibilityStatus((nest.IsResting ? "Desktop Goose is resting in its "
                    : nestIdle.IsRunning ? "Desktop Goose is awake by its "
                    : phase == Motion.InNest ? "Desktop Goose is settling into its "
                    : "Desktop Goose is walking to its ") + nestType);
                return;
            }
            if (nest.IsPresented)
            {
                nestIdle.Reset();
                nest.Dismiss(enabled && !paused && !fullScreen);
                if (enabled && !paused && !fullScreen && InSchedule)
                {
                    Point resumeAt = goose.Visible ? goose.Position : nest.RestPoint;
                    if (Work.Contains(resumeAt))
                    {
                        goose.TargetScreen(Work);
                        goose.Relocate(resumeAt);
                        goose.Show();
                        ChooseWander();
                        UpdateVisibilityStatus("Desktop Goose is visible on the primary display.");
                        return;
                    }
                }
                HideGoose();
            }
            if (fullScreen || paused || !enabled)
            {
                nest.Dismiss(false);
                StopDelivery(CanRetainDelivery());
                if (!enabled) pendingDelivery = false;
                HideGoose();
                UpdateVisibilityStatus(!enabled ? "Desktop Goose is off."
                    : paused ? "Desktop Goose is paused. Clear Pause Desktop Goose in the tray."
                    : "Desktop Goose is hidden by a full-screen window. Exit full screen to see it.");
                return;
            }
            if (!InSchedule)
            {
                StopDelivery(false);
                if (phase != Motion.Hidden && phase != Motion.Departing)
                {
                    phase = Motion.Departing;
                    target = Outside(goose.Position.X > Work.Left + Work.Width / 2);
                }
                UpdateVisibilityStatus("Outside the school schedule. Use Preview Goose to see it for 30 seconds.");
                return;
            }

            if (phase == Motion.Hidden || phase == Motion.Departing)
            {
                goose.TargetScreen(Work);
                if (phase == Motion.Hidden)
                    goose.ResetPosition(Outside(true), false);
                goose.Show();
                target = new Point(Work.Right - 125, WalkY());
                StartMotion(Motion.Entering);
            }
            UpdateVisibilityStatus(Previewing ? "Desktop Goose preview is active for 30 seconds."
                : goose.Visible ? "Desktop Goose is visible on the primary display."
                : "Desktop Goose is walking in from the right edge of the primary display.");
        }

        private bool IsPresenting(IntPtr slide)
        {
            // Once a native slide window has been observed, its disappearance ends the show
            // immediately. The PowerPoint monitor's last positive poll can outlive that window.
            return slide != IntPtr.Zero || (slideshow && !hasNativeSlideshow);
        }

        private void StartMotion(Motion next) { phase = next; }

        private bool CanRetainDelivery() { return InSchedule && phase == Motion.Delivering && goose.IsBringingNotepad; }

        private void RegisterNestActivity()
        {
            if (nestIdle.IsRunning) nestIdle.Restart();
        }

        private void WakeFromNest()
        {
            if (phase != Motion.InNest || nestIdle.IsRunning) return;
            nestIdle.Restart();
            nest.Rise();
        }

        private void WalkOutOfNest(Point start)
        {
            goose.Relocate(start);
            goose.Show();
            target = nest.StandAsidePoint;
            StartMotion(Motion.WalkingOutOfNest);
        }

        private void Advance()
        {
            if (phase == Motion.Hidden || phase == Motion.InNest) return;
            if (phase == Motion.AwakeNearNest)
            {
                if (!nest.IsInteracting && nestIdle.Elapsed.TotalSeconds >= 30)
                {
                    nestIdle.Reset();
                    StartMotion(Motion.WalkingToNest);
                }
                return;
            }

            if (phase == Motion.Fetching)
            {
                // The original CollectNotepad task can show a window on its own
                // thread. Only start it once the goose AND the answer are ready.
                if (!CanAppear) return; // The policy timer handles hiding and the nest.
                if (request == null && !pendingDelivery)
                {
                    // Canceled, rejected or failed. Walk back from the same side.
                    target = new Point(Math.Max(Work.Left + 100, Math.Min(Work.Right - 100, goose.Position.X)), target.Y);
                    StartMotion(Motion.Entering);
                }
                else if (goose.Move(target) && pendingDelivery)
                    TryBeginDelivery();
                return;
            }
            if (phase == Motion.Delivering)
            {
                if (!goose.IsBringingNotepad)
                {
                    goose.FinishNotepad();
                    phase = Motion.Wandering;
                }
                return;
            }
            if (phase == Motion.Wandering)
            {
                if (pendingDelivery && CanAppear) TryBeginDelivery();
                return;
            }

            Point destination = phase == Motion.WalkingToNest ? nest.RestPoint : target;
            if (!goose.Move(destination)) return;

            switch (phase)
            {
                case Motion.Entering: ChooseWander(); break;
                case Motion.Departing: HideGoose(); break;
                case Motion.WalkingToNest:
                    nest.Settle();
                    goose.Hide();
                    phase = Motion.InNest;
                    break;
                case Motion.WalkingOutOfNest: phase = Motion.AwakeNearNest; break;
            }
        }

        private void ChooseWander()
        {
            phase = Motion.Wandering;
            goose.Wander();
        }

        private int WalkY()
        {
            Rectangle area = Work;
            return area.Top + area.Height * 3 / 4;
        }

        private Point Outside(bool right)
        {
            Rectangle area = Work;
            return new Point(right ? area.Right + 104 : area.Left - 104, WalkY());
        }

        private void TryBeginDelivery()
        {
            pendingDelivery = false;
            if (latest == null || !latest.CanDeliver || Work.Width < 460 || Work.Height < 350) return;
            goose.BringNotepad(latest.Text, Work);
            phase = Motion.Delivering;
        }

        private void StopDelivery(bool keep)
        {
            if (keep) pendingDelivery = latest != null && latest.CanDeliver;
            if (!InSchedule) pendingDelivery = false;
            // Program 在拿不到原版桌鹅时会用 null 构造本类，这里不能无条件解引用。
            if (goose != null) goose.CloseNotepad();
        }

        private void HideGoose()
        {
            phase = Motion.Hidden;
            if (goose != null) goose.Hide();
        }

        private async void Submit(string question)
        {
            if (request != null || closed) return;
            if (useOllama ? String.IsNullOrWhiteSpace(ollamaModel)
                          : String.IsNullOrWhiteSpace(apiKey) && String.IsNullOrEmpty(apiSession))
            {
                latest = new Reply("Choose a model and configure its API key in EveTech AI settings.", false);
                chat.SetState(false, latest);
                return;
            }

            int count = chat.ShotCount;
            bool mayDeliver = count == 0 && enabled && InSchedule;
            pendingDelivery = false;

            var current = new CancellationTokenSource();
            request = current;
            latest = null;
            if (count == 0) chat.ClearQuestion();
            chat.SetState(true, null);
            if (mayDeliver && CanAppear && Work.Width >= 460 && Work.Height >= 350 &&
                (phase == Motion.Wandering || phase == Motion.Entering))
            {
                // Leave the cancel button available, but resume the stock idle
                // loop now instead of waiting for the chat bubble to close.
                Point here = goose.Position;
                bool right = here.X >= Work.Left + Work.Width / 2;
                target = new Point(right ? Work.Right + 104 : Work.Left - 104,
                                   Math.Max(Work.Top + 60, Math.Min(Work.Bottom - 60, here.Y)));
                StartMotion(Motion.Fetching);
                goose.AllowClicks(true);
            }
            try
            {
                bool custom = !String.IsNullOrEmpty(apiSession);
                var messages = conversation.Messages(question, canSearch: count == 0 && !useOllama && !custom);
                var response = await (count > 0 ? Provider.Ask(shotSession, messages, current.Token, count)
                                    : useOllama ? AskOllama(messages, current.Token)
                                    : custom ? Provider.Ask(apiSession, messages, current.Token)
                                    : AskDeepSeek(messages, current.Token));
                if (closed || request != current || current.IsCancellationRequested) return;
                latest = response;
                if (response.CanDeliver)
                {
                    if (count > 0) chat.ClearQuestion();
                    conversation.Remember(question, response.Text);
                }
                pendingDelivery = response.CanDeliver && mayDeliver && InSchedule && goose != null &&
                                  Work.Width >= 460 && Work.Height >= 350;
                if (pendingDelivery && CanAppear) chat.Dismiss(true);
            }
            catch (OperationCanceledException) { }
            catch (Exception)
            {
                if (request == current && !closed)
                    latest = new Reply("The answer could not be read. Please try again.", false);
            }
            finally
            {
                if (request == current)
                {
                    request = null;
                    if (!closed) chat.SetState(false, latest);
                }
                current.Dispose();
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private Task<Reply> AskDeepSeek(ChatMessage[] messages, CancellationToken cancellation)
        {
            if (api == null) api = new DeepSeek();
            return api.Ask(messages, apiKey, cancellation);
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private Task<Reply> AskOllama(ChatMessage[] messages, CancellationToken cancellation)
        {
            if (ollama == null) ollama = new Ollama();
            return ollama.Ask(messages, ollamaUrl, ollamaModel, cancellation);
        }

        private void CancelQuestion()
        {
            if (request == null) return;
            request.Cancel();
            request = null;
            latest = new Reply("Response canceled.", false);
            chat.SetState(false, latest);
        }

        protected override void ExitThreadCore()
        {
            closed = true;
            if (request != null) request.Cancel();
            base.ExitThreadCore();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                closed = true;
                if (request != null) request.Cancel();
                policy.Dispose();
                keyboard.Dispose();
                hotkey.Dispose();
                chat.Dispose();
                if (nest != null) nest.Dispose();
                if (goose != null) goose.Dispose();
                if (api != null) api.Dispose();
                if (ollama != null) ollama.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
