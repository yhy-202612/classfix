using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Web.Script.Serialization;

namespace ClassroomGoose
{
    internal static class Smoke
    {
        [STAThread]
        private static void Main(string[] args)
        {
            Check(Schedule.IsOpen(Monday(8, 40), false), "break starts at 08:40");
            Check(!Schedule.IsOpen(Monday(8, 50), false), "class starts at 08:50");
            Check(Schedule.IsOpen(Monday(9, 30), false), "morning eye exercises");
            Check(Schedule.IsOpen(Monday(9, 35), false), "morning exercise transition");
            Check(!Schedule.IsOpen(Monday(10, 0), false), "exercise ends");
            Check(Schedule.IsOpen(Monday(13, 0), false), "rest starts at 13:00");
            Check(Schedule.IsOpen(Monday(13, 40), false), "rest is followed by a break");
            Check(!Schedule.IsOpen(Monday(13, 50), false), "afternoon class starts");
            Check(Schedule.IsOpen(Monday(14, 30), false), "afternoon eye exercises");
            Check(Schedule.IsOpen(Monday(14, 35), false), "afternoon break");
            Check(!Schedule.IsOpen(Monday(14, 45), false), "class resumes");
            Check(!Schedule.IsOpen(Monday(17, 55), false), "dinner gap remains quiet");
            Check(!Schedule.IsOpen(Monday(8, 45).AddDays(5), false), "weekend defaults to quiet");
            Check(Schedule.IsOpen(Monday(8, 45).AddDays(5), true), "weekend switch");
            Check(Schedule.IsOpen(Monday(9, 0), false, true), "debug overrides a class period");
            Check(Schedule.IsOpen(Monday(2, 0).AddDays(5), false, true), "debug overrides a weekend at night");
            Console.WriteLine("Schedule boundaries passed");

            CheckKeyboardActivation();
            CheckBlink();
            CheckHatViews();
            Check(!SantaHat.VisibleOn(new DateTime(2026, 12, 22, 23, 59, 59)), "before Christmas event");
            Check(SantaHat.VisibleOn(new DateTime(2026, 12, 23)), "first hat day");
            Check(SantaHat.VisibleOn(new DateTime(2026, 12, 24)), "Christmas Eve");
            Check(SantaHat.VisibleOn(new DateTime(2026, 12, 25, 23, 59, 59)), "all Christmas Day");
            Check(!SantaHat.VisibleOn(new DateTime(2026, 12, 26)), "hat expires at midnight");
            Check(!SantaHat.VisibleOn(new DateTime(2027, 12, 25)), "one season only");
            using (var nest = new NestArt())
            {
                Check(nest.Back.Width == NestArt.Size.Width && nest.Back.Height == NestArt.Size.Height,
                      "nest back resource is 165x114");
                Check(nest.Front.Width == NestArt.Size.Width && nest.Front.Height == NestArt.Size.Height,
                      "nest front resource is 165x114");
                Check(nest.Back.GetPixel(0, 0).A == 0, "nest back keeps transparent corners");
                Check(nest.Front.GetPixel(0, 0).A == 0, "nest front keeps transparent corners");
            }
            Console.WriteLine("Nest resources passed");

            Reply reply = DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"中文回答\"},\"finish_reason\":\"stop\"}]}");
            Check(reply.CanDeliver && reply.Text == "中文回答", "completed safe reply");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\"},\"finish_reason\":\"content_filter\"}]}").CanDeliver, "filtered text is not displayed");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\",\"refusal\":\"blocked\"},\"finish_reason\":\"stop\"}]}").CanDeliver, "refusal prevents delivery");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\"}}]}").CanDeliver, "unfinalized text is not displayed");
            Console.WriteLine("DeepSeek reply safety passed");
            CheckConversation();
            CheckProviderChat();

            var startupError = typeof(Program).GetMethod("StartupError", BindingFlags.NonPublic | BindingFlags.Static);
            var missing = new TargetInvocationException(new FileNotFoundException("Missing", @"C:\Goose\GooseModdingAPI.dll"));
            string diagnostic = (string)startupError.Invoke(null, new object[] { missing, "loading Desktop Goose" });
            Check(diagnostic.Contains("loading Desktop Goose") && diagnostic.Contains("GooseModdingAPI.dll") &&
                  diagnostic.Contains("0x80070002") && !diagnostic.Contains(@"C:\Goose"),
                  "missing dependency reports the stage, code and filename without the local path");

        }

        private static void CheckHatViews()
        {
            var views = new HashSet<int>();
            using (var image = new System.Drawing.Bitmap(64, 56))
            using (var g = System.Drawing.Graphics.FromImage(image))
            {
                g.TranslateTransform(8, 6);
                for (int i = 0; i <= 96; i++)
                {
                    g.Clear(System.Drawing.Color.Transparent);
                    SantaHat.Draw(g, 24, 36, (i - 48) * 3.75f);
                    int red = 0, fur = 0, leaves = 0, contact = 0, signature = 0;
                    for (int y = 0; y < image.Height; y++)
                    for (int x = 0; x < image.Width; x++)
                    {
                        var c = image.GetPixel(x, y);
                        if (c.A == 0) continue;
                        Check(c.A == 255, "no alpha fringe on the color key");
                        Check(x > 4 && x < 60 && y > 2 && y < 46, "hat inside repaint area");
                        // v0.31 draws a 15 px head at (32,42) after translation.
                        // Check that a strip of fur lies inside the head.
                        int dx = x - 32, dy = y - 42;
                        if (dx * dx + dy * dy <= 49) contact++;
                        if (c.R > 2 * c.G) red++;
                        if (c.B > 200 && c.G > 160) fur++;
                        if (c.G > 2 * c.R && c.G > c.B) leaves++;
                        signature = unchecked(31 * signature + c.ToArgb() + image.Width * y + x);
                    }
                    Check(red > 60 && fur > 60, "red crown and white trim at every angle");
                    Check(contact >= 20, "brim overlaps the rounded head in every pose");
                    if (i == 48 || i == 0)
                    {
                        int eye = i == 48 ? 37 : 27;
                        Check(image.GetPixel(eye, 37).A == 255, "far eye behind cuff in profile");
                        Check(image.GetPixel(eye, 41).A == 0, "near eye visible in profile");
                    }
                    if (i == 24)
                    {
                        Check(image.GetPixel(25, 34).A == 255 && image.GetPixel(38, 34).A == 255,
                              "eyes behind cuff when facing away");
                        Check(image.GetPixel(32, 38).A == 255, "no bill through rear cuff");
                    }
                    if (i == 72) Check(leaves > 8, "holly is visible from the front");
                    if (i == 24) Check(leaves == 0, "holly is hidden at the back");
                    Check(views.Add(signature) == (i < 96), "distinct views and wrap at 180 degrees");
                }
            }
            Console.WriteLine("96 Santa hat views passed");
        }

        private static void CheckBlink()
        {
            int frames = 0;
            using (var blink = new GooseBlink(delegate { frames++; }))
            {
                blink.Start();
                Check(blink.Current == GooseBlink.Pose.Open, "starts awake");
                foreach (var pose in new[] { GooseBlink.Pose.Half, GooseBlink.Pose.Closed,
                                             GooseBlink.Pose.Half, GooseBlink.Pose.Open })
                {
                    blink.Advance();
                    Check(blink.Current == pose, "blink phase " + pose);
                }
                Check(frames == 4, "redraw only at pose transitions");
                blink.Advance();
                blink.Stop();
                blink.Start();
                Check(blink.Current == GooseBlink.Pose.Open, "hiding aborts a partial blink");
            }
            Console.WriteLine("Goose blink cycle passed");
        }

        private static void CheckKeyboardActivation()
        {
            var keyboard = new KeyboardActivation();
            IntPtr app = new IntPtr(1), edit = new IntPtr(2), other = new IntPtr(3);
            keyboard.Observe(app, edit, null, 10);
            Check(keyboard.Next(false, 10) == KeyboardActivation.Step.Show, "first caret triggers immediately");
            keyboard.Observe(app, edit, null, 11);
            Check(keyboard.Next(false, 11) == KeyboardActivation.Step.None, "same caret does not restart");
            Check(keyboard.Next(true, 20) == KeyboardActivation.Step.None && !keyboard.Pending, "visible cancels retries");
            keyboard.Observe(app, edit, null, 1100);
            Check(keyboard.Next(false, 1100) == KeyboardActivation.Step.None, "manual dismissal survives blinking");
            keyboard.Observe(app, other, null, 1110);
            Check(keyboard.Next(false, 1110) == KeyboardActivation.Step.Show, "second editor has no debounce");
            keyboard.Reset();
            Check(keyboard.Next(false, 2000) == KeyboardActivation.Step.None, "focus loss cancels, never hides");
            keyboard.Observe(app, other, null, 2010);
            Check(keyboard.Next(true, 2010) == KeyboardActivation.Step.None, "existing keyboard is untouched");
            keyboard.Reset();
            keyboard.Observe(app, edit, new[] { 6, 1 }, 3000);
            Check(keyboard.Next(false, 3000) == KeyboardActivation.Step.Show, "custom text editor opens");
            keyboard.Observe(app, edit, new[] { 6, 1 }, 3010);
            Check(keyboard.Next(false, 3010) == KeyboardActivation.Step.None, "stable UIA identity");
            keyboard.Observe(app, edit, new[] { 6, 2 }, 3020);
            Check(keyboard.Next(false, 3020) == KeyboardActivation.Step.Show, "two fields in the same browser");
            Check(keyboard.Next(false, 3320) == KeyboardActivation.Step.InvokeIfHidden, "delayed native recovery");
            Check(keyboard.Next(false, 3420) == KeyboardActivation.Step.None, "no repeated toggle");
            Check(keyboard.Next(false, 4020) == KeyboardActivation.Step.RetryShow, "last retry is show only");
            Check(!keyboard.Pending && keyboard.Next(false, 5000) == KeyboardActivation.Step.None, "retries stop");
            keyboard.Reset();
            keyboard.Observe(app, edit, null, 6000);
            Check(keyboard.Next(false, 6000) == KeyboardActivation.Step.Show, "new caret in same window");
            Console.WriteLine("Touch keyboard activation passed");
        }

        private static void CheckProviderChat()
        {
            var relay = new ProviderChat();
            var json = new JavaScriptSerializer();
            Dictionary<string, object> sent = null;
            relay.Send += packet => sent = json.Deserialize<Dictionary<string, object>>(json.Serialize(packet));
            var turns = new GooseConversation(null).Messages("Hello");
            Check(turns[0].content.Contains("不要使用标题、编号列表或项目符号列表"), "plain paragraphs");
            var ask = relay.Ask("test-scope", turns, System.Threading.CancellationToken.None);
            string uid = (string)sent["id"];
            Check(Equals(sent["kind"], "chat") && Equals(sent["session"], "test-scope") &&
                  ((IList)sent["messages"]).Count == 2 && !sent.ContainsKey("Token"), "host relay request");
            var response = new HostMessage { ApiSession = "stale", ReplyId = uid, Answer = "OK", Deliver = true };
            relay.Receive(response);
            Check(!ask.IsCompleted, "other provider response discarded");
            response.ApiSession = "test-scope";
            relay.Receive(response);
            Check(ask.IsCompleted && ask.Result.CanDeliver && ask.Result.Text == "OK", "custom answer delivered");
            using (var cancel = new System.Threading.CancellationTokenSource())
            {
                var pending = relay.Ask("test-scope", turns, cancel.Token);
                cancel.Cancel();
                Check(pending.IsCanceled && Equals(sent["kind"], "cancel_chat"), "request cancellation");
            }
            var imageTurn = relay.Ask("draft", turns, System.Threading.CancellationToken.None, 2);
            Check(Equals(sent["kind"], "ask_shots") && Equals(sent["count"], 2) &&
                  !sent.ContainsKey("images"), "image request refers to host-side attachments");
            response.ApiSession = "draft";
            response.ReplyId = (string)sent["id"];
            relay.Receive(response);
            Check(imageTurn.IsCompleted && imageTurn.Result.CanDeliver, "image answer delivered");
            Console.WriteLine("Provider chat relay passed");
        }

        private static void CheckConversation()
        {
            string history = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".jsonl");
            try
            {
                var conversation = new GooseConversation(history);
                conversation.Remember("海王星的环是什么样的？", "海王星有几道暗而窄的环。");
                conversation.Remember("Who wrote Hamlet?", "William Shakespeare.");
                File.AppendAllText(history, Environment.NewLine + "{\"question\":");
                for (int i = 0; i < 6; i++) conversation.Remember("Another topic " + i, "Reply " + i);
                var historyAfterRestart = new GooseConversation(history);
                var messages = historyAfterRestart.Messages("海王星的环叫什么？", canSearch: true);
                string prompt = messages[0].content;
                Check(prompt.Contains("EveTech 的桌面鹅") && prompt.Contains("一个字就够时只输出一个字") &&
                      prompt.Contains("一句能讲完就说一句") && prompt.Contains("「何意味」") &&
                      prompt.Contains("别跳步") && prompt.Contains("只输出 why") &&
                      prompt.Contains("要求清楚就按题目写正文"), "goose identity and response rules");
                Check(prompt.Contains("平时只沿用语言风格偏好") && prompt.Contains("才引用旧内容") &&
                      prompt.Contains("明确反驳并给理由") && prompt.Contains("像网络梗但拿不准时"), "conversation preferences");
                string localPrompt = historyAfterRestart.Messages("写篇作文")[0].content;
                Check(prompt.StartsWith(localPrompt, StringComparison.Ordinal) && !localPrompt.Contains("联网搜索"),
                      "Ollama shares the reply rules without web search");
                Check(messages[1].content == "海王星的环是什么样的？" && messages[2].role == "assistant" &&
                      messages[2].content == "海王星有几道暗而窄的环。", "older relevant exchange is restored");
                Check(messages[3].content == "Another topic 0" && messages[14].content == "Reply 5" &&
                      messages.Last().content == "海王星的环叫什么？", "recent turns remain in order after restart");
                Check(!messages.Any(message => message.content.Contains("Hamlet")), "unrelated older exchanges stay local");
                var json = new JavaScriptSerializer();
                var request = json.Deserialize<Dictionary<string, object>>(DeepSeek.RequestBody(messages));
                var webTool = (Dictionary<string, object>)((IList)request["tools"])[0];
                Check(Equals(request["model"], "deepseek-flash") && Equals(request["reasoning_effort"], "high") &&
                      Equals(((Dictionary<string, object>)request["thinking"])["type"], "enabled") &&
                      Equals(webTool["type"], "deepseek_web_search") &&
                      ((IList)request["messages"]).Count == messages.Length, "online request sends tools and conversation");
                var thinking = json.Deserialize<Dictionary<string, object>>("{\"thinking\":{\"values\":[\"low\",\"high\"]}}");
                Check(Equals(Ollama.ThinkingControl(thinking), "high"), "Ollama high thinking choice");
                Reply sourced = DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"The answer\",\"reasoning_content\":\"internal\",\"annotations\":[{\"type\":\"url_citation\",\"url_citation\":{\"url\":\"https://example.org/source\"}}]},\"finish_reason\":\"stop\"}]}");
                Check(sourced.CanDeliver && sourced.Text.Contains("https://example.org/source") &&
                      !sourced.Text.Contains("internal"), "search citation reaches the answer without reasoning text");
            }
            finally { File.Delete(history); }
            Console.WriteLine("Persistent Goose history, thinking parameters and search citations passed");
        }

        private static DateTime Monday(int hour, int minute)
        {
            return new DateTime(2026, 11, 23, hour, minute, 0);
        }

        private static void Check(bool condition, string description)
        {
            if (!condition) throw new InvalidOperationException(description);
        }
    }
}
