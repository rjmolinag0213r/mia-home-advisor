"""Project settings. Values come from .env (copy .env.example) or environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


# Values this module copied from .env into os.environ, so a reload can refresh them after .env is edited
# without clobbering a value someone set from outside (the shell, a test, a hosting platform).
_FROM_DOTENV: dict[str, str] = {}


def _load_dotenv(path: Path, override: bool = False) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            k, v = key.strip(), value.strip().strip('"').strip("'")
            current = os.environ.get(k)
            # Set it if unset; on reload, refresh it only if it still holds the value .env gave it earlier.
            if current is None or (override and k in _FROM_DOTENV and current == _FROM_DOTENV[k]):
                os.environ[k] = v
                _FROM_DOTENV[k] = v


_load_dotenv(ROOT / ".env")

_data = Path(os.environ.get("DATA_DIR") or "data").expanduser()
DATA_DIR = _data if _data.is_absolute() else ROOT / _data
MANIFEST = ROOT / "manifest" / "sources.json"
MANIFEST_SCHEMA = ROOT / "manifest" / "sources.schema.json"
GOLDEN_QA = ROOT / "audit" / "golden_qa.json"
FIXTURES = ROOT / "audit" / "fixtures" / "poisoned.json"

# "none" (BM25 only), "local:<sentence-transformers model>" or "api:<embedding model>"
EMBED_MODEL = os.environ.get("EMBED_MODEL") or "none"

GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
# Google's alias for the current Flash model (gemini-2.5-flash was retired for new keys in 2026).
DEFAULT_GEMINI_MODEL = "gemini-flash-latest"
# Gemini "thinking" level for chat calls: low keeps short replies from coming back empty (none | low | high).
GEMINI_REASONING_EFFORT = os.environ.get("GEMINI_REASONING_EFFORT") or "low"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
GOOGLE_SEARCH_ENABLED = (os.environ.get("GOOGLE_SEARCH_ENABLED") or "true").lower() in ("1", "true", "yes")

# Any OpenAI-compatible /chat/completions endpoint (auto-uses Google Gemini if GEMINI_API_KEY is set).
LLM_BASE_URL = (os.environ.get("LLM_BASE_URL") or (GEMINI_OPENAI_BASE_URL if GEMINI_API_KEY else "")).rstrip("/")
LLM_API_KEY = os.environ.get("LLM_API_KEY") or GEMINI_API_KEY or ""
LLM_MODEL = os.environ.get("LLM_MODEL") or (DEFAULT_GEMINI_MODEL if GEMINI_API_KEY else "")

USER_AGENT = os.environ.get("USER_AGENT") or "MiamiAdvisorClassProject/0.1 (educational use)"
BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY") or ""
ALERT_EMAIL_TO = os.environ.get("ALERT_EMAIL_TO") or ""
SMTP_HOST = os.environ.get("SMTP_HOST") or ""
SMTP_PORT = int(os.environ.get("SMTP_PORT") or "587")

# Umami Privacy-First Analytics (optional cloud or self-hosted)
UMAMI_SCRIPT_URL = os.environ.get("UMAMI_SCRIPT_URL") or "https://cloud.umami.is/script.js"
UMAMI_WEBSITE_ID = os.environ.get("UMAMI_WEBSITE_ID") or ""

# Optional: protects Settings / review queue / pipeline endpoints (header X-Admin-Token).
# Empty = those endpoints only answer requests from this computer.
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN") or ""

# Public web address(es) this server answers to, comma-separated (e.g. "mia.example.com,.trycloudflare.com";
# a leading dot allows every sub-address).
# Needed when MIA runs behind a tunnel or hosting proxy so phones can reach it over HTTPS.
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS") or ""


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


# Max questions / lookups per visitor per minute on a public deployment (protects the Gemini quota). 0 = off.
RATE_LIMIT_PER_MIN = _int_env("RATE_LIMIT_PER_MIN", 20)

# Property photo lookup (advisor/parcels.py).
#   auto   = local if data/demo_parcels.geojson.gz exists, else sample (default)
#   local  = real county records for the demo area (python run_pipeline.py --demo-parcels; works offline)
#   sample = hand-made demo lots in sources_local/sample_parcels.geojson (works offline; labeled SAMPLE)
#   live   = Miami-Dade "Property Boundary View" open-data layer, queried per lookup (needs internet)
PARCEL_PROVIDER = (os.environ.get("PARCEL_PROVIDER") or "auto").lower()
# Optional: the layer's query URL (.../FeatureServer/0). Empty = looked up from the county's Open Data item.
PARCEL_LAYER_URL = os.environ.get("PARCEL_LAYER_URL") or ""
PARCEL_HUB_ITEM = os.environ.get("PARCEL_HUB_ITEM") or "ed0468f5e579464b84727a4ab614fd40"
# Satellite view behind the lot picker (Miami-Dade County aerial), only for lots in these ZIP codes.
# Comma-separated; empty = off. The phone loads the picture straight from the county's map server.
SATELLITE_ZIPS = os.environ.get("SATELLITE_ZIPS", "33142,33147,33169")
# Photo analysis by the vision model (Gemini). Off = location + county record only.
PHOTO_ANALYSIS_ENABLED = (os.environ.get("PHOTO_ANALYSIS_ENABLED") or "true").lower() in ("1", "true", "yes")

# Thresholds from plan v2 §7 and §10
NEAR_DUP_COSINE = 0.97
FLAG_STORM_RATIO = 0.20
FLAG_STORM_MIN = 5
EVAL_RECALL5_MIN = 0.85
EVAL_TIER1_FIRST_MIN = 0.95


def reload_env() -> None:
    """Reload settings from .env / os.environ in-process."""
    global DATA_DIR, EMBED_MODEL, GEMINI_API_KEY, GOOGLE_SEARCH_ENABLED
    global LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, USER_AGENT, BRAVE_API_KEY
    global ALERT_EMAIL_TO, SMTP_HOST, SMTP_PORT
    global UMAMI_SCRIPT_URL, UMAMI_WEBSITE_ID, ADMIN_TOKEN
    global ALLOWED_HOSTS, PARCEL_PROVIDER, PARCEL_LAYER_URL, PARCEL_HUB_ITEM, PHOTO_ANALYSIS_ENABLED
    global RATE_LIMIT_PER_MIN, SATELLITE_ZIPS
    _load_dotenv(ROOT / ".env", override=True)
    ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN") or ""
    RATE_LIMIT_PER_MIN = _int_env("RATE_LIMIT_PER_MIN", 20)
    d = Path(os.environ.get("DATA_DIR") or "data").expanduser()
    DATA_DIR = d if d.is_absolute() else ROOT / d
    EMBED_MODEL = os.environ.get("EMBED_MODEL") or "none"
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    GOOGLE_SEARCH_ENABLED = (os.environ.get("GOOGLE_SEARCH_ENABLED") or "true").lower() in ("1", "true", "yes")
    LLM_BASE_URL = (os.environ.get("LLM_BASE_URL") or (GEMINI_OPENAI_BASE_URL if GEMINI_API_KEY else "")).rstrip("/")
    LLM_API_KEY = os.environ.get("LLM_API_KEY") or GEMINI_API_KEY or ""
    LLM_MODEL = os.environ.get("LLM_MODEL") or (DEFAULT_GEMINI_MODEL if GEMINI_API_KEY else "")
    USER_AGENT = os.environ.get("USER_AGENT") or "MiamiAdvisorClassProject/0.1 (educational use)"
    BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY") or ""
    ALERT_EMAIL_TO = os.environ.get("ALERT_EMAIL_TO") or ""
    SMTP_HOST = os.environ.get("SMTP_HOST") or ""
    SMTP_PORT = int(os.environ.get("SMTP_PORT") or "587")
    UMAMI_SCRIPT_URL = os.environ.get("UMAMI_SCRIPT_URL") or "https://cloud.umami.is/script.js"
    UMAMI_WEBSITE_ID = os.environ.get("UMAMI_WEBSITE_ID") or ""
    ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS") or ""
    PARCEL_PROVIDER = (os.environ.get("PARCEL_PROVIDER") or "auto").lower()
    PARCEL_LAYER_URL = os.environ.get("PARCEL_LAYER_URL") or ""
    PARCEL_HUB_ITEM = os.environ.get("PARCEL_HUB_ITEM") or "ed0468f5e579464b84727a4ab614fd40"
    PHOTO_ANALYSIS_ENABLED = (os.environ.get("PHOTO_ANALYSIS_ENABLED") or "true").lower() in ("1", "true", "yes")
    SATELLITE_ZIPS = os.environ.get("SATELLITE_ZIPS", "33142,33147,33169")


URL_KEYS = {"LLM_BASE_URL", "UMAMI_SCRIPT_URL"}


def validate_env_value(key: str, value: str) -> str:
    """Reject values that could inject extra .env lines or send API keys to a plain-http/odd host."""
    value = str(value).strip()
    if any(ch in value for ch in "\r\n\x00"):
        raise ValueError(f"{key} must be a single line")
    if key in URL_KEYS and value:
        from urllib.parse import urlsplit
        parts = urlsplit(value)
        local = parts.hostname in ("localhost", "127.0.0.1", "::1")
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ValueError(f"{key} must be an https:// URL (http:// only for localhost)")
        if not parts.hostname:
            raise ValueError(f"{key} is not a valid URL")
    return value


def update_env(updates: dict[str, str]) -> None:
    """Update keys in .env (preserving comments and structure) and reload config."""
    for k, v in updates.items():
        if v is not None:
            validate_env_value(k, v)  # raises ValueError before anything is written
    env_path = ROOT / ".env"
    if not env_path.exists() and (ROOT / ".env.example").exists():
        env_path.write_text((ROOT / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    allowed = {"DATA_DIR", "EMBED_MODEL", "GEMINI_API_KEY", "GOOGLE_SEARCH_ENABLED",
               "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "USER_AGENT", "BRAVE_API_KEY",
               "ALERT_EMAIL_TO", "SMTP_HOST", "SMTP_PORT",
               "UMAMI_SCRIPT_URL", "UMAMI_WEBSITE_ID"}
    clean = {k: str(v).strip() for k, v in updates.items() if k in allowed and v is not None}
    seen = set()
    new_lines = []
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, _ = stripped.split("=", 1)
            k = k.strip()
            if k in clean:
                new_lines.append(f"{k}={clean[k]}")
                seen.add(k)
                continue
        new_lines.append(raw)
    for k, v in clean.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    for k, v in clean.items():
        os.environ[k] = v
    reload_env()


def project_path(path: str) -> Path:
    """Resolve a manifest path (e.g. local_path) relative to the project folder."""
    p = Path(path).expanduser()
    return p if p.is_absolute() else ROOT / p
