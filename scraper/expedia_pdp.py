"""
Expedia PDP (Hotel detail page) scraper.

Client format:
    {"status": 200, "message": "Success", "html": "<hotel page html>", "json": [3 GraphQL responses]}

Scrape.do se 2 requests jaati hain (dono parallel):
  1. GET  https://www.expedia.<domain>/h<hotel_id>.Hotel-Information?chkin=..&chkout=..&rm1=a2
     (Expedia khud slug wale URL par redirect karta hai)
  2. POST https://www.expedia.<domain>/graphql  — EK batch mein ye 3 queries:
       json[0] AncillaryPropertyOffersQuery      -> data.propertyOffers (singleUnitOffer, stickyBar, tripSummary ...)
       json[1] OffersTravelerSelectorQuery       -> data.offersTravelerSelector
       json[2] RoomsAndRatesPropertyOffersQuery  -> data.propertyOffers.categorizedListings (rooms + rate plans + prices)
"""
import json
import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Optional

import requests

import config
from scraper.expedia_pl import ScrapeError, _scrapedo_params, _extract

log = logging.getLogger("expedia.pdp")

OP_ORDER = [
    "AncillaryPropertyOffersQuery",
    "OffersTravelerSelectorQuery",
    "RoomsAndRatesPropertyOffersQuery",
]


# --------------------------------------------------------------------------- #
# Builders
# --------------------------------------------------------------------------- #
def _date_obj(d: date) -> dict:
    return {"year": d.year, "month": d.month, "day": d.day}


def build_hotel_url(domain: str, hotel_id: str, check_in: date, check_out: date,
                    adults: int, rooms: int, children_ages: list[int]) -> str:
    room_code = f"a{adults}" + "".join(f":c{a}" for a in children_ages)
    rm = "&".join(f"rm{i}={room_code}" for i in range(1, rooms + 1))
    return (
        f"https://www.expedia.{domain}/h{hotel_id}.Hotel-Information"
        f"?chkin={check_in.isoformat()}&chkout={check_out.isoformat()}&{rm}&x_pwa=1"
    )


def build_graphql_payload(site: dict, hotel_id: str, check_in: date, check_out: date,
                          adults: int, rooms: int, children_ages: list[int],
                          region_id: Optional[str]) -> list[dict]:
    hotel_id = str(hotel_id)
    context = {
        "siteId": site["siteId"],
        "locale": site["locale"],
        "eapid": site["eapid"],
        "tpid": site["tpid"],
        "currency": site["currency"],
        "device": {"type": "DESKTOP"},
        "identity": {"duaid": str(uuid.uuid4()), "authState": "ANONYMOUS"},
        "privacyTrackingState": "CAN_TRACK",
    }
    search_criteria = {
        "primary": {
            "dateRange": {
                "checkInDate": _date_obj(check_in),
                "checkOutDate": _date_obj(check_out),
            },
            "destination": {
                "regionName": None,
                "regionId": str(region_id) if region_id else None,
                "coordinates": None,
                "pinnedPropertyId": None,
                "propertyIds": None,
                "mapBounds": None,
            },
            "rooms": [
                {"adults": adults, "children": [{"age": a} for a in children_ages]}
                for _ in range(rooms)
            ],
        },
        "secondary": {
            "counts": [],
            "booleans": [],
            "selections": [
                {"id": "privacyTrackingState", "value": "CAN_TRACK"},
                {"id": "productOffersId", "value": str(uuid.uuid4())},
                {"id": "searchId", "value": str(uuid.uuid4())},
                {"id": "sort", "value": "RECOMMENDED"},
            ],
            "ranges": [],
        },
    }
    shopping_context = {"multiItem": None, "queryTriggeredBy": "OTHER"}
    offers_vars = {
        "propertyId": hotel_id,
        "searchCriteria": search_criteria,
        "shoppingContext": shopping_context,
        "travelAdTrackingInfo": None,
        "searchOffer": None,
        "referrer": None,
        "selectedSavedQuoteInput": None,
        "productIdentifier": {
            "id": hotel_id,
            "type": "PROPERTY_ID",
            "travelSearchCriteria": {"property": search_criteria},
            "shoppingContext": shopping_context,
        },
        "context": context,
    }

    def pq(h):
        return {"persistedQuery": {"version": 1, "sha256Hash": h}}

    return [
        {
            "operationName": "AncillaryPropertyOffersQuery",
            "variables": offers_vars,
            "extensions": pq(config.PDP_ANCILLARY_HASH),
        },
        {
            "operationName": "OffersTravelerSelectorQuery",
            "variables": {
                "propertyId": hotel_id,
                "searchCriteria": search_criteria,
                "shoppingContext": shopping_context,
                "context": context,
            },
            "extensions": pq(config.PDP_TRAVELER_SELECTOR_HASH),
        },
        {
            "operationName": "RoomsAndRatesPropertyOffersQuery",
            "variables": {"skipRatePlans": False, "includeStickyBarPriceSummary": False, **offers_vars},
            "extensions": pq(config.PDP_ROOMS_RATES_HASH),
        },
    ]


def build_graphql_headers(domain: str, hotel_url: str, site: Optional[dict] = None) -> dict:
    locale_lang = site["locale"].replace("_", "-") if site else "en-US"
    headers = {
        "accept": "application/json, multipart/mixed",
        "accept-language": f"{locale_lang},en;q=0.9",
        "client-info": config.PDP_CLIENT_INFO,
        "content-type": "application/json",
        "ctx-view-id": str(uuid.uuid4()),
        "origin": f"https://www.expedia.{domain}",
        "referer": hotel_url,
        "x-apollo-operation-name": ",".join(OP_ORDER),
        "x-apollo-operation-type": "query,query,query",
        "x-hcom-origin-id": "page.Hotels.Infosite.Information,H,30",
        "x-page-id": "page.Hotels.Infosite.Information,H,30",
        "x-parent-brand-id": "expedia",
        "x-product-line": "lodging",
        "x-shopping-product-line": "lodging",
    }
    if config.EXPEDIA_COOKIE:
        headers["cookie"] = config.EXPEDIA_COOKIE
    return headers


def build_html_headers(site: Optional[dict] = None) -> dict:
    locale_lang = site["locale"].replace("_", "-") if site else "en-US"
    headers = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "accept-language": f"{locale_lang},en;q=0.9",
        "upgrade-insecure-requests": "1",
    }
    if config.EXPEDIA_COOKIE:
        headers["cookie"] = config.EXPEDIA_COOKIE
    return headers

def _datafuel_request(url: str, method: str, body_str: Optional[str], headers: dict,
                      site: Optional[dict], result_format: str = "json"):
    attrs = {
        "url": url,
        "method": method,
        "js_rendering": False,
        "headers": headers,
        "user_agent_type": "chrome",
        "result_format": result_format,
    }
    if body_str is not None:
        attrs["body"] = body_str
        attrs["content_type"] = "application/json"

    payload = {"type": "unlocker", "proxy_type": config.DATAFUEL_PROXY_TYPE, "attributes": attrs}
    if site and site.get("geo"):
        payload["proxy_country"] = site["geo"].upper()

    resp = requests.post(
        config.DATAFUEL_URL,
        headers={"X-API-Key": config.DATAFUEL_API_KEY, "Content-Type": "application/json"},
        json=payload,
        timeout=config.REQUEST_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ScrapeError(f"Datafuel HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    if data.get("status") != "completed" or data.get("status_code") != 200:
        raise ScrapeError(f"Datafuel task failed: {json.dumps(data)[:300]}")
    result = (data.get("result") or {}).get("data")
    if result is None:
        raise ScrapeError("Datafuel response me result.data missing")
    return result


def _use_datafuel() -> bool:
    return config.PDP_PROVIDER == "datafuel" and bool(config.DATAFUEL_API_KEY)


# --------------------------------------------------------------------------- #
# Fetchers (retry ke saath)
# --------------------------------------------------------------------------- #
def _with_retries(name: str, fn):
    last_err = "unknown error"
    for attempt in range(1, config.MAX_RETRIES + 1):
        t0 = time.time()
        try:
            result = fn()
            log.info("%s attempt %s OK in %ss", name, attempt, round(time.time() - t0, 2))
            return result
        except ScrapeError as e:
            last_err = e.message
        except requests.RequestException as e:
            last_err = f"Request failed: {e}"
        log.warning("%s attempt %s failed: %s", name, attempt, last_err)
        time.sleep(min(2 * attempt, 6))
    raise ScrapeError(f"{name}: all {config.MAX_RETRIES} attempts failed. Last error: {last_err}")


def fetch_html(hotel_url: str, hotel_id: str = "", site: Optional[dict] = None) -> str:
    def once():
        if _use_datafuel():
            html = _datafuel_request(hotel_url, "GET", None, build_html_headers(site), site, result_format="html")
            if not isinstance(html, str):
                raise ScrapeError(f"Unexpected HTML response shape: {str(html)[:200]}")
        else:
            if not config.SCRAPEDO_TOKEN:
                raise ScrapeError("SCRAPEDO_TOKEN .env mein set nahi hai", 500)
            resp = requests.get(
                config.SCRAPEDO_URL,
                params=_scrapedo_params(hotel_url, site),
                headers=build_html_headers(site),
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                raise ScrapeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            html = resp.text

        if "__APOLLO_STATE__" not in html or (hotel_id and f".h{hotel_id}." not in html):
            raise ScrapeError(f"Not a hotel page (probably blocked), {len(html)} chars")
        return html

    return _with_retries("PDP html", once)


def fetch_graphql(domain: str, payload: list[dict], headers: dict, site: Optional[dict] = None) -> list[dict]:
    target = f"https://www.expedia.{domain}/graphql"

    def once():
        if _use_datafuel():
            body = _datafuel_request(target, "POST", json.dumps(payload), headers, site)
        else:
            if not config.SCRAPEDO_TOKEN:
                raise ScrapeError("SCRAPEDO_TOKEN .env mein set nahi hai", 500)
            resp = requests.post(
                config.SCRAPEDO_URL,
                params=_scrapedo_params(target, site),
                headers=headers,
                json=payload,
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                raise ScrapeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            try:
                body = resp.json()
            except ValueError:
                raise ScrapeError(f"Non-JSON response (probably blocked): {resp.text[:200]}")

        if isinstance(body, str):
            try:
                body = json.loads(body)
            except json.JSONDecodeError:
                raise ScrapeError(f"Non-JSON text response: {body[:300]}")

        if not isinstance(body, list) or len(body) != len(OP_ORDER):
            raise ScrapeError(f"Expected {len(OP_ORDER)} GraphQL results, got: {str(body)[:200]}")
        for name, item in zip(OP_ORDER, body):
            if not isinstance(item, dict) or not item.get("data"):
                err = json.dumps(item.get("errors") if isinstance(item, dict) else item)[:200]
                raise ScrapeError(f"{name} returned no data: {err}")
        return body

    return _with_retries("PDP graphql", once)


# --------------------------------------------------------------------------- #
# Public function — main.py isko call karta hai
# --------------------------------------------------------------------------- #
def get_pdp(
    hotel_id: str,
    check_in: date,
    check_out: date,
    adults: int = 2,
    rooms: int = 1,
    children_ages: Optional[list[int]] = None,
    region_id: Optional[str] = None,
    domain: Optional[str] = None,
) -> dict:
    # purani "if not config.SCRAPEDO_TOKEN: raise" line hata di — ab provider fetch_html/fetch_graphql ke andar decide hota hai
    try:
        domain, site = config.resolve_domain(domain)
    except ValueError as e:
        raise ScrapeError(str(e), 400)

    ages = children_ages or []
    hotel_url = build_hotel_url(domain, hotel_id, check_in, check_out, adults, rooms, ages)
    payload = build_graphql_payload(site, hotel_id, check_in, check_out, adults, rooms, ages, region_id)
    gql_headers = build_graphql_headers(domain, hotel_url, site)   # <-- site add hua

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_html = pool.submit(fetch_html, hotel_url, str(hotel_id), site)
        f_json = pool.submit(fetch_graphql, domain, payload, gql_headers, site)
        html = f_html.result()
        json_parts = f_json.result()

    return {
        "status": 200,
        "message": "Success",
        "html": html,
        "json": json_parts,
    }