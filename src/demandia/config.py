"""Configuration lue dans les variables d'environnement (voir .env.example)."""
import os
from dataclasses import dataclass

DEV_SECRET = "dev-secret-change-me-dev-secret-change-me"


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    redis_url: str | None
    secret_key: str
    token_minutes: int
    upload_dir: str
    app_url: str
    smtp_host: str | None
    smtp_port: int
    smtp_user: str | None
    smtp_password: str | None
    smtp_from: str

    def validate(self) -> None:
        if self.env == "prod" and self.secret_key == DEV_SECRET:
            raise RuntimeError("SECRET_KEY doit être défini en production.")


def get_settings() -> Settings:
    e = os.environ.get
    return Settings(
        env=e("DEMANDIA_ENV", "dev"),
        database_url=e("DATABASE_URL", "sqlite:///data/demandia.db"),
        redis_url=e("REDIS_URL") or None,
        secret_key=e("SECRET_KEY", DEV_SECRET),
        token_minutes=int(e("TOKEN_MINUTES", "720")),
        upload_dir=e("UPLOAD_DIR", "data/uploads"),
        app_url=e("APP_URL", "http://localhost:5173").rstrip("/"),
        smtp_host=e("SMTP_HOST") or None,
        smtp_port=int(e("SMTP_PORT", "587")),
        smtp_user=e("SMTP_USER") or None,
        smtp_password=e("SMTP_PASSWORD") or None,
        smtp_from=e("SMTP_FROM", "DemandIA <no-reply@demandia.local>"),
    )
