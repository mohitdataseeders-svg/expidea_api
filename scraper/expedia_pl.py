
"""
Expedia PL (Listing page) scraper.

GraphQL operation: SearchResultsAndFilters
Endpoint: https://www.expedia.<domain>/graphql

Primary provider: Datafuel
Fallback provider: Scrape.do

One call = one page (default 100 hotels).
"""

import json
import logging
import math
import time
import uuid
from datetime import date
from typing import Optional
from urllib.parse import quote_plus

import requests

import config

log = logging.getLogger("expedia.pl")


class ScrapeError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.message = message
        self.status = status


# --------------------------------------------------------------------------- #
# Request builders
# --------------------------------------------------------------------------- #

def _date_obj(d: date) -> dict:
    return {
        "year": d.year,
        "month": d.month,
        "day": d.day
    }


def build_payload(
    site: dict,
    region_id: str,
    check_in: date,
    check_out: date,
    adults: int,
    rooms: int,
    children_ages: list[int],
    page: int,
    sort: str,
    star: Optional[str],
    region_name: Optional[str],
) -> list[dict]:

    starting_index = (page - 1) * config.PROPERTIES_PER_PAGE

    selections = [
        {"id": "searchId", "value": str(uuid.uuid4())},
        {"id": "sort", "value": sort},
    ]

    if star:
        # Multiple star values comma separated: "40,50"
        for s in str(star).split(","):
            if s.strip():
                selections.append({
                    "id": "star",
                    "value": s.strip()
                })

    room_list = [
        {
            "adults": adults,
            "children": [{"age": a} for a in children_ages]
        }
        for _ in range(rooms)
    ]

    return [{
        "operationName": "SearchResultsAndFilters",
        "variables": {
            "isMultiItem": False,
            "includeMultiItem": False,
            "context": {
                "siteId": site["siteId"],
                "locale": site["locale"],
                "eapid": site["eapid"],
                "tpid": site["tpid"],
                "currency": site["currency"],
                "device": {"type": "DESKTOP"},
                "identity": {
                    "duaid": str(uuid.uuid4()),
                    "authState": "ANONYMOUS"
                },
                "privacyTrackingState": "CAN_TRACK",
            },
            "criteria": {
                "primary": {
                    "destination": {
                        "regionName": region_name,
                        "regionId": str(region_id),
                        "coordinates": None,
                        "mapBounds": None,
                    },
                    "rooms": room_list,
                    "dateRange": {
                        "checkInDate": _date_obj(check_in),
                        "checkOutDate": _date_obj(check_out),
                    },
                },
                "secondary": {
                    "ranges": [],
                    "selections": selections,
                    "booleans": [],
                    "counts": [
                        {
                            "id": "resultsStartingIndex",
                            "value": starting_index
                        },
                        {
                            "id": "resultsSize",
                            "value": config.PROPERTIES_PER_PAGE
                        },
                    ],
                },
            },
            "shoppingContext": {
                "queryTriggeredBy": (
                    "NEXT_PAGINATION"
                    if page > 1
                    else "FILTER_SIDEBAR_FILTER_INTERACTION"
                ),
                "typeaheadCollationId": None,
            },
            "searchResultsView": "LIST",
        },
        "extensions": {
            "persistedQuery": {
                "version": 1,
                "sha256Hash": config.PL_QUERY_HASH
            },
        },
    }]


def build_headers(
    domain: str,
    site: dict,
    region_id: str,
    check_in: date,
    check_out: date,
    adults: int,
    rooms: int,
    sort: str,
    region_name: Optional[str]
) -> dict:

    base = f"https://www.expedia.{domain}"

    referer = (
        f"{base}/Hotel-Search?destination={quote_plus(region_name or '')}"
        f"&startDate={check_in.isoformat()}"
        f"&endDate={check_out.isoformat()}"
        f"&adults={adults}"
        f"&rooms={rooms}"
        f"&regionId={region_id}"
        f"&sort={sort}"
    )

    locale_lang = site["locale"].replace("_", "-")  # e.g. en_GB -> en-GB

    headers = {
        "accept": "application/json, multipart/mixed",
        "accept-language": f"{locale_lang},en;q=0.9",
        "client-info": config.CLIENT_INFO,
        "content-type": "application/json",
        "ctx-view-id": str(uuid.uuid4()),
        "origin": base,
        "referer": referer,
        "x-apollo-operation-name": "SearchResultsAndFilters",
        "x-apollo-operation-type": "query",
        "x-hcom-origin-id": "page.Hotel-Search,H,20",
        "x-page-id": "page.Hotel-Search,H,20",
        "x-parent-brand-id": "expedia",
        "x-product-line": "lodging",
    }

    if config.EXPEDIA_COOKIE:
        headers["cookie"] = config.EXPEDIA_COOKIE

    return headers


# --------------------------------------------------------------------------- #
# Response extraction
# --------------------------------------------------------------------------- #

def _extract(body) -> dict:
    """Expedia response ko normalize karke validate karta hai — string, list ya dict teeno handle karta hai."""

    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            raise ScrapeError(f"Non-JSON text response: {body[:300]}")

    item = body[0] if isinstance(body, list) and body else body

    if not isinstance(item, dict):
        raise ScrapeError(f"Unexpected response shape from Expedia: {str(body)[:300]}")

    if item.get("errors") and not item.get("data"):
        raise ScrapeError(f"Expedia GraphQL error: {json.dumps(item['errors'])[:300]}")

    ps = (item.get("data") or {}).get("propertySearch")

    if not ps:
        raise ScrapeError(f"propertySearch missing in Expedia response: {str(item)[:300]}")

    return item


# --------------------------------------------------------------------------- #
# Scrape.do parameters
# --------------------------------------------------------------------------- #

def _scrapedo_params(
    target_url: str,
    site: Optional[dict] = None
) -> dict:

    params = {
        "token": config.SCRAPEDO_TOKEN,
        "url": target_url
    }

    if config.SCRAPEDO_SUPER:
        params["super"] = "true"

    if config.SCRAPEDO_CUSTOM_HEADERS:
        params["customHeaders"] = "true"

    if config.SCRAPEDO_GEO_PER_DOMAIN and site and site.get("geo"):
        params["geoCode"] = site["geo"]

    elif config.SCRAPEDO_GEO_CODE:
        params["geoCode"] = config.SCRAPEDO_GEO_CODE

    return params


# --------------------------------------------------------------------------- #
# Datafuel request
# --------------------------------------------------------------------------- #

def _datafuel_post(target: str, payload: list[dict], headers: dict, site: Optional[dict] = None) -> dict:
    body = {
        "type": "unlocker",
        "proxy_type": config.DATAFUEL_PROXY_TYPE,
        "attributes": {
            "url": target,
            "method": "POST",
            "js_rendering": config.DATAFUEL_JS_RENDERING_PL,  # pehle hardcoded False tha
            "content_type": "application/json",
            "body": json.dumps(payload),
            "headers": headers,
            "user_agent_type": "chrome",
        },
    }
    if site and site.get("geo"):
        body["proxy_country"] = site["geo"].upper()

    resp = requests.post(
        config.DATAFUEL_URL,
        headers={"X-API-Key": config.DATAFUEL_API_KEY, "Content-Type": "application/json"},
        json=body,
        timeout=config.REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ScrapeError(f"Datafuel HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    if data.get("status") != "completed" or data.get("status_code") != 200:
        raise ScrapeError(f"Datafuel task failed: {json.dumps(data)[:300]}")
    body_result = (data.get("result") or {}).get("data")
    if body_result is None:
        raise ScrapeError("Datafuel response me result.data missing")
    return _extract(body_result)


# --------------------------------------------------------------------------- #
# Scrape.do request
# --------------------------------------------------------------------------- #

def _scrapedo_post(
    target: str,
    payload: list[dict],
    headers: dict,
    site: Optional[dict]
) -> dict:

    if not config.SCRAPEDO_TOKEN:
        raise ScrapeError(
            "SCRAPEDO_TOKEN .env mein set nahi hai",
            500
        )

    resp = requests.post(
        config.SCRAPEDO_URL,
        params=_scrapedo_params(target, site),
        headers=headers,
        json=payload,
        timeout=config.REQUEST_TIMEOUT,
    )

    if resp.status_code != 200:
        raise ScrapeError(
            f"Scrape.do HTTP {resp.status_code}: {resp.text[:200]}"
        )

    try:
        return _extract(resp.json())

    except ValueError:
        raise ScrapeError(
            f"Non-JSON response (probably blocked): {resp.text[:200]}"
        )


# --------------------------------------------------------------------------- #
# Fetch PL raw response
# --------------------------------------------------------------------------- #

def fetch_pl_raw(
    domain: str,
    payload: list[dict],
    headers: dict,
    site: Optional[dict] = None
) -> dict:

    target = f"https://www.expedia.{domain}/graphql"

    # Provider selection
    want_datafuel = (
        config.PL_PROVIDER == "datafuel"
        and bool(config.DATAFUEL_API_KEY)
    )

    want_scrapedo = (
        config.PL_PROVIDER == "scrapedo"
        and bool(config.SCRAPEDO_TOKEN)
    )

    # Automatic key-based selection if preferred provider unavailable
    if not want_datafuel and not want_scrapedo:

        want_datafuel = bool(config.DATAFUEL_API_KEY)

        want_scrapedo = (
            not want_datafuel
            and bool(config.SCRAPEDO_TOKEN)
        )

    if not want_datafuel and not want_scrapedo:
        raise ScrapeError(
            "Na DATAFUEL_API_KEY na SCRAPEDO_TOKEN set hai .env mein",
            500
        )

    last_err = "unknown error"

    for attempt in range(1, config.MAX_RETRIES + 1):

        t0 = time.time()

        try:

            provider = "datafuel" if want_datafuel else "scrapedo"

            result = _datafuel_post(target, payload, headers, site) if want_datafuel else _scrapedo_post(target,payload,headers, site)

            took = round(time.time() - t0, 2)

            log.info(
                "PL attempt %s (%s) -> OK in %ss",
                attempt,
                provider,
                took
            )

            return result

        except ScrapeError as e:
            last_err = e.message

        except requests.RequestException as e:
            last_err = f"Request failed: {e}"

        log.warning(
            "PL attempt %s failed: %s",
            attempt,
            last_err
        )

        time.sleep(min(2 * attempt, 6))

    raise ScrapeError(
        f"All {config.MAX_RETRIES} attempts failed. "
        f"Last error: {last_err}"
    )


# --------------------------------------------------------------------------- #
# Public function — main.py isko call karta hai
# --------------------------------------------------------------------------- #

def get_pl(
    region_id: str,
    check_in: date,
    check_out: date,
    adults: int = 2,
    rooms: int = 1,
    page: int = 1,
    children_ages: Optional[list[int]] = None,
    sort: str = "RECOMMENDED",
    star: Optional[str] = None,
    region_name: Optional[str] = None,
    domain: Optional[str] = None,
) -> dict:

    try:
        domain, site = config.resolve_domain(domain)

    except ValueError as e:
        raise ScrapeError(str(e), 400)

    payload = build_payload(
        site,
        region_id,
        check_in,
        check_out,
        adults,
        rooms,
        children_ages or [],
        page,
        sort,
        star,
        region_name
    )

    headers = build_headers(
        domain,
        site,
        region_id,
        check_in,
        check_out,
        adults,
        rooms,
        sort,
        region_name
    )

    hotels = fetch_pl_raw(
        domain,
        payload,
        headers,
        site
    )

    summary = hotels["data"]["propertySearch"].get("summary") or {}

    total = int(summary.get("matchedPropertiesSize") or 0)

    per_page = config.PROPERTIES_PER_PAGE

    return {
        "status": 200,
        "message": "Success",
        "regionId": str(region_id),
        "hotels": hotels,
        "pagination_info": {
            "currect_pages": page,
            "total_pages": math.ceil(total / per_page) if total else 0,
            "total_properties": total,
            "properties_per_page": per_page,
        },
    }
