using System;
using System.Threading;
using System.Threading.Tasks;

namespace ClassroomGoose
{
    // The desktop host owns custom credentials and the HTTP connection. The Mod
    // submits text or refers to the current host-side screenshot draft.
    internal sealed class ProviderChat
    {
        internal event Action<object> Send;
        private string session, id;
        private TaskCompletionSource<Reply> pending;

        internal void ShotEvent(string kind, string scope, int index = -1)
        {
            if (Send != null) Send(new { kind, session = scope, index });
        }

        internal async Task<Reply> Ask(string providerSession, ChatMessage[] messages, CancellationToken cancel,
                                       int count = 0)
        {
            if (Send == null) return new Reply("The AI service is not connected.", false);
            string uid = Guid.NewGuid().ToString("N");
            var result = new TaskCompletionSource<Reply>();
            pending = result;
            session = providerSession;
            id = uid;
            try
            {
                using (var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancel))
                {
                    timeout.CancelAfter(TimeSpan.FromSeconds(190));
                    using (timeout.Token.Register(() => result.TrySetCanceled()))
                    {
                        Send(new { kind = count == 0 ? "chat" : "ask_shots", session = providerSession, id = uid, messages, count });
                        return await result.Task;
                    }
                }
            }
            catch (OperationCanceledException)
            {
                Send(new { kind = count == 0 ? "cancel_chat" : "cancel_shots", session = providerSession, id = uid });
                cancel.ThrowIfCancellationRequested();
                return new Reply("The AI service took too long. Please try again.", false);
            }
            finally
            {
                if (pending == result) pending = null;
            }
        }

        internal void Receive(HostMessage command)
        {
            if (pending == null || session != command.ApiSession || id != command.ReplyId) return;
            string text = command.Answer;
            var reply = String.IsNullOrWhiteSpace(text)
                ? new Reply("The AI service returned no text.", false)
                : new Reply(text, command.Deliver);
            pending.TrySetResult(reply);
        }
    }
}
