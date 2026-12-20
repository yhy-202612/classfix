"""OpenAI-compatible, Responses and Anthropic Messages wire formats."""

import re
from urllib.parse import urlsplit

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"
MINIMAX_HOSTS = frozenset(("api.minimax.cn", "api.minimax.io", "api.minimaxi.com",
                           "api.minimax.chat", "api.minimaxi.chat"))
LOCAL_HOSTS = frozenset(("localhost", "127.0.0.1", "::1"))
PRESETS = {
    "deepseek": ("DeepSeek", DEEPSEEK_URL, DEEPSEEK_MODEL),
    "minimax-cn": ("MiniMax 国内站", "https://api.minimax.cn/v1/chat/completions", "MiniMax-M4"),
    "minimax-global": ("MiniMax 国际站", "https://api.minimax.io/v1/chat/completions", "MiniMax-M4"),
    "api": ("自定义 API", "", ""),
    "ollama": ("本机 Ollama", "", ""),
}
API_PROTOCOLS = ("openai-chat", "openai-responses", "anthropic-messages")
PROTOCOL_LABELS = {
    "openai-chat": "OpenAI Chat Completions",
    "openai-responses": "OpenAI Responses",
    "anthropic-messages": "Anthropic Messages",
}
PROTOCOL_SUFFIX = {
    "openai-chat": "/chat/completions",
    "openai-responses": "/responses",
    "anthropic-messages": "/messages",
}


def api_address(value):
    """Accept a complete endpoint or a provider base URL, without switching hosts."""
    value = value.strip()
    if not value:
        return ""
    if len(value) > 2048 or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError
    url = urlsplit(value)
    if (not url.hostname or url.username is not None or url.password is not None
            or "?" in value or "#" in value or url.port == 0
            or not (url.scheme == "https" or (url.scheme == "http" and url.hostname in LOCAL_HOSTS))):
        raise ValueError
    path = url.path.rstrip("/")
    if not path:
        path = {"api.deepseek.com": "/chat/completions", "api.anthropic.com": "/v1/messages",
                "generativelanguage.googleapis.com": "/v1beta/openai/chat/completions"}.get(
                    url.hostname, "/v1/chat/completions")
    elif path.endswith(("/anthropic", "/anthropic/v1")) or (url.hostname == "api.anthropic.com" and path == "/v1"):
        path += "/v1/messages" if path.endswith("/anthropic") else "/messages"
    elif path.endswith(("/v1", "/openai", "/v1beta/openai")):
        path += "/chat/completions"
    elif not path.endswith(("/chat/completions", "/responses", "/messages")):
        raise ValueError
    return url._replace(path=path).geturl()


def api_endpoint(value, protocol):
    """Resolve a provider API address for an explicitly selected wire protocol.

    The new model editor stores the address the user entered (usually a base URL)
    together with its protocol.  Unlike :func:`api_address`, this function permits
    any base path and appends only the endpoint suffix the protocol needs.
    """
    if protocol == "ollama":
        return value.strip()
    if protocol not in PROTOCOL_SUFFIX:
        raise ValueError
    value = value.strip()
    if not value:
        return ""
    if len(value) > 2048 or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError
    url = urlsplit(value)
    if (not url.hostname or url.username is not None or url.password is not None
            or "?" in value or "#" in value or url.port == 0
            or not (url.scheme == "https" or (url.scheme == "http" and url.hostname in LOCAL_HOSTS))):
        raise ValueError
    path = url.path.rstrip("/")
    suffix = PROTOCOL_SUFFIX[protocol]
    endings = tuple(PROTOCOL_SUFFIX.values())
    if path.endswith(endings):
        if not path.endswith(suffix):
            raise ValueError
    elif protocol == "anthropic-messages":
        if path.endswith("/anthropic/v1") or path.endswith("/v1"):
            path += "/messages"
        elif path.endswith("/anthropic"):
            path += "/v1/messages"
        else:
            path = (path + "/v1/messages") if path else "/v1/messages"
    elif protocol == "openai-responses":
        if not path:
            path = "/v1/responses"
        else:
            path += "/responses"
    else:
        if not path:
            path = {
                "api.deepseek.com": "/chat/completions",
                "generativelanguage.googleapis.com": "/v1beta/openai/chat/completions",
            }.get(url.hostname, "/v1/chat/completions")
        else:
            path += "/chat/completions"
    return url._replace(path=path).geturl()


def request_protocol(url, protocol=""):
    """Return the wire format selected by a profile or inferred from a legacy URL."""
    if protocol in API_PROTOCOLS:
        return protocol
    if protocol == "ollama":
        return "ollama"
    path = urlsplit(url).path.rstrip("/")
    if path.endswith("/messages"):
        return "anthropic-messages"
    if path.endswith("/responses"):
        return "openai-responses"
    return "openai-chat"


def models_address(value, protocol):
    """Return the model-list endpoint for a configured API address."""
    endpoint = api_endpoint(value, protocol)
    if not endpoint:
        raise ValueError
    url = urlsplit(endpoint)
    path = url.path.rstrip("/")
    suffix = PROTOCOL_SUFFIX.get(protocol, "")
    if suffix and path.endswith(suffix):
        path = path[:-len(suffix)]
    path = (path + "/models") if path else "/models"
    return url._replace(path=path).geturl()


def api_headers(url, token, protocol=""):
    """Build headers shared by requests and model discovery."""
    headers = {"Accept": "application/json"}
    protocol = request_protocol(url, protocol)
    anthropic = protocol == "anthropic-messages"
    mini = urlsplit(url).hostname in MINIMAX_HOSTS
    if token:
        if anthropic and not mini:
            headers["x-api-key"] = token
        else:
            headers["Authorization"] = "Bearer " + token
    if anthropic:
        headers["anthropic-version"] = "2023-06-01"
    return headers


def preset_for(url):
    for code, (_, endpoint, _) in PRESETS.items():
        if url == endpoint:
            return code
    return "api"


def _block(part, anthropic):
    if part["type"] == "text":
        return part if anthropic else {"type": "input_text", "text": part["text"]}
    uri = part["image_url"]["url"]
    if not anthropic:
        return {"type": "input_image", "image_url": uri}
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": uri.split(",", 1)[1]}}


def api_request(config, messages, options=None):
    url = urlsplit(config.url)
    protocol = request_protocol(config.url, getattr(config, "protocol", ""))
    anthropic = protocol == "anthropic-messages"
    responses = protocol == "openai-responses"
    mini = url.hostname in MINIMAX_HOSTS
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    headers.update({key: value for key, value in api_headers(config.url, config.token, protocol).items()
                    if key != "Accept"})
    max_output = int(getattr(config, "max_output", 0) or 0)
    effort = getattr(config, "reasoning_effort", "") or ""
    payload = {"model": config.model}
    if anthropic or responses:
        turns = []
        for message in messages:
            content = message["content"]
            if message["role"] == "system":
                payload["system" if anthropic else "instructions"] = content
            else:
                if isinstance(content, list):
                    content = [_block(part, anthropic) for part in content]
                turns.append({"role": message["role"], "content": content})
        if anthropic:
            payload.update(messages=turns, max_tokens=max_output or 8192)
        else:
            payload.update(input=turns, store=False)
            if max_output:
                payload["max_output_tokens"] = max_output
            if effort:
                payload["reasoning"] = {"effort": effort}
    else:
        payload["messages"] = messages
        if max_output:
            payload["max_tokens"] = max_output
        if mini:
            payload["reasoning_split"] = True
            if not effort and config.model.lower().startswith(("minimax-m4", "minimax-m3.1")):
                payload["reasoning_effort"] = "high"
        if effort:
            payload["reasoning_effort"] = effort
        if options:
            payload.update(options)
    return headers, payload


def _text(blocks):
    if isinstance(blocks, str):
        return blocks
    if not isinstance(blocks, list):
        return ""
    return "\n".join(block["text"] for block in blocks if isinstance(block, dict)
                     and block.get("type") in ("text", "output_text") and isinstance(block.get("text"), str))


def api_answer(data):
    """Read only final text. Never show thinking, tool calls or a filtered answer."""
    if not isinstance(data, dict) or data.get("error") or data.get("status") in ("failed", "cancelled"):
        return ""
    if (data.get("base_resp") or {}).get("status_code") not in (None, 0, "0"):
        return ""
    if "choices" in data:
        choice = data["choices"][0]
        message = choice["message"]
        if message.get("refusal") or choice.get("finish_reason") not in (None, "stop", "length", "end_turn"):
            return ""
        text = _text(message.get("content"))
    elif "output" in data:
        text = "\n".join(_text(item.get("content")) for item in data["output"]
                         if item.get("type") == "message" and item.get("role") == "assistant")
    elif data.get("stop_reason") in (None, "end_turn", "stop_sequence", "max_tokens"):
        text = _text(data.get("content"))
    else:
        return ""
    # Older MiniMax and local chat servers sometimes put reasoning in content.
    text = re.sub(r"<think>.*?(?:</think>|\Z)", "", text, flags=re.S | re.I)
    return re.split(r"</think>", text, flags=re.I)[-1].strip()[:12000]
