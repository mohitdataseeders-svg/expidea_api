"""
Central config — saari settings .env se aati hain.
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "y")


# ---------------- Scrape.do ----------------
SCRAPEDO_TOKEN = os.getenv("SCRAPEDO_TOKEN", "")
SCRAPEDO_URL = os.getenv("SCRAPEDO_URL", "http://api.scrape.do/")
SCRAPEDO_SUPER = _bool("SCRAPEDO_SUPER", True)              # residential proxy
SCRAPEDO_CUSTOM_HEADERS = _bool("SCRAPEDO_CUSTOM_HEADERS", False)
SCRAPEDO_GEO_CODE = os.getenv("SCRAPEDO_GEO_CODE", "")       # e.g. "us", "gb" (blank = scrape.do default)

# ---------------- Request behaviour ----------------
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "90"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
PROPERTIES_PER_PAGE = int(os.getenv("PROPERTIES_PER_PAGE", "100"))

# ---------------- Expedia ----------------
DEFAULT_DOMAIN = os.getenv("DEFAULT_DOMAIN", "co.uk")
# Optional: browser se copy kiya hua cookie string (blank chhod sakte ho)
EXPEDIA_COOKIE = os.getenv("EXPEDIA_COOKIE", "")
# SearchResultsAndFilters persisted query hash (Expedia update kare toh yahan badlo)
PL_QUERY_HASH = os.getenv(
    "PL_QUERY_HASH",
    "565b8893e33b288cc9c9c6e7504549793b8f8706279eb2f4687408c65a9ca086",
)
# PDP (hotel page) persisted query hashes — site se 7 Dec 2026 ko capture kiye
PDP_ANCILLARY_HASH = os.getenv(
    "PDP_ANCILLARY_HASH",
    "a51b43c0fc1d7af3504e9a9ea7f75e2da516baa30d1d225eb01b68798dfb648c",
)
PDP_TRAVELER_SELECTOR_HASH = os.getenv(
    "PDP_TRAVELER_SELECTOR_HASH",
    "4210138ff6e00c054cb2619c87af7454d1d0359ece84da43ab192d2f8343f1a1",
)
PDP_ROOMS_RATES_HASH = os.getenv(
    "PDP_ROOMS_RATES_HASH",
    "1e5bb3f1ce6aeeb12e75ae6344a6374632d3155c31fc4e0cde6a3c5998f2fa01",
)
PDP_CLIENT_INFO = os.getenv(
    "PDP_CLIENT_INFO",
    "shopping-pwa,f49f4221c2ad2a301160dbb6923634c777e62e5c,us-east-1",
)
CLIENT_INFO = os.getenv(
    "CLIENT_INFO",
    "shopping-pwa,32758b239e2d4c9e82aab3aca1a3023c10211876,us-east-1",
)
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
)

# Domain -> Expedia site context. Naya domain chahiye toh yahan add karo.
SITES = {
    "co.uk": {"siteId": 3,  "tpid": 3,  "eapid": 0, "locale": "en_GB", "currency": "GBP"},
    "co.in": {"siteId": 27, "tpid": 27, "eapid": 0, "locale": "en_GB", "currency": "INR"},
    "com":   {"siteId": 1,  "tpid": 1,  "eapid": 0, "locale": "en_US", "currency": "USD"},
}

# ---------------- API ----------------
# Agar set hai toh har request mein header `x-api-key` chahiye. Local test ke liye blank rakho.
API_KEY = os.getenv("API_KEY", "")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
