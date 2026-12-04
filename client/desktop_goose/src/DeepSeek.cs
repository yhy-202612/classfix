using System;
using System.Collections;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ClassroomGoose
{
    internal sealed class Reply
    {
        internal string Text { get; private set; }
        internal bool CanDeliver { get; private set; }

        internal Reply(string text, bool canDeliver)
        {
            Text = text;
            CanDeliver = canDeliver;
        }

        internal static Reply Blocked()
        {
            return new Reply("This question or answer is unsuitable for the classroom screen. Try a different question.", false);
        }
    }

    internal sealed class DeepSeek : IDisposable
    {
        private static readonly Uri Endpoint = new Uri("https://api.deepseek.com/chat/completions");
        private readonly HttpClient client;

        internal DeepSeek()
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            client = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
            client.Timeout = TimeSpan.FromSeconds(180);
            client.MaxResponseContentBufferSize = 2 * 1024 * 1024;
        }

        internal static string RequestBody(ChatMessage[] messages)
        {
            return new JavaScriptSerializer().Serialize(new
            {
                model = "deepseek-flash",
                stream = false,
                max_tokens = 8192,
                thinking = new { type = "enabled" },
                reasoning_effort = "high",
                safety_check = new { level = "high" },
                tools = new[] { new { type = "deepseek_web_search" } },
                messages = messages
            });
        }

        internal async Task<Reply> Ask(ChatMessage[] messages, string key, CancellationToken cancel)
        {
            try
            {
                using (var request = new HttpRequestMessage(HttpMethod.Post, Endpoint))
                {
                    request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", key);
                    request.Content = new StringContent(RequestBody(messages), Encoding.UTF8, "application/json");
                    using (var response = await client.SendAsync(request, cancel).ConfigureAwait(false))
                    {
                        string body = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
                        if (response.IsSuccessStatusCode)
                            return ParseReply(body);
                        if (response.StatusCode == HttpStatusCode.BadRequest &&
                            body.IndexOf("Content Exists Risk", StringComparison.OrdinalIgnoreCase) >= 0)
                            return Reply.Blocked();
                        if (response.StatusCode == HttpStatusCode.Unauthorized)
                            return new Reply("DeepSeek rejected the API key. Check Desktop Pet settings.", false);
                        if ((int)response.StatusCode == 429)
                            return new Reply("DeepSeek is receiving too many requests. Try again shortly.", false);
                        return new Reply("DeepSeek request failed (HTTP " + (int)response.StatusCode + ").", false);
                    }
                }
            }
            catch (OperationCanceledException)
            {
                if (cancel.IsCancellationRequested) throw;
                return new Reply("DeepSeek took too long to reply. Please try again.", false);
            }
            catch (HttpRequestException)
            {
                return new Reply("Could not reach DeepSeek. Check your network connection.", false);
            }
        }

        internal static Reply ParseReply(string raw)
        {
            try
            {
                var data = new JavaScriptSerializer().DeserializeObject(raw) as IDictionary<string, object>;
                var choices = Field(data, "choices") as IList;
                var first = choices != null && choices.Count > 0 ? choices[0] as IDictionary<string, object> : null;
                var message = Field(first, "message") as IDictionary<string, object>;
                var finish = Field(first, "finish_reason") as string;
                if (finish == "content_filter" || !String.IsNullOrWhiteSpace(Field(message, "refusal") as string))
                    return Reply.Blocked();

                string text = Field(message, "content") as string;
                if ((finish == "stop" || finish == "length") && !String.IsNullOrWhiteSpace(text))
                    return new Reply(WithSources(text.Trim(), Field(message, "annotations") as IList), true);
            }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }

            return new Reply("DeepSeek did not return a displayable answer. Please try again.", false);
        }

        private static string WithSources(string answer, IList annotations)
        {
            if (annotations == null) return answer;
            var urls = new HashSet<string>(StringComparer.Ordinal);
            var sources = new StringBuilder();
            foreach (object item in annotations)
            {
                if (urls.Count == 4) break;
                var annotation = item as IDictionary<string, object>;
                if (!Equals(Field(annotation, "type"), "url_citation")) continue;
                var citation = Field(annotation, "url_citation") as IDictionary<string, object>;
                Uri url;
                if (!Uri.TryCreate(Field(citation, "url") as string, UriKind.Absolute, out url) ||
                    (url.Scheme != "https" && url.Scheme != "http") || !String.IsNullOrEmpty(url.UserInfo) ||
                    !urls.Add(url.AbsoluteUri)) continue;
                if (urls.Count == 1) sources.AppendLine().AppendLine().Append("Sources");
                sources.AppendLine().Append(url.AbsoluteUri);
            }
            return answer + sources.ToString();
        }

        private static object Field(IDictionary<string, object> data, string name)
        {
            object value;
            return data != null && data.TryGetValue(name, out value) ? value : null;
        }

        public void Dispose()
        {
            client.Dispose();
        }
    }
}
