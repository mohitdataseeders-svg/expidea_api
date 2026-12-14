"""
Expedia regionId lookup (typeahead API — wahi jo search box use karta hai).

GET https://www.expedia.<domain>/api/v4/typeahead/<query>?...&format=json
Response ke `sr[]` mein har suggestion ka `gaiaId` = regionId (PL ke liye).
HOTEL type suggestions mein `hotelId` aata hai (PDP ke liye).
"""
import logging
import time
from typing import Optional
from urllib.parse import quote

import requests

import config
from scraper.expedia_pl import ScrapeError, _scrapedo_params

log = logging.getLogger("expedia.region")


def _clean(item: dict) -> dict:
    names = item.get("regionNames") or {}
    coords = item.get("coordinates") or {}
    hier = item.get("hierarchyInfo") or {}
    country = (hier.get("country") or {})
    return {
        "regionId": item.get("gaiaId"),
        "hotelId": item.get("hotelId"),
        "type": item.get("type"),
        "name": names.get("fullName") or names.get("displayName"),
        "shortName": names.get("shortName"),
        "country": country.get("name"),
        "countryCode": country.get("isoCode2"),
        "latitude": coords.get("lat"),
        "longitude": coords.get("long"),
    }


def search_regions(query: str, domain: Optional[str] = None, max_results: int = 10,
                   types: Optional[list[str]] = None) -> dict:
    if not config.SCRAPEDO_TOKEN:
        raise ScrapeError("SCRAPEDO_TOKEN .env mein set nahi hai", 500)
    try:
        domain, site = config.resolve_domain(domain)
    except ValueError as e:
        raise ScrapeError(str(e), 400)

    target = (
        f"https://www.expedia.{domain}/api/v4/typeahead/{quote(query)}"
        f"?browser=Chrome&client=SearchForm&dest=true"
        f"&features=ta_hierarchy%7Cpostal_code%7Ccontextual_ta&format=json&lob=HOTELS"
        f"&locale={site['locale']}&maxresults={max_results}&personalize=false"
        f"&regiontype=2047&siteid={site['siteId']}"
    )
    headers = {"accept": "application/json", "user-agent": config.USER_AGENT}

    last_err = "unknown error"
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = requests.get(config.SCRAPEDO_URL, params=_scrapedo_params(target, site),
                                headers=headers, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code != 200:
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            else:
                try:
                    body = resp.json()
                except ValueError:
                    body = None
                if isinstance(body, dict) and "sr" in body:
                    items = [_clean(x) for x in body.get("sr") or []]
                    if types:
                        wanted = {t.upper() for t in types}
                        items = [x for x in items if (x["type"] or "").upper() in wanted]
                    return {"status": 200, "message": "Success", "query": query, "regions": items}
                last_err = f"Unexpected response (probably blocked): {resp.text[:200]}"
        except requests.RequestException as e:
            last_err = f"Request failed: {e}"
        log.warning("Region attempt %s failed: %s", attempt, last_err)
        time.sleep(min(2 * attempt, 6))

    raise ScrapeError(f"All {config.MAX_RETRIES} attempts failed. Last error: {last_err}")


def best_city_match(query: str, domain: Optional[str] = None) -> Optional[dict]:
    """Bulk ke liye: pehle CITY / MULTIREGION / MULTICITY wala result, warna pehla result jisme regionId ho."""
    regions = search_regions(query, domain)["regions"]
    for pref in ("CITY", "MULTIREGION", "MULTICITY", "PROVINCE_STATE", "COUNTRY"):
        for r in regions:
            if r["type"] == pref and r["regionId"]:
                return r
    return next((r for r in regions if r["regionId"]), None)
