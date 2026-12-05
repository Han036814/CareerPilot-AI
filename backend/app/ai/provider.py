"""OpenAI-compatible LLM provider (Alibaba Cloud DashScope / 百炼)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.ai.base import BaseLLMProvider, LLMNotConfiguredError
from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMCallError(RuntimeError):
    """Remote model call failed after being configured."""

    def __init__(self, message: str, *, status_code: int | None = None, body: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.body = body


class EnvLLMProvider(BaseLLMProvider):
    """Calls OpenAI-compatible Chat Completions (DashScope compatible-mode)."""

    def is_configured(self) -> bool:
        return settings.llm_configured

    @property
    def model(self) -> str:
        return (settings.llm_model or "qwen-plus").strip() or "qwen-plus"

    @property
    def provider_name(self) -> str:
        return (settings.llm_provider or "dashscope").strip() or "dashscope"

    @property
    def base_url(self) -> str:
        raw = (settings.llm_base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1").strip()
        return raw.rstrip("/")

    def generate(self, prompt: str, **kwargs: Any) -> str:
        system = kwargs.get("system") or "你是 CareerPilot AI 求职助手，回答专业、具体、可执行，使用简体中文。"
        messages = kwargs.get("messages")
        if not messages:
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ]
        result = self.chat(
            messages=messages,
            temperature=kwargs.get("temperature", 0.3),
            max_tokens=kwargs.get("max_tokens", 2048),
            usage_meta=kwargs.get("usage_meta"),
        )
        return result["content"]

    def chat(
        self,
        *,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        response_format: dict[str, Any] | None = None,
        usage_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured():
            raise LLMNotConfiguredError()

        started = time.perf_counter()
        model_name = self.model
        try:
            result = self._chat_remote(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
            )
            self._record_usage(
                usage_meta,
                model=str(result.get("model") or model_name),
                tokens=int(result.get("token_usage") or 0),
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="成功",
            )
            return result
        except LLMNotConfiguredError:
            # No cloud call; do not bill.
            raise
        except LLMCallError:
            self._record_usage(
                usage_meta,
                model=model_name,
                tokens=0,
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="失败",
            )
            raise
        except Exception:
            self._record_usage(
                usage_meta,
                model=model_name,
                tokens=0,
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="失败",
            )
            raise

    def _chat_remote(
        self,
        *,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, Any] | None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.llm_api_key.strip()}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        timeout = float(getattr(settings, "llm_timeout_seconds", 60) or 60)
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMCallError(f"大模型请求超时（{timeout}s）") from exc
        except httpx.HTTPError as exc:
            raise LLMCallError(f"大模型网络错误：{exc}") from exc

        text = resp.text
        if resp.status_code >= 400:
            logger.warning("LLM HTTP %s: %s", resp.status_code, text[:500])
            raise LLMCallError(
                f"大模型调用失败（HTTP {resp.status_code}）：{_short_error(text)}",
                status_code=resp.status_code,
                body=text,
            )

        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise LLMCallError("大模型返回非 JSON 响应") from exc

        try:
            choice = data["choices"][0]["message"]
            content = (choice.get("content") or "").strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMCallError(f"大模型响应格式异常：{_short_error(str(data)[:400])}") from exc

        if not content:
            raise LLMCallError("大模型返回空内容")

        usage = data.get("usage") or {}
        tokens = int(usage.get("total_tokens") or 0)
        return {
            "content": content,
            "model": data.get("model") or self.model,
            "provider": self.provider_name,
            "token_usage": tokens,
            "raw": data,
        }

    @staticmethod
    def _record_usage(
        usage_meta: dict[str, Any] | None,
        *,
        model: str,
        tokens: int,
        latency_ms: int,
        status: str,
    ) -> None:
        if not usage_meta:
            return
        try:
            user_id = usage_meta.get("user_id")
            feature = str(usage_meta.get("feature") or "unknown")
            if user_id is None:
                return
            from app.services.usage import record_ai_usage

            record_ai_usage(
                user_id=int(user_id),
                feature=feature,
                model=model,
                tokens=tokens,
                latency_ms=latency_ms,
                status=status,
            )
        except Exception:  # noqa: BLE001
            logger.warning("usage_meta recording wrapper failed", exc_info=True)


def _short_error(text: str) -> str:
    t = (text or "").strip().replace("\n", " ")
    return t[:280] if t else "无详情"


def get_llm_provider() -> EnvLLMProvider:
    return EnvLLMProvider()
