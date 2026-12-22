"""Send Goose turns to the selected service without giving its key to the Mod."""

import hashlib
import json
from urllib.parse import urlsplit
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from .providers import LOCAL_HOSTS, api_answer, api_request


def chat_turns(event):
    messages = event.get("messages")
    if not isinstance(messages, list) or not 2 <= len(messages) <= 18:
        return
    turns = []
    for i, item in enumerate(messages):
        role = "system" if i == 0 else "user" if i % 2 else "assistant"
        if not isinstance(item, dict) or item.get("role") != role:
            return
        text = item.get("content")
        if not isinstance(text, str) or len(text) > (8000 if not i else 2000):
            return
        turns.append({"role": role, "content": text})
    if turns[-1]["role"] != "user":
        return
    return turns


class GooseAPI(QObject):
    LIMIT = 2 * 1024 * 1024

    def __init__(self, parent, send):
        super().__init__(parent)
        self.send = send
        self.config = self.network = self.reply = None
        self.session = self.pending = ""

    def configure(self, config, packet):
        if self.config != config:
            self.cancel()
            self.config = config
            self.session = uuid4().hex if config else ""
        if config:
            host = urlsplit(config.url).hostname
            if not config.token and host not in LOCAL_HOSTS:
                return
            # Partition conversation files by endpoint, never by a secret.
            scope = hashlib.sha256(config.url.encode()).hexdigest()[:24]
            packet.update(ApiSession=self.session, ApiHost=host, HistoryScope=scope)

    def cancel(self):
        reply, self.reply = self.reply, None
        self.pending = ""
        if reply is not None:
            reply.abort()

    def handle(self, event):
        config = self.config
        uid = event.get("id")
        if (not config or not self.session or event.get("session") != self.session
                or not isinstance(uid, str) or not 1 <= len(uid) <= 64):
            return
        if event.get("kind") == "cancel_chat":
            if uid == self.pending:
                self.cancel()
            return
        turns = chat_turns(event)
        if not turns:
            return
        self.cancel()
        headers, body = api_request(config, turns)
        request = QNetworkRequest(QUrl(config.url))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        for attr in (QNetworkRequest.Attribute.CookieLoadControlAttribute,
                     QNetworkRequest.Attribute.CookieSaveControlAttribute,
                     QNetworkRequest.Attribute.AuthenticationReuseAttribute):
            request.setAttribute(attr, QNetworkRequest.LoadControl.Manual)
        for key, value in headers.items():
            request.setRawHeader(key.encode(), value.encode())
        if self.network is None:
            self.network = QNetworkAccessManager(self)
        self.pending = uid
        reply = self.reply = self.network.post(request, json.dumps(body).encode())
        timer = QTimer(reply)
        timer.setSingleShot(True)
        timer.timeout.connect(reply.abort)
        timer.start(180000)
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > self.LIMIT else None)
        reply.finished.connect(lambda: self._finish(reply))

    def _finish(self, reply):
        reply.deleteLater()
        if reply is not self.reply:
            return
        uid = self.pending
        self.reply, self.pending = None, ""
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        answer = ""
        if status and 200 <= status < 300 and not reply.error().value:
            try:
                if reply.bytesAvailable() <= self.LIMIT:
                    answer = api_answer(json.loads(bytes(reply.readAll())))
            except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError):
                pass
            error = "No displayable answer. Check your model and API permissions."
        elif status in (401, 403):
            error = "API access denied. Check the API key and region in AI settings."
        elif status == 429:
            error = "API rate limit reached. Try again later."
        elif status:
            error = "API request failed (HTTP %s). Check the address and model." % status
        else:
            error = "Could not reach the configured service. Check the connection and API address."
        self.send({"Action": "chat_reply", "ApiSession": self.session, "ReplyId": uid,
                   "Answer": answer or error, "Deliver": bool(answer)})
