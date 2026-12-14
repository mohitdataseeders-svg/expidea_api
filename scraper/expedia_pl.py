"""
Expedia PL (Listing page) scraper.

GraphQL operation: SearchResultsAndFilters  (endpoint: https://www.expedia.<domain>/graphql)
Request scrape.do ke through jati hai. Ek call = ek page (default 100 hotels).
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
    return {"year": d.year, "month": d.month, "day": d.day}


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
        # Multiple star values comma se: "40,50"
        for s in str(star).split(","):
            if s.strip():
                selections.append({"id": "star", "value": s.strip()})

    room_list = [
        {"adults": adults, "children": [{"age": a} for a in children_ages]}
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
                "identity": {"duaid": str(uuid.uuid4()), "authState": "ANONYMOUS"},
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
                        {"id": "resultsStartingIndex", "value": starting_index},
                        {"id": "resultsSize", "value": config.PROPERTIES_PER_PAGE},
                    ],
                },
            },
            "shoppingContext": {
                "queryTriggeredBy": "NEXT_PAGINATION" if page > 1 else "FILTER_SIDEBAR_FILTER_INTERACTION",
                "typeaheadCollationId": None,
            },
            "searchResultsView": "LIST",
        },
        "extensions": {
            "persistedQuery": {"version": 1, "sha256Hash": config.PL_QUERY_HASH},
        },
    }]


def build_headers(domain: str, region_id: str, check_in: date, check_out: date,
                  adults: int, rooms: int, sort: str, region_name: Optional[str]) -> dict:
    base = f"https://www.expedia.{domain}"
    referer = (
        f"{base}/Hotel-Search?destination={quote_plus(region_name or '')}"
        f"&startDate={check_in.isoformat()}&endDate={check_out.isoformat()}"
        f"&adults={adults}&rooms={rooms}&regionId={region_id}&sort={sort}"
    )
    headers = {
        "accept": "application/json, multipart/mixed",
        "accept-language": "en-US,en;q=0.9",
        "client-info": config.CLIENT_INFO,
        "content-type": "application/json",
        "ctx-view-id": str(uuid.uuid4()),
        "origin": base,
        "referer": referer,
        "user-agent": config.USER_AGENT,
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
# Fetch
# --------------------------------------------------------------------------- #
def _scrapedo_params(target_url: str, site: Optional[dict] = None) -> dict:
    params = {"token": config.SCRAPEDO_TOKEN, "url": target_url}
    if config.SCRAPEDO_SUPER:
        params["super"] = "true"
    if config.SCRAPEDO_CUSTOM_HEADERS:
        params["customHeaders"] = "true"
    if config.SCRAPEDO_GEO_PER_DOMAIN and site and site.get("geo"):
        params["geoCode"] = site["geo"]
    elif config.SCRAPEDO_GEO_CODE:
        params["geoCode"] = config.SCRAPEDO_GEO_CODE
    return params


def _extract(body) -> dict:
    """Expedia array response se pehla element nikaal ke validate karta hai."""
    item = body[0] if isinstance(body, list) and body else body
    if not isinstance(item, dict):
        raise ScrapeError("Unexpected response shape from Expedia")
    if item.get("errors") and not item.get("data"):
        raise ScrapeError(f"Expedia GraphQL error: {json.dumps(item['errors'])[:300]}")
    ps = (item.get("data") or {}).get("propertySearch")
    if not ps:
        raise ScrapeError("propertySearch missing in Expedia response")
    return item


def fetch_pl_raw(domain: str, payload: list[dict], headers: dict, site: Optional[dict] = None) -> dict:
    if not config.SCRAPEDO_TOKEN:
        raise ScrapeError("SCRAPEDO_TOKEN .env mein set nahi hai", 500)

    target = f"https://www.expedia.{domain}/graphql"
    last_err = "unknown error"

    for attempt in range(1, config.MAX_RETRIES + 1):
        t0 = time.time()
        try:
            resp = requests.post(
                config.SCRAPEDO_URL,
                params=_scrapedo_params(target, site),
                headers=headers,
                json=payload,
                timeout=config.REQUEST_TIMEOUT,
            )
            took = round(time.time() - t0, 2)
            log.info("PL attempt %s -> HTTP %s in %ss (%s bytes)",
                     attempt, resp.status_code, took, len(resp.content))

            if resp.status_code != 200:
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            else:
                try:
                    return _extract(resp.json())
                except ValueError:
                    last_err = f"Non-JSON response (probably blocked): {resp.text[:200]}"

        except ScrapeError as e:
            last_err = e.message
        except requests.RequestException as e:
            last_err = f"Request failed: {e}"
        log.warning("PL attempt %s failed: %s", attempt, last_err)
        time.sleep(min(2 * attempt, 6))

    raise ScrapeError(f"All {config.MAX_RETRIES} attempts failed. Last error: {last_err}")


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

    payload = build_payload(site, region_id, check_in, check_out, adults, rooms,
                            children_ages or [], page, sort, star, region_name)
    headers = build_headers(domain, region_id, check_in, check_out, adults, rooms, sort, region_name)

    hotels = fetch_pl_raw(domain, payload, headers, site)

    summary = hotels["data"]["propertySearch"].get("summary") or {}
    total = int(summary.get("matchedPropertiesSize") or 0)
    per_page = config.PROPERTIES_PER_PAGE

    return {
        "status": 200,
        "message": "Success",
        "regionId": str(region_id),
        "hotels": hotels,
        "pagination_info": {
            "currect_pages": page,          # spelling client ke sample jaisa hi rakha hai
            "total_pages": math.ceil(total / per_page) if total else 0,
            "total_properties": total,
            "properties_per_page": per_page,
        },
    }
