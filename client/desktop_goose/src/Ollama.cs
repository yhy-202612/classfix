using System;
using System.Collections;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ClassroomGoose
{
    internal sealed class Ollama : IDisposable
    {
        private readonly HttpClient client = new HttpClient(new HttpClientHandler
        {
            AllowAutoRedirect = false,
            UseProxy = false
        }) { Timeout = TimeSpan.FromSeconds(180), MaxResponseContentBufferSize = 2 * 1024 * 1024 };

        internal async Task<Reply> Ask(ChatMessage[] messages, string url, string model, CancellationToken cancel)
        {
            Uri endpoint;
            if (!Uri.TryCreate(url, UriKind.Absolute, out endpoint) || endpoint.Scheme != "http" ||
                (endpoint.Host != "127.0.0.1" && endpoint.Host != "[::1]") ||
                endpoint.AbsolutePath != "/" || endpoint.UserInfo != "" || endpoint.Query != "" ||
                endpoint.Fragment != "" || String.IsNullOrWhiteSpace(model))
                return new Reply("Choose a downloaded Ollama model in EveTech AI settings.", false);

            try
            {
                var json = new JavaScriptSerializer();
                object thinking;
                using (var listing = CancellationTokenSource.CreateLinkedTokenSource(cancel))
                {
                    listing.CancelAfter(TimeSpan.FromSeconds(5));
                    using (var tags = await client.GetAsync(new Uri(endpoint, "/api/tags"), listing.Token).ConfigureAwait(false))
                    {
                        if (!tags.IsSuccessStatusCode)
                            return new Reply("Ollama did not return its installed models. Check AI settings.", false);
                        var list = ReadObject(json, await tags.Content.ReadAsStringAsync().ConfigureAwait(false));
                        if (!IsInstalled(list, model))
                            return new Reply("The selected model is not installed locally. Refresh the model list in EveTech.", false);
                    }
                    using (var data = new StringContent(json.Serialize(new { model = model }), Encoding.UTF8, "application/json"))
                    using (var show = await client.PostAsync(new Uri(endpoint, "/api/show"), data, listing.Token).ConfigureAwait(false))
                    {
                        if (!show.IsSuccessStatusCode)
                            return new Reply("Ollama could not check the selected model. Refresh the model list.", false);
                        var metadata = ReadObject(json, await show.Content.ReadAsStringAsync().ConfigureAwait(false));
                        if (metadata == null || IsRemote(metadata))
                            return new Reply("Choose a downloaded Ollama model in EveTech AI settings.", false);
                        thinking = ThinkingControl(metadata);
                    }
                }

                var payload = new Dictionary<string, object>
                {
                    { "model", model }, { "stream", false }, { "keep_alive", "30s" },
                    { "options", new { num_predict = thinking != null ? 4096 : 900 } },
                    { "messages", messages }
                };
                if (thinking != null) payload.Add("think", thinking);
                using (var data = new StringContent(json.Serialize(payload), Encoding.UTF8, "application/json"))
                using (var response = await client.PostAsync(new Uri(endpoint, "/api/chat"), data, cancel).ConfigureAwait(false))
                {
                    if (response.StatusCode == HttpStatusCode.NotFound)
                        return new Reply("Ollama could not find the selected model. Refresh the model list.", false);
                    if (!response.IsSuccessStatusCode)
                        return new Reply("Ollama request failed (HTTP " + (int)response.StatusCode + "). Check the selected model.", false);
                    var result = ReadObject(json, await response.Content.ReadAsStringAsync().ConfigureAwait(false));
                    var message = Field(result, "message") as IDictionary<string, object>;
                    string text = Field(message, "content") as string;
                    if (Equals(Field(result, "done"), true) && !String.IsNullOrWhiteSpace(text))
                    {
                        text = text.Trim();
                        return new Reply(text.Substring(0, Math.Min(text.Length, 2000)), true);
                    }
                    return new Reply("Ollama did not return a displayable answer. Try a different question or model.", false);
                }
            }
            catch (OperationCanceledException)
            {
                if (cancel.IsCancellationRequested) throw;
                return new Reply("Ollama took too long. Try again or choose a smaller model.", false);
            }
            catch (HttpRequestException)
            {
                return new Reply("Could not reach Ollama. Open Ollama on this computer and try again.", false);
            }
            catch (ArgumentException)
            {
                return new Reply("Ollama returned an unreadable response.", false);
            }
            catch (InvalidOperationException)
            {
                return new Reply("Ollama returned an unreadable response.", false);
            }
        }

        internal static object ThinkingControl(IDictionary<string, object> metadata)
        {
            var configuration = Field(metadata, "thinking") as IDictionary<string, object>;
            var values = Field(configuration, "values") as IList;
            if (values != null)
            {
                if (values.Contains("high")) return "high";
                if (values.Contains(true)) return true;
                return null;
            }
            // Older servers advertise the capability without listing the accepted values.
            var capabilities = Field(metadata, "capabilities") as IList;
            if (capabilities == null || !capabilities.Contains("thinking")) return null;
            var details = Field(metadata, "details") as IDictionary<string, object>;
            return Equals(Field(details, "family"), "gptoss") ? (object)"high" : true;
        }

        private static bool IsInstalled(IDictionary<string, object> data, string model)
        {
            var entries = Field(data, "models") as IList;
            if (entries == null || model.EndsWith(":cloud", StringComparison.OrdinalIgnoreCase) ||
                model.EndsWith("-cloud", StringComparison.OrdinalIgnoreCase)) return false;
            foreach (var value in entries)
            {
                var entry = value as IDictionary<string, object>;
                string name = Field(entry, "name") as string;
                if (String.IsNullOrEmpty(name)) name = Field(entry, "model") as string;
                if (name == model && !IsRemote(entry)) return true;
            }
            return false;
        }

        private static bool IsRemote(IDictionary<string, object> metadata)
        {
            return !String.IsNullOrEmpty(Field(metadata, "remote_host") as string) ||
                   !String.IsNullOrEmpty(Field(metadata, "remote_model") as string);
        }

        private static IDictionary<string, object> ReadObject(JavaScriptSerializer json, string raw)
        {
            return json.DeserializeObject(raw) as IDictionary<string, object>;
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
