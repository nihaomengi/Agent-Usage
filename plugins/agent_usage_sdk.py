"""只提取响应的计量字段，上报到本机 Agent Usage。不会代理提示词和模型请求。"""

import json
import os
import time
import urllib.request
import uuid


def event(
    response,
    *,
    agent,
    provider,
    session_id="",
    project="",
    event_id=None,
    model=None,
    timestamp=None,
    cost_usd=None,
    latency_ms=None,
    role="main",
):
    # Antigravity SDK 的 ChatResponse 可能是数据类，只取本轮 usage_metadata。
    if hasattr(response, "usage_metadata") and not hasattr(response, "model_dump"):
        response = {"usage_metadata": response.usage_metadata}
    if hasattr(response, "model_dump"):
        response = response.model_dump(exclude_none=True)
    raw = (
        response.get("usage")
        or response.get("usageMetadata")
        or response.get("usage_metadata")
        or {}
    )
    if not isinstance(raw, dict):
        raw = {
            k: getattr(raw, k, None)
            for k in (
                "prompt_token_count",
                "cached_content_token_count",
                "candidates_token_count",
                "thoughts_token_count",
                "total_token_count",
                "tool_use_prompt_token_count",
            )
        }
    allowed = (
        "input_tokens",
        "output_tokens",
        "prompt_tokens",
        "prompt_cache_hit_tokens",
        "prompt_cache_miss_tokens",
        "completion_tokens",
        "cached_input_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "cache_write_input_tokens",
        "reasoning_output_tokens",
        "total_tokens",
        "promptTokenCount",
        "cachedContentTokenCount",
        "toolUsePromptTokenCount",
        "thoughtsTokenCount",
        "candidatesTokenCount",
        "totalTokenCount",
        "input_token_count",
        "prompt_token_count",
        "cached_content_token_count",
        "candidates_token_count",
        "thoughts_token_count",
        "total_token_count",
        "tool_use_prompt_token_count",
        "thinking_tokens",
        "cache_read_tokens",
    )
    usage = {k: raw[k] for k in allowed if raw.get(k) is not None}
    for k, item in (
        ("input_tokens_details", "cached_tokens"),
        ("prompt_tokens_details", "cached_tokens"),
        ("completion_tokens_details", "reasoning_tokens"),
        ("output_tokens_details", "reasoning_tokens"),
    ):
        if (raw.get(k) or {}).get(item) is not None:
            usage[k] = {item: raw[k][item]}
    # Qoder 可能只上报积分。明确限定客户端，避免把任意平台的 credits 当作同一种单位。
    points = raw.get("credits") if agent in ("Qoder", "TRAE") else None
    return dict(
        **(
            {"agent_credit": points}
            if points is not None and isinstance(points, (int, float))
            else {}
        ),
        id=event_id
        or response.get("id")
        or response.get("responseId")
        or response.get("response_id")
        or str(uuid.uuid4()),
        agent=agent,
        provider=provider,
        session_id=session_id,
        project=project,
        timestamp=timestamp
        or response.get("created")
        or response.get("created_at")
        or int(time.time()),
        model=model
        or response.get("model")
        or response.get("modelVersion")
        or response.get("model_version")
        or "未知模型",
        usage=usage,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        role=role,
    )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def send(payload, *, token=None, port=43821, quota=False, timeout=3):
    """网络失败时调用方可重试同一 payload。账本按 agent、provider、id 去重。"""
    url = f"http://127.0.0.1:{int(port)}/v1/" + ("quota" if quota else "events")
    secret = token or os.environ["AGENT_USAGE_TOKEN"]
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + secret,
            "Content-Type": "application/json",
        },
    )
    with client.open(request, timeout=timeout) as r:
        return json.load(r)
