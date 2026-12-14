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
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    anthropic = url.path.rstrip("/").endswith("/messages")
    mini = url.hostname in MINIMAX_HOSTS
    if config.token:
        if anthropic and not mini:
            headers["x-api-key"] = config.token
        else:
            headers["Authorization"] = "Bearer " + config.token
    payload = {"model": config.model}
    if anthropic or url.path.rstrip("/").endswith("/responses"):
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
            headers["anthropic-version"] = "2023-06-01"
            payload.update(messages=turns, max_tokens=8192)
        else:
            payload.update(input=turns, store=False)
    else:
        payload["messages"] = messages
        if mini:
            payload["reasoning_split"] = True
            if config.model.lower().startswith(("minimax-m4", "minimax-m3.1")):
                payload["reasoning_effort"] = "high"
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
