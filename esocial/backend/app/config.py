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

        # auth: "ldap" = Windows user name and password checked against Active Directory, plus local accounts (as eFinance);
        # "entra" = Microsoft Entra ID; "dev" = a user picker (never in prod)
        self.auth_mode = os.getenv("AUTH_MODE", "dev")
        # Same names and meaning as eFinance's ad_* settings
        self.ad_enabled = _bool("AD_ENABLED", "0")                   # 0 = local accounts only, until Active Directory is set up
        self.ad_server = os.getenv("AD_SERVER", "")                  # one domain controller host name
        self.ad_use_ssl = _bool("AD_USE_SSL", "0")                   # 0 = port 389 with StartTLS before the bind; 1 = LDAPS
        self.ad_port = int(os.getenv("AD_PORT", "636" if self.ad_use_ssl else "389"))
        self.ad_ca_file = os.getenv("AD_CA_FILE", "")                # IT's CA certificate; empty = the server's own CA store
        self.ad_domain = os.getenv("AD_DOMAIN", "ihcis.local")       # users bind as <user name>@<domain>
        self.password_min = max(6, int(os.getenv("PASSWORD_MIN_LENGTH", "8")))  # for eSocial's own accounts
        self.login_max_fails = int(os.getenv("LOGIN_MAX_FAILS", "5"))
        self.login_lock_minutes = int(os.getenv("LOGIN_LOCK_MINUTES", "15"))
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
        # e-mail domains of the Organisation's own staff: these guests of an event also get a calendar invitation
        self.staff_domains = [d.strip().lower() for d in os.getenv("STAFF_MAIL_DOMAINS", "shso.org.cy").split(",") if d.strip()]
        # MAIL_MODE: smtp | graph (Microsoft Graph sendMail as the Entra application, as eFinance does) | outbox (store only)
        self.mail_mode = os.getenv("MAIL_MODE", "smtp" if self.smtp_host else "outbox")
        # Graph mail: same setting names as eFinance. Without its own values it uses the sign-in registration.
        self.graph_tenant = os.getenv("GRAPH_TENANT", "") or self.entra_tenant
        self.graph_client = os.getenv("GRAPH_CLIENT", "") or self.entra_client_id
        self.graph_secret = os.getenv("GRAPH_SECRET", "") or self.entra_client_secret
        self.graph_send_from = os.getenv("GRAPH_SEND_FROM", "") or self.mail_from
        # On the e-apps server Microsoft is reached directly; only the assistant goes through the proxy (as in eFinance).
        self.ms_use_proxy = _bool("MS_USE_PROXY", "0")
        self.ai_proxy = os.getenv("AI_PROXY", "")
        # Phase 2a, statistics straight from the networks. The key is a Meta system user's, read-only. Empty version = Meta's default.
        self.meta_token = os.getenv("META_TOKEN", "")
        self.meta_api_version = os.getenv("META_API_VERSION", "")
        self.net_proxy = os.getenv("NET_PROXY", "")  # proxy for calls to the networks; empty = the assistant's proxy
        # Spend straight from the Meta ad account. Off until the key carries the ads permission and a first read has been checked.
        self.meta_ads = _bool("META_ADS", "0")
        self.meta_ad_account = os.getenv("META_AD_ACCOUNT", "")  # the ad account's number, with or without "act_"
        # Phase 2b inbox (public comments only) and phase 3 listening (mentions and news). Nothing is written to a network.
        self.meta_collect = _bool("META_COLLECT", "0")  # bring comments and mentions from Meta; off until the link check passes
        self.patient_rights_email = os.getenv("PATIENT_RIGHTS_EMAIL", "")  # where a referral is sent; empty = recorded only
        self.tone_auto = _bool("TONE_AUTO", "1")  # the assistant rates the tone of new items; only the text is sent
        self.inbox_keep_months = int(os.getenv("INBOX_KEEP_MONTHS", "12"))  # answered and closed items are deleted after this
        # The Organisation and its hospitals, as the press writes them. Greek names in the two forms that turn up most (το / του).
        hosp = ["Μακάρειο Νοσοκομείο", "Μακαρείου Νοσοκομείου", "Νοσοκομείο Τροόδους", "Νοσοκομείου Τροόδους", "Νοσοκομείο Αθαλάσσας", "Νοσοκομείου Αθαλάσσας",
                "Νοσοκομείο Πόλεως Χρυσοχούς", "Νοσοκομείου Πόλεως Χρυσοχούς", "Νοσοκομείο Πόλης Χρυσοχούς"]
        hosp += [f"{a} {t}" for t in ("Λευκωσίας", "Λεμεσού", "Λάρνακας", "Πάφου", "Αμμοχώστου") for a in ("Γενικό Νοσοκομείο", "Γενικού Νοσοκομείου")]
        # Services with a name of their own, then subjects the Organisation is watched for. A subject is written with the
        # Organisation's name ("Παράπονα ΟΚΥπΥ") and is searched as: names the Organisation and is about that subject.
        own = ["Κέντρα Υγείας ΟΚΥπΥ", "Διεύθυνση Ψυχικής Υγείας ΟΚΥπΥ", "Δομές Ψυχικής Υγείας ΟΚΥπΥ", "Παράπονα ασθενών ΟΚΥπΥ"]
        subj = ["Πρωτοβάθμια Φροντίδα Υγείας", "Προσωπικοί Ιατροί", "Διακομιδές Ασθενών", "Ασθενοφόρα", "Κεντρική Διοίκηση", "Διοικητικό Συμβούλιο", "Πρόεδρος ΔΣ",
                "Γενικός Εκτελεστικός Διευθυντής", "Διεύθυνση", "Παράπονα", "Προϋπολογισμός", "Οικονομική Αυτονόμηση", "Έλλειμμα", "Ποιότητα Υπηρεσιών", "Ημερίδα",
                "Εγκαίνια", "Αναπτυξιακά Έργα", "ΤΑΕΠ", "Λοιμώξεις", "Φαρμακεία", "Φάρμακα", "Μη δικαιούχοι", "Αποζημίωση από ΟΑΥ", "Φαγητό", "Νοσηλευτές", "Καθαριότητα"]
        self.listen_keywords = os.getenv("LISTEN_KEYWORDS", ", ".join(["ΟΚΥπΥ", "OKYPY", "SHSO", "Οργανισμός Κρατικών Υπηρεσιών Υγείας"] + hosp + own + [s + " ΟΚΥπΥ" for s in subj]))
        # The spokesperson: daily media brief, alert on a negative item, own name watched in the news.
        self.spokesperson_name = os.getenv("SPOKESPERSON_NAME", "")
        self.spokesperson_email = os.getenv("SPOKESPERSON_EMAIL", "")
        self.brief_daily = _bool("BRIEF_DAILY", "0")
        self.brief_hour = int(os.getenv("BRIEF_HOUR", "8"))  # Cyprus time
        self.alert_negative = _bool("ALERT_NEGATIVE", "0")
        # Key calendar dates (the health days): remind editors and approvers that a post is due, this many days ahead.
        self.keydate_remind = _bool("KEYDATE_REMIND", "1")
        self.board_note = _bool("BOARD_NOTE", "1")  # draft the weekly note to the Board by itself
        self.board_note_day = int(os.getenv("BOARD_NOTE_DAY", "3"))  # 0 = Monday ... 3 = Thursday
        self.board_note_hour = int(os.getenv("BOARD_NOTE_HOUR", "8"))  # Cyprus time; the Press Office sends it by 12:00
        self.keydate_days = os.getenv("KEYDATE_DAYS", "7,2")
        self.weekly_summary = _bool("WEEKLY_SUMMARY", "0")
        self.weekly_summary_to = os.getenv("WEEKLY_SUMMARY_TO", "")  # management addresses, comma separated
        # Only news about Cyprus: an article is kept when its outlet is Cypriot, or its text names the Organisation or a place in Cyprus.
        self.listen_cyprus_only = _bool("LISTEN_CYPRUS_ONLY", "1")
        self.listen_relevant = os.getenv("LISTEN_RELEVANT", "1") == "1"   # a search result is kept only when its headline is about health care or the Organisation
        self.listen_tv_sites = os.getenv("LISTEN_TV_SITES", "1") == "1"   # one more search, on the TV channels' own news sites
        self.listen_outlets = os.getenv("LISTEN_OUTLETS", "philenews.com, sigmalive.com, politis.com.cy, reporter.com.cy, cyprustimes.com, alphanews.live, omegalive.com.cy, "
                                        "kathimerini.com.cy, cyprus-mail.com, tothemaonline.com, 24h.com.cy, offsite.com.cy, stockwatch.com.cy, brief.com.cy, dialogos.com.cy, "
                                        "haravgi.com.cy, cna.org.cy, rik.cy, ant1live.com, newsbomb.com.cy, in-cyprus.com, financialmirror.com, pafospress.com, famagusta.news, "
                                        "larnakaonline.com.cy, limassoltoday.com.cy, nomisma.com.cy, typos.com.cy, tvonenews.com.cy, cyprusnews.live")
        self.listen_read_pages = os.getenv("LISTEN_READ_PAGES", "true").lower() != "false"   # read the article when a feed gives the headline only
        self.listen_topics = os.getenv("LISTEN_TOPICS", "ΓεΣΥ, ΤΑΕΠ, απεργία, λίστες αναμονής, προσλήψεις, Προσωπικοί Ιατροί, Κέντρα Υγείας, Ψυχικής Υγείας, Ασθενοφόρα, Διακομιδές, "
                                       "Διοικητικό Συμβούλιο, Εκτελεστικός Διευθυντής, Παράπονα, Προϋπολογισμός, Αυτονόμηση, Έλλειμμα, Ποιότητα, Ημερίδα, Εγκαίνια, Αναπτυξιακά, "
                                       "Λοιμώξεις, Φαρμακεία, Φάρμακα, Δικαιούχοι, ΟΑΥ, Φαγητό, Νοσηλευτές, Καθαριότητα")  # filters on the listening screen
        self.listen_feeds = os.getenv("LISTEN_FEEDS", "https://news.google.com/rss/search?q=%22%CE%9F%CE%9A%CE%A5%CF%80%CE%A5%22&hl=el&gl=CY&ceid=CY:el")
        # eArchive: records are pushed to its ingest API on the same server. Empty address = nothing is sent.
        self.earchive_url = os.getenv("EARCHIVE_INGEST_URL", "")
        self.earchive_token = os.getenv("EARCHIVE_TOKEN", "")
        self.earchive_category = os.getenv("EARCHIVE_CATEGORY", "Εγκύκλιοι")  # eArchive keeps every eSocial record 10 years, whatever the category
        self.earchive_site = os.getenv("EARCHIVE_SITE", "HQ")                 # eArchive maps HQ to the social-media folder in registry ΚΔ
        self.earchive_sender = os.getenv("EARCHIVE_SENDER", "Γραφείο Επικοινωνίας ΟΚΥπΥ")
        # OneDrive / SharePoint file picker: needs Entra sign-in and the delegated permission Files.Read.All
        self.cloud_files = _bool("CLOUD_FILES", "0") and self.auth_mode == "entra"

        # Teams: an incoming webhook address for the Marketing channel. Empty = no Teams notices.
        self.teams_webhook = os.getenv("TEAMS_WEBHOOK_URL", "")

        # writing assistant: without GATEWAY_URL a built-in stub answers
        self.gateway_key = os.getenv("CLAUDE_GATEWAY_KEY", "")
        # As eFinance: the Anthropic API is called directly (through HTTPS_PROXY). A gateway address replaces it if one exists.
        self.gateway_url = (os.getenv("CLAUDE_GATEWAY_URL", "") or ("https://api.anthropic.com" if self.gateway_key else "")).rstrip("/")
        self.gateway_model = os.getenv("CLAUDE_GATEWAY_MODEL", "claude-sonnet-5")

        if self.env == "prod":
            if self.auth_mode not in ("ldap", "entra"):
                raise RuntimeError("AUTH_MODE must be 'ldap' or 'entra' in production")
            if self.secret_key == "dev-only-change-me":
                raise RuntimeError("Set SECRET_KEY in production")


settings = Settings()
