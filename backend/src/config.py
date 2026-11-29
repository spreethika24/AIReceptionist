from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of truth for configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    clinic_name: str = "Demo Clinic"
    # Public HTTPS URL (ngrok) so Vapi can reach our webhooks/tools
    public_base_url: str = ""

    openai_api_key: str = Field(default="", description="OpenAI API key")
    openai_model: str = "gpt-4o"

    # "openai" or "groq"
    llm_provider: str = "openai"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    vapi_api_key: str = ""
    vapi_public_key: str = ""  # browser Web SDK (safe for frontend)
    # Shared secret Vapi sends as X-Vapi-Secret; empty = webhook auth disabled (local dev)
    vapi_webhook_secret: str = ""
    vapi_assistant_id: str = ""
    vapi_phone_number_id: str = ""
    # False = transient assistant (recommended for local/ngrok)
    vapi_use_saved_assistant: bool = False

    google_service_account_path: str = "./credentials/google-service-account.json"
    google_calendar_id: str = "primary"
    google_sheet_id: str = ""

    clinic_open_hour: int = 9
    clinic_close_hour: int = 20
    appointment_duration_minutes: int = 30

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key.strip())

    @property
    def use_groq(self) -> bool:
        return self.llm_provider.strip().lower() == "groq"

    @property
    def has_llm(self) -> bool:
        return bool(self.groq_api_key.strip()) if self.use_groq else self.has_openai

    @property
    def llm_model(self) -> str:
        return self.groq_model if self.use_groq else self.openai_model

    @property
    def has_vapi(self) -> bool:
        # Phone number required only for PSTN outbound
        return bool(self.vapi_api_key and self.vapi_phone_number_id)

    @property
    def has_vapi_web(self) -> bool:
        """Browser voice — needs public key + webhook URL (no phone number)."""
        return bool(self.vapi_public_key.strip() and self.public_base_url.strip())


@lru_cache
def get_settings() -> Settings:
    """Cached singleton — load .env once, reuse everywhere."""
    return Settings()

settings = get_settings()
