"""Settings come from environment variables (see deploy/epulse.env.example). No secrets in code.
Same names and meaning as eSocial and eFinance wherever a setting exists in both."""
import os


def _bool(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).lower() in ("1", "true", "yes")


class Settings:
    def __init__(self) -> None:
        self.env = os.getenv("EPULSE_ENV", "dev")  # dev | qa | prod
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./epulse.db")
        self.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")
        self.public_url = os.getenv("PUBLIC_URL", "http://localhost:5173").rstrip("/")
        self.timezone = os.getenv("EPULSE_TZ", "Asia/Nicosia")
        self.site_url = os.getenv("SITE_URL", "https://www.shso.org.cy").rstrip("/")

        # sign-in: "ldap" = user name and password (local accounts, plus Active Directory when AD_ENABLED=1); "dev" = user picker
        self.auth_mode = os.getenv("AUTH_MODE", "dev")
        self.ad_enabled = _bool("AD_ENABLED", "0")
        self.ad_server = os.getenv("AD_SERVER", "")
        self.ad_use_ssl = _bool("AD_USE_SSL", "0")
        self.ad_port = int(os.getenv("AD_PORT", "636" if self.ad_use_ssl else "389"))
        self.ad_ca_file = os.getenv("AD_CA_FILE", "")
        self.ad_domain = os.getenv("AD_DOMAIN", "ihcis.local")
        self.password_min = max(6, int(os.getenv("PASSWORD_MIN_LENGTH", "8")))
        self.login_max_fails = int(os.getenv("LOGIN_MAX_FAILS", "5"))
        self.login_lock_minutes = int(os.getenv("LOGIN_LOCK_MINUTES", "15"))
        self.session_hours = int(os.getenv("SESSION_HOURS", "8"))
        self.cookie_secure = _bool("COOKIE_SECURE", "0" if self.env == "dev" else "1")

        # Outbound calls. Services on the e-apps server do not inherit the proxy, so it is named here.
        self.https_proxy = os.getenv("HTTPS_PROXY", "")      # Google, Meta and the public website
        self.ai_proxy = os.getenv("AI_PROXY", "")            # the assistant only, as eFinance
        self.gateway_key = os.getenv("CLAUDE_GATEWAY_KEY", "")
        self.gateway_url = (os.getenv("CLAUDE_GATEWAY_URL", "") or ("https://api.anthropic.com" if self.gateway_key else "")).rstrip("/")
        self.gateway_model = os.getenv("CLAUDE_GATEWAY_MODEL", "claude-sonnet-5")

        # Data kept: daily aggregates only. Rows older than this many months are deleted by the nightly job (0 = keep).
        self.retention_months = int(os.getenv("RETENTION_MONTHS", "60"))
        self.backup_dir = os.getenv("BACKUP_DIR", "/var/backups/epulse")

        if self.env == "prod":
            if self.auth_mode != "ldap":
                raise RuntimeError("AUTH_MODE must be 'ldap' in production")
            if self.secret_key == "dev-only-change-me":
                raise RuntimeError("Set SECRET_KEY in production")


settings = Settings()
