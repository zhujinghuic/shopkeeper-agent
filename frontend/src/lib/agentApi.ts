/**
 * 智能体接口客户端
 * 封装后端 SSE 流式接口请求与事件解析逻辑
 *
 * 统一走 /api/ask，模式由用户显式选择，前端传什么后端就走什么：
 *   mode=query     单链路问数（一次 SQL，秒级返回）
 *   mode=analysis  多步分析（多次取数，通常 1~2 分钟）
 * 两条路返回同一种 SSE 包装，解析逻辑完全复用。
 */
import type { AgentEvent, AskMode } from "../types/agent";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

type QueryOptions = {
  signal?: AbortSignal;
  onEvent: (event: AgentEvent) => void;
};

export async function streamQuery(
  query: string,
  sessionId: string,
  mode: AskMode,
  options: QueryOptions,
) {
  const response = await fetch(`${API_BASE_URL}/api/ask`, {
    // 旧入口保留：只跑单链路问数，不做模式分发，回滚时把上面一行换成它即可
    // const response = await fetch(`${API_BASE_URL}/api/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    // session_id 让后端能把这一轮接到同一会话的历史上；
    // mode 决定走单链路还是多步分析，后端不再自己猜
    body: JSON.stringify({ query, session_id: sessionId, mode }),
    signal: options.signal,
  });

  if (!response.ok) {
    throw new Error(`接口请求失败：HTTP ${response.status}`);
  }

  if (!response.body) {
    throw new Error("浏览器未返回可读取的流式响应。");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split(/\n\n/);
    buffer = chunks.pop() ?? "";

    for (const chunk of chunks) {
      const event = parseSseChunk(chunk);
      if (event) {
        options.onEvent(event);
      }
    }
  }

  buffer += decoder.decode();
  const tail = parseSseChunk(buffer);
  if (tail) {
    options.onEvent(tail);
  }
}

function parseSseChunk(chunk: string): AgentEvent | null {
  const payload = chunk
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.replace(/^data:\s?/, ""))
    .join("\n")
    .trim();

  if (!payload) return null;

  try {
    return JSON.parse(payload) as AgentEvent;
  } catch {
    return {
      type: "error",
      message: `无法解析后端事件：${payload}`,
    };
  }
}
