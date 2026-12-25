"""Application settings, loaded from environment variables or a .env file. No secrets in code."""
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DEFAULT = "dev-only-change-me-not-for-production-use"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = Field("dev", description="dev | staging | prod")
    database_url: str = "postgresql+psycopg://agrimind:agrimind@localhost:5432/agrimind"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint: str = ""                    # empty = raw payloads on local disk (data/raw volume); set for MinIO/S3
    s3_bucket_raw: str = "agri-mind-raw"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    data_gov_in_api_key: str = ""
    comtrade_api_key: str = ""          # optional free key: higher limits than the public preview
    export_fx_usd_inr: float = 0.0      # optional: admin-set USD→INR rate to show export prices in ₹/qtl (0 = off)
    export_fx_date: str = ""            # date of that rate, shown next to it
    llm_provider: str = "none"          # none | anthropic | openai
    timezone: str = "Asia/Kolkata"
    allow_synthetic_data: bool = True   # must be False in prod

    # browsers: origins allowed to call the API (admin dashboard, Expo web). Comma-separated in env.
    cors_origins: str = "http://localhost:3001,http://localhost:8081"

    # auth & privacy
    jwt_secret: str = DEV_DEFAULT
    jwt_days: int = 30
    phone_pepper: str = DEV_DEFAULT     # HMAC key for phone lookup hashes and OTP hashes
    phone_enc_key: str = DEV_DEFAULT    # pgcrypto key for encrypted phone numbers
    consent_version: str = "2026-12-v3"   # v3: email + password login
    phone_login: bool = False             # old SMS-code login; off: accounts are email + password
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_max_per_phone_15min: int = 3

    # notifications
    notify_channel_push: str = "console"      # console | fcm
    notify_channel_sms: str = "console"       # console | twilio
    fcm_project_id: str = ""
    fcm_credentials_json: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_sms_from: str = ""
    twilio_whatsapp_from: str = ""

    @field_validator("export_fx_usd_inr", mode="before")
    @classmethod
    def _blank_is_zero(cls, v):          # "EXPORT_FX_USD_INR=" left blank in .env means "off"
        return 0.0 if v in ("", None) else v

    def validate_for_prod(self) -> list[str]:
        """Return a list of config problems that should block a production start."""
        problems = []
        if self.env == "prod":
            if self.allow_synthetic_data:
                problems.append("ALLOW_SYNTHETIC_DATA must be false in prod")
            if self.s3_endpoint and not self.s3_secret_key:
                problems.append("S3_SECRET_KEY missing (S3_ENDPOINT is set)")
            if "localhost" in self.cors_origins:
                problems.append("CORS_ORIGINS still allows localhost; set the admin dashboard's https origin")
            for name in ("jwt_secret", "phone_pepper", "phone_enc_key"):
                v = getattr(self, name)
                if v == DEV_DEFAULT or len(v) < 32:
                    problems.append(f"{name.upper()} must be set to a random value of 32+ characters")
            if self.notify_channel_push == "console":
                problems.append("NOTIFY_CHANNEL_PUSH is 'console' in prod")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
