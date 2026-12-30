// Node.js 18+。只发送白名单内的计量字段，流式响应传入最终合计一次。
import { randomUUID } from "node:crypto";
export function event(
  response,
  {
    agent,
    provider,
    project = "",
    session_id = "",
    id,
    model,
    timestamp,
    cost_usd,
    latency_ms,
    role = "main",
  },
) {
  const raw = response.usage ?? response.usageMetadata ?? {};
  const allowed =
    "input_tokens output_tokens prompt_tokens completion_tokens cached_input_tokens cache_read_input_tokens cache_creation_input_tokens cache_write_input_tokens reasoning_output_tokens total_tokens promptTokenCount cachedContentTokenCount toolUsePromptTokenCount thoughtsTokenCount candidatesTokenCount totalTokenCount".split(
      " ",
    );
  const usage = Object.fromEntries(
    allowed.filter((k) => raw[k] != null).map((k) => [k, raw[k]]),
  );
  for (const name of [
    "input_tokens_details",
    "prompt_tokens_details",
    "completion_tokens_details",
    "output_tokens_details",
  ]) {
    const key =
      name.startsWith("input") || name.startsWith("prompt")
        ? "cached_tokens"
        : "reasoning_tokens";
    if (raw[name]?.[key] != null) usage[name] = { [key]: raw[name][key] };
  }
  return {
    id: id ?? response.id ?? response.responseId ?? randomUUID(),
    timestamp:
      timestamp ??
      response.created ??
      response.created_at ??
      Math.floor(Date.now() / 1000),
    agent,
    provider,
    project,
    session_id,
    role,
    model: model ?? response.model ?? response.modelVersion ?? "未知模型",
    usage,
    cost_usd,
    latency_ms,
  };
}
export async function send(
  payload,
  { token = process.env.AGENT_USAGE_TOKEN, port = 43821, quota = false } = {},
) {
  if (!Number.isInteger(port) || port < 1 || port > 65535 || !token)
    throw Error("检查端口和写入令牌");
  const r = await fetch(
    "http://127.0.0.1:" + port + "/v1/" + (quota ? "quota" : "events"),
    {
      method: "POST",
      redirect: "error",
      signal: AbortSignal.timeout(3000),
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
  if (!r.ok) throw Error("Agent Usage HTTP " + r.status);
  return r.json();
}
