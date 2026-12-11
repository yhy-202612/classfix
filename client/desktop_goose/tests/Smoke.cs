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

            // 触摸键盘兜底要先判断系统有没有触摸能力；这个查询必须能调用、且结果稳定，
            // 否则 1.8.3 的 osk 兜底会在没有触摸屏的机器上永远不触发。
            bool firstProbe = InputPane.TouchCapable();
            Check(firstProbe == InputPane.TouchCapable(), "digitizer capability query is stable");

            Reply reply = DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"中文回答\"},\"finish_reason\":\"stop\"}]}");
            Check(reply.CanDeliver && reply.Text == "中文回答", "completed safe reply");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\"},\"finish_reason\":\"content_filter\"}]}").CanDeliver, "filtered text is not displayed");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\",\"refusal\":\"blocked\"},\"finish_reason\":\"stop\"}]}").CanDeliver, "refusal prevents delivery");
            Check(!DeepSeek.ParseReply("{\"choices\":[{\"message\":{\"content\":\"partial\"}}]}").CanDeliver, "unfinalized text is not displayed");
            Console.WriteLine("DeepSeek reply safety passed");
            CheckConversation();

            var startupError = typeof(Program).GetMethod("StartupError", BindingFlags.NonPublic | BindingFlags.Static);
            var missing = new TargetInvocationException(new FileNotFoundException("Missing", @"C:\Goose\GooseModdingAPI.dll"));
            string diagnostic = (string)startupError.Invoke(null, new object[] { missing, "loading Desktop Goose" });
            Check(diagnostic.Contains("loading Desktop Goose") && diagnostic.Contains("GooseModdingAPI.dll") &&
                  diagnostic.Contains("0x80070002") && !diagnostic.Contains(@"C:\Goose"),
                  "missing dependency reports the stage, code and filename without the local path");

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
