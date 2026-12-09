import time
from typing import Any
import tiktoken
from openai import OpenAI
from src.config import LLM_API_KEY, LLM_BASE_URL, MODEL_PRICING_PER_1M, PRIMARY_MODEL


def estimate_tokens(text: str) -> int:
    try:
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, len(text) // 4)


class LLMClient:
    def __init__(self, model: str = PRIMARY_MODEL, base_url: str = LLM_BASE_URL, api_key: str = LLM_API_KEY):
        self.model = model
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def chat_json(
        self, messages: list[dict[str, str]], temperature: float = 0.0, max_tokens: int = 600
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        content = resp.choices[0].message.content or "{}"
        usage = resp.usage
        in_tok = usage.prompt_tokens if usage else sum(estimate_tokens(m["content"]) for m in messages)
        out_tok = usage.completion_tokens if usage else estimate_tokens(content)

        pricing = MODEL_PRICING_PER_1M.get(self.model, {"input": 0.15, "output": 0.60})
        cost_usd = round((in_tok * pricing["input"] + out_tok * pricing["output"]) / 1_000_000, 6)

        return {
            "content": content,
            "model": self.model,
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
            "latency_ms": latency_ms,
            "cost_usd": cost_usd,
        }
