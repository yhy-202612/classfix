"""Persistent provider/model catalog for the AI settings page.

API keys are deliberately not part of this data model: the page keeps them for
the lifetime of the process only, matching EveTech's existing credential policy.
"""

from __future__ import annotations

import copy
import json
import re
import uuid
from urllib.parse import urlsplit

from .ai import AIConfig, OLLAMA_URL, ollama_base
from .providers import (DEEPSEEK_MODEL, DEEPSEEK_URL, LOCAL_HOSTS, PROTOCOL_LABELS,
                        api_endpoint, preset_for, request_protocol)


class ProfileError(ValueError):
    """Invalid provider or model configuration."""


RETRY_POLICIES = (("transient", "默认（仅临时错误）"), ("none", "不重试"))
RETRY_LABELS = dict(RETRY_POLICIES)
INPUT_TYPES = (("text", "文本"), ("image", "图片"))
THINKING_LEVELS = ("off", "minimal", "low", "medium", "high", "xhigh", "max")
DEFAULT_THINKING_LEVELS = ("off", "low", "medium", "high")
OFF_THINKING_VALUE = "关闭思考"

TEMPLATE_ORDER = ("deepseek", "minimax-cn", "minimax-global", "ollama")


def protocol_label(protocol):
    return "Ollama 本机" if protocol == "ollama" else PROTOCOL_LABELS.get(protocol, protocol)


def retry_label(retry):
    return RETRY_LABELS.get(retry, retry)


def new_id(prefix="custom"):
    return prefix + "-" + uuid.uuid4().hex[:10]


def _model(model_id, name="", *, context_window="", max_output_tokens="", input_types=("text", "image"),
           reasoning=False, levels=None):
    return {
        "id": model_id,
        "name": name or model_id,
        "context_window": context_window,
        "max_output_tokens": max_output_tokens,
        "input_types": list(input_types),
        "reasoning": bool(reasoning),
        "levels": copy.deepcopy(levels if levels is not None else []),
    }


def default_levels():
    return [{"level": level, "value": OFF_THINKING_VALUE if level == "off" else level}
            for level in DEFAULT_THINKING_LEVELS]


def _template_models(origin):
    if origin == "deepseek":
        return [_model(DEEPSEEK_MODEL, "DeepSeek Flash")]
    if origin in ("minimax-cn", "minimax-global"):
        return [_model("MiniMax-M4", "MiniMax M4")]
    return []


def _template(origin):
    if origin == "deepseek":
        name, protocol, url = "DeepSeek", "openai-chat", DEEPSEEK_URL
    elif origin == "minimax-cn":
        name, protocol, url = "MiniMax 国内站", "openai-chat", "https://api.minimax.cn/v1/chat/completions"
    elif origin == "minimax-global":
        name, protocol, url = "MiniMax 国际站", "openai-chat", "https://api.minimax.io/v1/chat/completions"
    elif origin == "ollama":
        name, protocol, url = "Ollama 本机", "ollama", OLLAMA_URL
    else:
        raise KeyError(origin)
    return {"id": origin, "name": name, "origin": origin, "protocol": protocol, "url": url,
            "retry": "transient", "models": _template_models(origin)}


def template_ids():
    return list(TEMPLATE_ORDER)


def catalog():
    return [copy.deepcopy(_template(origin)) for origin in TEMPLATE_ORDER]


def blank_profile():
    return {"id": new_id(), "name": "自定义 API", "origin": "custom", "protocol": "openai-chat",
            "url": "", "retry": "transient", "models": []}


def _normalise_model(value):
    if not isinstance(value, dict):
        return None
    model_id = value.get("id")
    if not isinstance(model_id, str) or not model_id.strip() or len(model_id.strip()) > 150:
        return None
    model_id = model_id.strip()
    name = value.get("name")
    if not isinstance(name, str):
        name = model_id
    name = name.strip()[:200] or model_id
    context = value.get("context_window", value.get("context", ""))
    max_output = value.get("max_output_tokens", value.get("max_output", ""))
    context = str(context).strip() if context is not None else ""
    max_output = str(max_output).strip() if max_output is not None else ""
    raw_inputs = value.get("input_types", value.get("input", value.get("modalities")))
    inputs = [kind for kind in ("text", "image") if isinstance(raw_inputs, list) and kind in raw_inputs]
    if not inputs:
        inputs = ["text", "image"]
    reasoning = bool(value.get("reasoning", False))
    raw_levels = value.get("levels", [])
    levels = []
    if reasoning and isinstance(raw_levels, list):
        for item in raw_levels:
            if not isinstance(item, dict):
                continue
            level = item.get("level")
            if level not in THINKING_LEVELS:
                continue
            api_value = item.get("value")
            levels.append({"level": level,
                           "value": str(api_value).strip() if api_value is not None else
                           (OFF_THINKING_VALUE if level == "off" else level)})
    if reasoning and not levels:
        levels = default_levels()
    return _model(model_id, name, context_window=context, max_output_tokens=max_output,
                  input_types=inputs, reasoning=reasoning, levels=levels)


def normalise_profile(value):
    return _normalise_profile(value)


def _normalise_profile(value):
    if not isinstance(value, dict):
        return None
    profile_id = value.get("id")
    if not isinstance(profile_id, str) or not profile_id.strip():
        profile_id = new_id()
    profile_id = profile_id.strip()[:100]
    origin = value.get("origin")
    if not isinstance(origin, str) or not origin.strip():
        origin = profile_id if profile_id in TEMPLATE_ORDER else "custom"
    origin = origin.strip()
    name = value.get("name")
    if not isinstance(name, str) or not name.strip():
        name = {"deepseek": "DeepSeek", "minimax-cn": "MiniMax 国内站",
                "minimax-global": "MiniMax 国际站", "ollama": "Ollama 本机"}.get(origin, "自定义 API")
    name = name.strip()[:200]
    protocol = value.get("protocol")
    if protocol not in PROTOCOL_LABELS and protocol != "ollama":
        if origin == "ollama":
            protocol = "ollama"
        else:
            protocol = request_protocol(str(value.get("url") or ""))
    url = value.get("url")
    if not isinstance(url, str):
        url = ""
    url = url.strip()
    retry = value.get("retry")
    if retry not in RETRY_LABELS:
        retry = "transient"
    models = []
    seen = set()
    raw_models = value.get("models", [])
    if isinstance(raw_models, list):
        for raw in raw_models:
            model = _normalise_model(raw)
            if model and model["id"] not in seen:
                seen.add(model["id"])
                models.append(model)
    return {"id": profile_id, "name": name, "origin": origin, "protocol": protocol, "url": url,
            "retry": retry, "models": models}


def _normalise_profiles(raw):
    if not isinstance(raw, list):
        raise ProfileError("模型配置格式不正确。")
    result = []
    seen = set()
    for item in raw:
        profile = _normalise_profile(item)
        if profile is None:
            continue
        if profile["id"] in seen:
            profile["id"] = new_id(profile["id"].split("-")[0] or "custom")
        seen.add(profile["id"])
        result.append(profile)
    return result


def resolve_active(profiles, active):
    if not isinstance(active, dict):
        active = {}
    provider = active.get("provider")
    model = active.get("model")
    if isinstance(provider, str) and isinstance(model, str):
        for profile in profiles:
            if profile["id"] == provider:
                if any(entry["id"] == model for entry in profile["models"]):
                    return {"provider": provider, "model": model}
                break
    for profile in profiles:
        if profile["models"]:
            return {"provider": profile["id"], "model": profile["models"][0]["id"]}
    if profiles:
        return {"provider": profiles[0]["id"], "model": ""}
    return {"provider": "", "model": ""}


def _parse_current(raw, profiles):
    current = {}
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            provider = parsed.get("provider")
            model = parsed.get("model")
            if isinstance(provider, str) and isinstance(model, str):
                current = {"provider": provider, "model": model}
    return resolve_active(profiles, current)


def _legacy_model(profile, model_id):
    if not model_id:
        return None
    for model in profile["models"]:
        if model["id"] == model_id:
            return model
    model = _model(model_id, model_id)
    profile["models"].append(model)
    return model


def migrate_legacy(settings):
    """Turn the old single-provider settings into one equivalent profile."""
    provider = settings.get("ai_provider", "")
    active = {"provider": "", "model": ""}
    profiles = []
    if provider == "ollama":
        profile = _template("ollama")
        profile["url"] = (settings.get("ollama_url") or OLLAMA_URL).strip() or OLLAMA_URL
        model_id = (settings.get("ollama_model") or "").strip()
        if model_id:
            _legacy_model(profile, model_id)
        profiles.append(profile)
        active = {"provider": profile["id"], "model": model_id}
        if not model_id and profile["models"]:
            active["model"] = profile["models"][0]["id"]
        return profiles, active
    url = (settings.get("ai_url") or "").strip()
    model_id = (settings.get("ai_model") or "").strip()
    if not url and not model_id:
        url, model_id = DEEPSEEK_URL, DEEPSEEK_MODEL
    code = preset_for(url)
    if code in TEMPLATE_ORDER and code != "ollama":
        profile = _template(code)
        profile["url"] = url or profile["url"]
        model = _legacy_model(profile, model_id or (profile["models"][0]["id"] if profile["models"] else ""))
        if model:
            active = {"provider": profile["id"], "model": model["id"]}
    elif code == "ollama":
        profile = _template("ollama")
        profile["url"] = url or OLLAMA_URL
        model = _legacy_model(profile, model_id)
        if model:
            active = {"provider": profile["id"], "model": model["id"]}
    else:
        profile = blank_profile()
        profile["url"] = url
        protocol = request_protocol(url) if url else "openai-chat"
        profile["protocol"] = protocol
        model = _legacy_model(profile, model_id)
        if model:
            active = {"provider": profile["id"], "model": model["id"]}
    profiles.append(profile)
    if not active["provider"] and profiles:
        active["provider"] = profiles[0]["id"]
    return profiles, active


def load(settings):
    """Return ``(profiles, active)``, migrating the legacy single-provider form."""
    raw = settings.get("ai_profiles")
    if raw is None or raw == "":
        return migrate_legacy(settings)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError as error:
            raise ProfileError("模型配置无法解析，请在设置数据库中检查 ai_profiles。") from error
    profiles = _normalise_profiles(raw)
    active = _parse_current(settings.get("ai_current", ""), profiles)
    return profiles, active


def save_patch(profiles, active):
    return {
        "ai_profiles": json.dumps(profiles, ensure_ascii=False, separators=(",", ":")),
        "ai_current": json.dumps({"provider": active.get("provider", ""), "model": active.get("model", "")},
                                 ensure_ascii=False, separators=(",", ":")),
    }


def current_profile(profiles, active):
    for profile in profiles:
        if profile["id"] == active.get("provider"):
            return profile
    return None


def current_model(profile, active):
    if profile is None:
        return None
    for model in profile["models"]:
        if model["id"] == active.get("model"):
            return model
    return None


def profile_origin(profile):
    return profile.get("origin", "custom")


def public_profile(profile):
    data = copy.deepcopy(profile)
    data["custom"] = profile_origin(profile) not in TEMPLATE_ORDER
    data["has_defaults"] = profile_origin(profile) in TEMPLATE_ORDER
    return data


def needs_key(profile):
    if profile.get("protocol") == "ollama":
        return False
    try:
        return urlsplit(api_endpoint(profile.get("url", ""), profile.get("protocol", "openai-chat"))).hostname not in LOCAL_HOSTS
    except ValueError:
        return True


def mask_key(key):
    key = key or ""
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••"
    return key[:3] + "…" + key[-3:]


def parse_token_count(text):
    text = str(text or "").strip()
    if not text:
        return None
    match = re.fullmatch(r"([0-9]+)\s*([KkMm]?)", text)
    if not match:
        raise ProfileError("容量必须是非负整数，可带 K 或 M 单位，例如 128K 或 1M。")
    value = int(match.group(1))
    if match.group(2).lower() == "k":
        value *= 1000
    elif match.group(2).lower() == "m":
        value *= 1000000
    if value <= 0:
        raise ProfileError("容量必须是正整数。")
    return value


def validate_profile(profile):
    if not isinstance(profile, dict):
        raise ProfileError("提供商配置格式不正确。")
    if not isinstance(profile.get("id"), str) or not profile["id"].strip():
        raise ProfileError("提供商 ID 不能为空。")
    name = profile.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ProfileError("显示名称不能为空。")
    protocol = profile.get("protocol")
    if protocol != "ollama" and protocol not in PROTOCOL_LABELS:
        raise ProfileError("请选择有效的 API 协议。")
    if protocol == "ollama":
        try:
            ollama_base(profile.get("url", ""))
        except Exception as error:
            raise ProfileError("请输入本机 Ollama 地址，例如 http://127.0.0.1:11434。") from error
    else:
        try:
            endpoint = api_endpoint(profile.get("url", ""), protocol)
            if not endpoint:
                raise ValueError
        except ValueError as error:
            raise ProfileError("请输入有效的 API 地址，本机服务可以使用 HTTP。") from error
    if profile.get("retry") not in RETRY_LABELS:
        raise ProfileError("请选择有效的重试策略。")
    models = profile.get("models", [])
    if not isinstance(models, list):
        raise ProfileError("模型目录格式不正确。")
    seen = set()
    for model in models:
        if not isinstance(model, dict):
            raise ProfileError("模型条目格式不正确。")
        model_id = model.get("id")
        if not isinstance(model_id, str) or not model_id.strip() or len(model_id.strip()) > 150:
            raise ProfileError("模型名称不能为空且不能超过 150 个字符。")
        if model_id in seen:
            raise ProfileError("模型目录中存在重复的模型名称。")
        seen.add(model_id)
        for field, label in (("context_window", "上下文窗口"), ("max_output_tokens", "最大输出 token 数")):
            try:
                parse_token_count(model.get(field, ""))
            except ProfileError as error:
                raise ProfileError(f"{label}格式不正确：{error}") from error
        inputs = model.get("input_types")
        if not isinstance(inputs, list) or not inputs or any(kind not in ("text", "image") for kind in inputs):
            raise ProfileError("每个模型至少需要选择一种输入类型。")
        if model.get("reasoning"):
            levels = model.get("levels")
            if not isinstance(levels, list) or not levels:
                raise ProfileError("开启推理等级后至少需要添加一个非 off 档位。")
            allowed = []
            for level in levels:
                if not isinstance(level, dict) or level.get("level") not in THINKING_LEVELS:
                    raise ProfileError("推理等级不在允许的档位中。")
                if level["level"] in allowed:
                    raise ProfileError("推理等级中存在重复的档位。")
                value = level.get("value", "")
                if not isinstance(value, str) or not value.strip():
                    raise ProfileError("每个推理档位都需要填写 API 参数值。")
                allowed.append(level["level"])
            if not any(level != "off" for level in allowed):
                raise ProfileError("开启推理等级后至少需要一个非 off 档位。")
    return True


def merge_models(profile, candidates):
    """Add newly advertised models without replacing edited existing entries."""
    existing = {model["id"] for model in profile.get("models", [])}
    added = []
    for item in candidates:
        if isinstance(item, str):
            item = {"id": item}
        if not isinstance(item, dict):
            continue
        model_id = item.get("id")
        if not isinstance(model_id, str) or not model_id.strip() or model_id in existing:
            continue
        inputs = item.get("input_types") or item.get("input") or ["text", "image"]
        inputs = [kind for kind in ("text", "image") if isinstance(inputs, list) and kind in inputs] or ["text"]
        model = _model(model_id.strip(), str(item.get("name") or model_id).strip()[:200],
                       context_window=str(item.get("context_window") or item.get("context_length") or ""),
                       max_output_tokens=str(item.get("max_output_tokens") or item.get("max_tokens") or ""),
                       input_types=inputs)
        profile.setdefault("models", []).append(model)
        existing.add(model["id"])
        added.append(model)
    return added


def restore_default_models(profile):
    origin = profile_origin(profile)
    if origin not in TEMPLATE_ORDER:
        raise ProfileError("这个提供商没有内置的默认模型目录。")
    profile["models"] = _template_models(origin)
    return profile["models"]


def active_config(profile, model, token=""):
    """Build the runtime AIConfig for one active provider/model pair."""
    if profile is None or model is None:
        return None
    protocol = profile.get("protocol", "openai-chat")
    if protocol == "ollama":
        try:
            url = ollama_base(profile.get("url", ""))
        except Exception as error:
            raise ProfileError("Ollama 地址无效。") from error
        return AIConfig(url, model["id"], provider="ollama", protocol="ollama",
                        max_output=parse_token_count(model.get("max_output_tokens", "")) or 0,
                        image_input="image" in model.get("input_types", ["text", "image"]),
                        retry=profile.get("retry", "transient"))
    try:
        url = api_endpoint(profile.get("url", ""), protocol)
    except ValueError as error:
        raise ProfileError("API 地址与协议不匹配。") from error
    return AIConfig(url, model["id"], token, provider="api", protocol=protocol,
                    max_output=parse_token_count(model.get("max_output_tokens", "")) or 0,
                    image_input="image" in model.get("input_types", ["text", "image"]),
                    retry=profile.get("retry", "transient"))


def legacy_values(profile, model):
    """Legacy flat settings kept for the old fallback form and older integrations."""
    if profile is None:
        return {}
    protocol = profile.get("protocol", "openai-chat")
    if protocol == "ollama":
        return {"ai_provider": "ollama", "ollama_url": profile.get("url", OLLAMA_URL),
                "ollama_model": model["id"] if model else ""}
    try:
        endpoint = api_endpoint(profile.get("url", ""), protocol)
    except ValueError:
        endpoint = profile.get("url", "")
    return {"ai_provider": "api", "ai_url": endpoint,
            "ai_model": model["id"] if model else ""}
