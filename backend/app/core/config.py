from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CareerPilot AI"
    app_env: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"

    host: str = "127.0.0.1"
    port: int = 8001

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "root"
    mysql_database: str = "careerpilot_ai"

    jwt_secret_key: str = Field(default="change-me")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    cors_origins: str = "http://127.0.0.1:5175,http://localhost:5175"

    llm_api_key: str = ""
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_model: str = "qwen-plus"
    llm_provider: str = "dashscope"
    llm_timeout_seconds: int = 60
    llm_fallback_to_rules: bool = True

    # DashScope ASR（语音识别）。未配置时回退使用 LLM_API_KEY，勿打印 Key。
    dashscope_asr_api_key: str = ""
    dashscope_asr_model: str = "paraformer-realtime-v2"
    asr_timeout_seconds: int = 60
    asr_max_audio_mb: int = 20

    upload_dir: str = str(ROOT_DIR / "uploads" / "resumes")
    max_resume_size_mb: int = 10

    frontend_base_url: str = "http://127.0.0.1:5175"
    oauth_frontend_callback: str = "http://127.0.0.1:5175/oauth/callback"

    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    wechat_redirect_uri: str = "http://127.0.0.1:8001/api/v1/auth/oauth/wechat/callback"

    qq_app_id: str = ""
    qq_app_key: str = ""
    qq_redirect_uri: str = "http://127.0.0.1:8001/api/v1/auth/oauth/qq/callback"

    # When real WeChat/QQ AppID is missing, allow demo OAuth → demo account login.
    oauth_demo_mode: bool = True
    oauth_demo_email: str = "zhang.yuhang@qq.com"

    smtp_host: str = "smtp.qq.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_auth_code: str = ""
    email_from_name: str = "CareerPilot AI"

    admin_register_code: str = ""

    aliyun_sms_access_key_id: str = ""
    aliyun_sms_access_key_secret: str = ""
    aliyun_sms_sign_name: str = ""
    aliyun_sms_template_code: str = ""

    @property
    def max_resume_bytes(self) -> int:
        return self.max_resume_size_mb * 1024 * 1024

    @property
    def email_code_configured(self) -> bool:
        return bool(self.smtp_user.strip() and self.smtp_auth_code.strip())

    @property
    def aliyun_sms_configured(self) -> bool:
        return bool(
            self.aliyun_sms_access_key_id.strip()
            and self.aliyun_sms_access_key_secret.strip()
            and self.aliyun_sms_sign_name.strip()
            and self.aliyun_sms_template_code.strip()
        )

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_api_key.strip())

    @property
    def asr_api_key(self) -> str:
        """Prefer DASHSCOPE_ASR_API_KEY; fall back to LLM_API_KEY. Never log the value."""
        dedicated = (self.dashscope_asr_api_key or "").strip()
        if dedicated:
            return dedicated
        return (self.llm_api_key or "").strip()

    @property
    def asr_configured(self) -> bool:
        return bool(self.asr_api_key)

    @property
    def asr_model(self) -> str:
        return (self.dashscope_asr_model or "paraformer-realtime-v2").strip() or "paraformer-realtime-v2"

    @property
    def max_asr_audio_bytes(self) -> int:
        return max(1, int(self.asr_max_audio_mb or 20)) * 1024 * 1024

    @property
    def wechat_oauth_configured(self) -> bool:
        return bool(self.wechat_app_id.strip() and self.wechat_app_secret.strip())

    @property
    def qq_oauth_configured(self) -> bool:
        return bool(self.qq_app_id.strip() and self.qq_app_key.strip())

    @property
    def wechat_login_available(self) -> bool:
        return self.wechat_oauth_configured or self.oauth_demo_mode

    @property
    def qq_login_available(self) -> bool:
        return self.qq_oauth_configured or self.oauth_demo_mode

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            f"?charset=utf8mb4"
        )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
