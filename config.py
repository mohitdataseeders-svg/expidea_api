"""
Central config — saari settings .env se aati hain.
"""
import os
from typing import Optional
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
    "4b5654e527750771746a16603d6c9f5685c2071041f84461359fe4d2ab257164",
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

# Domain -> Expedia site context. Key = domain suffix (https://www.expedia.<key>).
# Values har site ke page se liye hain (14 Dec 2026). Naya domain chahiye toh yahan add karo.
# geo = scrape.do geoCode (sirf tab use hota hai jab SCRAPEDO_GEO_PER_DOMAIN=true)
SITES = {
    "com":    {"siteId": 1,  "tpid": 1,  "eapid": 0, "locale": "en_US", "currency": "USD", "geo": "us"},
    "co.uk":  {"siteId": 3,  "tpid": 3,  "eapid": 0, "locale": "en_GB", "currency": "GBP", "geo": "gb"},
    "de":     {"siteId": 6,  "tpid": 6,  "eapid": 0, "locale": "de_DE", "currency": "EUR", "geo": "de"},
    "es":     {"siteId": 9,  "tpid": 9,  "eapid": 0, "locale": "es_ES", "currency": "EUR", "geo": "es"},
    "mx":     {"siteId": 12, "tpid": 12, "eapid": 0, "locale": "es_MX", "currency": "MXN", "geo": "mx"},
    "com.hk": {"siteId": 18, "tpid": 18, "eapid": 0, "locale": "zh_HK", "currency": "HKD", "geo": "hk"},
    "com.au": {"siteId": 25, "tpid": 25, "eapid": 0, "locale": "en_AU", "currency": "AUD", "geo": "au"},
    "co.in":  {"siteId": 27, "tpid": 27, "eapid": 0, "locale": "en_GB", "currency": "INR", "geo": "in"},
    "co.id":  {"siteId": 61, "tpid": 61, "eapid": 0, "locale": "id_ID", "currency": "IDR", "geo": "id"},
    "sa":     {"siteId": 77, "tpid": 77, "eapid": 0, "locale": "ar_AE", "currency": "SAR", "geo": "sa"},
}

# Client country code bhi bhej sakta hai: domain=au, domain=hk, domain=us ...
DOMAIN_ALIASES = {
    "us": "com", "uk": "co.uk", "gb": "co.uk", "in": "co.in",
    "au": "com.au", "hk": "com.hk", "id": "co.id",
    "mx": "mx", "es": "es", "de": "de", "sa": "sa",
}

# true = har domain ke liye usi country ka scrape.do proxy (SITES ka "geo")
SCRAPEDO_GEO_PER_DOMAIN = _bool("SCRAPEDO_GEO_PER_DOMAIN", False)


def resolve_domain(domain: Optional[str]) -> tuple:
    """'co.uk' / 'uk' / 'www.expedia.co.uk' / '.co.uk' -> ('co.uk', site). Galat ho toh ValueError."""
    d = (domain or DEFAULT_DOMAIN).strip().lower()
    for prefix in ("https://", "http://", "www.", "expedia."):
        if d.startswith(prefix):
            d = d[len(prefix):]
    d = d.strip("./")
    d = DOMAIN_ALIASES.get(d, d)
    if d not in SITES:
        raise ValueError(
            f"Unsupported domain '{domain}'. Allowed: {', '.join(SITES)} "
            f"(or country codes: {', '.join(sorted(DOMAIN_ALIASES))})"
        )
    return d, SITES[d]

# ---------------- API ----------------
# Agar set hai toh har request mein header `x-api-key` chahiye. Local test ke liye blank rakho.
API_KEY = os.getenv("API_KEY", "")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


# ---------------- Datafuel ----------------
DATAFUEL_API_KEY = os.getenv("DATAFUEL_API_KEY", "")
DATAFUEL_URL = os.getenv("DATAFUEL_URL", "https://scraping-api.datafuel.ai/api/v1/task")
DATAFUEL_PROXY_TYPE = os.getenv("DATAFUEL_PROXY_TYPE", "Premium")   # <-- yeh line missing thi
PL_PROVIDER = os.getenv("PL_PROVIDER", "datafuel").strip().lower()

# PL ke liye provider: "datafuel" (default, sasta) ya "scrapedo"
# jiski key available ho, agar yeh wala na mile to automatically dusra try hoga
PL_PROVIDER = os.getenv("PL_PROVIDER", "datafuel").strip().lower()


PDP_PROVIDER = os.getenv("PDP_PROVIDER", "datafuel").strip().lower()


DATAFUEL_JS_RENDERING_PL = _bool("DATAFUEL_JS_RENDERING_PL", False)