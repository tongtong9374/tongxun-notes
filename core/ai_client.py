# -*- coding: utf-8 -*-
"""通用多供应商大模型 AI 客户端与协议适配引擎
支持：
- OpenAI Chat Completions 协议 (/v1/chat/completions)
- Anthropic Messages 协议 (/v1/messages)
- 连通性测试 (Ping) 与延迟探测
- 供应商与模型配置持久化管理
"""
import json
import time
import urllib.request
import urllib.error
import ssl

DEFAULT_PROVIDERS = [
    {
        "id": "zhipu",
        "category": "智谱",
        "name": "BigModel",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key": "",
        "api_format": "openai",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
        "status": "idle"
    },
    {
        "id": "deepseek",
        "category": "自定义供应商",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "api_format": "openai",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "status": "idle"
    },
    {
        "id": "openai",
        "category": "自定义供应商",
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "api_format": "openai",
        "models": ["gpt-4o-mini", "gpt-4o"],
        "status": "idle"
    },
    {
        "id": "gemini",
        "category": "自定义供应商",
        "name": "Gemini (OpenAI兼容)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key": "",
        "api_format": "openai",
        "models": ["gemini-1.5-flash", "gemini-1.5-pro"],
        "status": "idle"
    }
]

API_FORMATS = [
    ("OpenAI 格式 (/v1/chat/completions)", "openai"),
    ("Anthropic Messages (/v1/messages)", "anthropic")
]

def get_ai_config(data_store):
    """从数据存储中获取或初始化 AI 配置"""
    if "ai_config" not in data_store or not isinstance(data_store["ai_config"], dict):
        data_store["ai_config"] = {
            "active_provider_id": "zhipu",
            "active_model": "glm-4-flash",
            "providers": [dict(p) for p in DEFAULT_PROVIDERS]
        }
    _migrate_ssl_flags(data_store["ai_config"])
    return data_store["ai_config"]

def _migrate_ssl_flags(config):
    """SSL 收紧(2026-09-25)的一次性迁移:旧版全局跳过证书校验,为不破坏
    正在用自签反代/代理的老配置,凡 base_url 非官方默认端点的供应商,首次
    加载时显式置 ssl_no_verify=True(行为与旧版一致但变成可见可关的开关);
    官方端点保持默认校验。只跑一次(ssl_migrated 标记)。"""
    if config.get("ssl_migrated"):
        return
    official = {p["base_url"].rstrip("/") for p in DEFAULT_PROVIDERS}
    for p in config.get("providers", []):
        if isinstance(p, dict) and "ssl_no_verify" not in p:
            p["ssl_no_verify"] = p.get("base_url", "").rstrip("/") not in official
    config["ssl_migrated"] = True

def ssl_context_for(provider):
    """构造请求 SSL 上下文:默认完整校验;仅当该供应商显式勾选
    「自签代理」(ssl_no_verify)时才信任任意证书。API Key(Bearer)不再
    在信任任意证书的连接上裸奔(2026-09-25 收紧)。"""
    ctx = ssl.create_default_context()
    if provider.get("ssl_no_verify"):
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # 允许内网反代或代理自签证书
    return ctx

def save_provider(data_store, provider_dict):
    """保存或更新单个供应商配置"""
    config = get_ai_config(data_store)
    providers = config.setdefault("providers", [])
    pid = provider_dict.get("id")
    for i, p in enumerate(providers):
        if p.get("id") == pid:
            providers[i] = provider_dict
            return
    providers.append(provider_dict)

def delete_provider(data_store, provider_id):
    """删除指定供应商"""
    config = get_ai_config(data_store)
    providers = config.setdefault("providers", [])
    config["providers"] = [p for p in providers if p.get("id") != provider_id]

def test_connection(provider, model_name=None, timeout=12):
    """测试指定供应商与模型的连通性并测量网络延迟(ms)
    返回: (ok: bool, info: str, latency_ms: int)
    """
    base_url = (provider.get("base_url") or "").rstrip("/")
    api_key = provider.get("api_key") or ""
    api_format = provider.get("api_format") or "openai"
    models = provider.get("models") or []
    model = model_name or (models[0] if models else "")

    if not base_url:
        return False, "Base URL 不能为空", 0
    if not model:
        return False, "未指定测试模型", 0

    start_t = time.time()
    ctx = ssl_context_for(provider)

    try:
        if api_format == "anthropic":
            url = f"{base_url}/messages" if not base_url.endswith("/messages") else base_url
            headers = {
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "User-Agent": "TongXunNote-AI/1.0"
            }
            body = {
                "model": model,
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 5
            }
        else:
            # 默认 OpenAI Chat 格式
            url = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "TongXunNote-AI/1.0"
            }
            body = {
                "model": model,
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 5
            }

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            status_code = resp.getcode()
            raw = resp.read().decode("utf-8")
            latency = int((time.time() - start_t) * 1000)
            if 200 <= status_code < 300:
                return True, f"连接成功 ({latency}ms)", latency
            return False, f"HTTP {status_code}: {raw[:150]}", latency

    except urllib.error.HTTPError as e:
        latency = int((time.time() - start_t) * 1000)
        try:
            err_msg = e.read().decode("utf-8")[:200]
        except Exception:
            err_msg = str(e)
        return False, f"HTTP {e.code}: {err_msg}", latency
    except Exception as e:
        latency = int((time.time() - start_t) * 1000)
        return False, f"连接异常: {str(e)}", latency

def chat_completion(provider, model, messages, system_prompt=None, timeout=45):
    """统一向模型发送对话请求并返回生成的回复文本
    messages 格式: [{"role": "user"/"assistant", "content": "..."}]
    """
    base_url = (provider.get("base_url") or "").rstrip("/")
    api_key = provider.get("api_key") or ""
    api_format = provider.get("api_format") or "openai"

    ctx = ssl_context_for(provider)

    full_messages = []
    if system_prompt and api_format == "openai":
        full_messages.append({"role": "system", "content": system_prompt})
    full_messages.extend(messages)

    if api_format == "anthropic":
        url = f"{base_url}/messages" if not base_url.endswith("/messages") else base_url
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": "TongXunNote-AI/1.0"
        }
        body = {
            "model": model,
            "messages": full_messages,
            "max_tokens": 2048
        }
        if system_prompt:
            body["system"] = system_prompt
    else:
        url = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "TongXunNote-AI/1.0"
        }
        body = {
            "model": model,
            "messages": full_messages,
            "temperature": 0.7
        }

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        if api_format == "anthropic":
            content_list = res.get("content", [])
            reply = "".join([c.get("text", "") for c in content_list if c.get("type") == "text"])
            return reply
        else:
            choices = res.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content") or ""
            return ""
