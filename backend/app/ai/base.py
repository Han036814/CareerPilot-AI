from abc import ABC, abstractmethod
from typing import Any


class LLMNotConfiguredError(RuntimeError):
    """Raised when LLM API key / provider is not configured."""

    def __init__(self, message: str = "AI 分析服务尚未配置，请先在环境变量中设置 LLM_API_KEY。"):
        super().__init__(message)
        self.message = message


class BaseLLMProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def generate(self, prompt: str, **kwargs: Any) -> str:
        """Call the remote model. Must not return fabricated success content when unconfigured."""
        raise NotImplementedError
