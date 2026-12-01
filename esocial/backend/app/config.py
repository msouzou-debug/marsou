"""Settings come from environment variables (see .env.example). No secrets in code."""
import json
import os


def _bool(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).lower() in ("1", "true", "yes")


class Settings:
    def __init__(self) -> None:
        self.env = os.getenv("ESOCIAL_ENV", "dev")  # dev | qa | prod
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./esocial.db")
        self.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")
        self.public_url = os.getenv("PUBLIC_URL", "http://localhost:5173").rstrip("/")
        self.timezone = os.getenv("ESOCIAL_TZ", "Asia/Nicosia")

        # auth: "dev" shows a user picker (never in prod), "entra" uses Microsoft Entra ID
        self.auth_mode = os.getenv("AUTH_MODE", "dev")
        self.entra_tenant = os.getenv("ENTRA_TENANT_ID", "")
        self.entra_client_id = os.getenv("ENTRA_CLIENT_ID", "")
        self.entra_client_secret = os.getenv("ENTRA_CLIENT_SECRET", "")
        # optional {"<group object id or name>": "editor" | "contrib:lca" | ...}
        self.entra_group_map = json.loads(os.getenv("ENTRA_GROUP_MAP", "{}"))
        self.session_hours = int(os.getenv("SESSION_HOURS", "8"))
        # The session cookie is HTTPS-only outside dev. COOKIE_SECURE=0 allows plain HTTP on the internal network.
        self.cookie_secure = _bool("COOKIE_SECURE", "0" if os.getenv("ESOCIAL_ENV", "dev") == "dev" else "1")

        # storage: "local" (folder) or "s3" (MinIO)
        self.storage = os.getenv("STORAGE", "local")
        self.storage_dir = os.getenv("STORAGE_DIR", "./media")
        self.s3_endpoint = os.getenv("S3_ENDPOINT", "")
        self.s3_access_key = os.getenv("S3_ACCESS_KEY", "")
        self.s3_secret_key = os.getenv("S3_SECRET_KEY", "")
        self.s3_bucket = os.getenv("S3_BUCKET", "esocial")
        self.max_file_bytes = int(os.getenv("MAX_FILE_BYTES", str(4_000_000_000)))  # 4 GB, decided 26/11/2026

        # e-mail: without SMTP_HOST messages only go to the email_outbox table
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "25"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.smtp_starttls = _bool("SMTP_STARTTLS")
        self.mail_from = os.getenv("MAIL_FROM", "esocial@shso.org.cy")

        # Teams: an incoming webhook address for the Marketing channel. Empty = no Teams notices.
        self.teams_webhook = os.getenv("TEAMS_WEBHOOK_URL", "")

        # writing assistant: without GATEWAY_URL a built-in stub answers
        self.gateway_url = os.getenv("CLAUDE_GATEWAY_URL", "").rstrip("/")
        self.gateway_key = os.getenv("CLAUDE_GATEWAY_KEY", "")
        self.gateway_model = os.getenv("CLAUDE_GATEWAY_MODEL", "claude-sonnet-5-5")

        if self.env == "prod":
            if self.auth_mode != "entra":
                raise RuntimeError("AUTH_MODE must be 'entra' in production")
            if self.secret_key == "dev-only-change-me":
                raise RuntimeError("Set SECRET_KEY in production")


settings = Settings()
