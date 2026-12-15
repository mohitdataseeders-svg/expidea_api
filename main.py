"""
Expedia API — FastAPI app.

Local run:
    uvicorn main:app --reload --port 8000
Docs:
    http://127.0.0.1:8000/docs
"""
import hmac
import logging
import os
from datetime import date
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

import config
from schemas import PDPResponse, PLResponse
from scraper.expedia_pdp import get_pdp
from scraper.expedia_pl import ScrapeError, get_pl
from scraper.expedia_region import search_regions

logging.basicConfig(
    level=config.LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("expedia.api")

app = FastAPI(title="TDS Expedia API", version="0.1.0")


# ───────────── Bastion lock: sirf Bastion gateway hi is API ko hit kar sake ─────────────
# Render env me set karo:  INTERNAL_SECRET = <lambi random string>
# Same string Bastion admin > APIs > Expedia > "Internal secret" me daalo.
# INTERNAL_SECRET khali ho to lock OFF rehta hai (local testing ke liye).
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "")
OPEN_PATHS = {"/"}   # health check ke liye khula


@app.middleware("http")
async def only_bastion(request: Request, call_next):
    """Bina X-Internal-Secret header ke koi bhi request 401. Ye header sirf Bastion gateway bhejta hai."""
    if INTERNAL_SECRET and request.url.path not in OPEN_PATHS:
        sent = request.headers.get("x-internal-secret", "")
        if not hmac.compare_digest(sent, INTERNAL_SECRET):
            return JSONResponse(
                status_code=401,
                content={
                    "status": 401,
                    "message": "Direct access not allowed. Use the TDS API gateway with your X-API-Key.",
                },
            )
    return await call_next(request)


def _check_key(x_api_key: Optional[str]):
    # Bastion lock ON ho to key Bastion check karta hai (gateway client ki key aage nahi bhejta),
    # isliye purana API_KEY check sirf tab chalega jab lock OFF ho.
    if INTERNAL_SECRET:
        return
    if config.API_KEY and x_api_key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing x-api-key")


def _error(status: int, message: str, region_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "status": status,
            "message": message,
            "regionId": str(region_id),
            "hotels": None,
            "pagination_info": None,
        },
    )


@app.get("/")
def health():
    return {"status": "ok", "service": "expedia-api", "domains": list(config.SITES)}


@app.get("/pl", response_model=PLResponse)
async def pl(
    region_id: str = Query(..., description="Expedia regionId, e.g. 2621 (New York), 2114 (London)"),
    check_in: date = Query(..., description="YYYY-MM-DD"),
    check_out: date = Query(..., description="YYYY-MM-DD"),
    adults: int = Query(2, ge=1, le=14, description="Adults per room"),
    rooms: int = Query(1, ge=1, le=8),
    page: int = Query(1, ge=1, description="Page number (100 hotels per page)"),
    children_ages: Optional[str] = Query(None, description="Comma separated ages per room, e.g. 5,9"),
    sort: str = Query("RECOMMENDED", description="RECOMMENDED / PRICE_LOW_TO_HIGH / ..."),
    star: Optional[str] = Query(None, description="Star filter, e.g. 50 or 40,50"),
    region_name: Optional[str] = Query(None, description="Optional, e.g. 'New York, New York, United States of America'"),
    domain: Optional[str] = Query(None, description=f"Expedia domain: {', '.join(config.SITES)} ya country code: {', '.join(sorted(config.DOMAIN_ALIASES))}"),
    x_api_key: Optional[str] = Header(None),
):
    _check_key(x_api_key)

    if check_out <= check_in:
        return _error(400, "check_out must be after check_in", region_id)

    try:
        ages = [int(a) for a in children_ages.split(",") if a.strip()] if children_ages else []
    except ValueError:
        return _error(400, "children_ages must be comma separated numbers", region_id)

    log.info("PL request region=%s %s->%s adults=%s rooms=%s page=%s domain=%s",
             region_id, check_in, check_out, adults, rooms, page, domain or config.DEFAULT_DOMAIN)
    try:
        result = await run_in_threadpool(
            get_pl,
            region_id=region_id, check_in=check_in, check_out=check_out,
            adults=adults, rooms=rooms, page=page, children_ages=ages,
            sort=sort, star=star, region_name=region_name, domain=domain,
        )
        # Raw Expedia JSON bada hota hai, isliye direct JSONResponse (re-validation skip)
        return JSONResponse(content=result)
    except ScrapeError as e:
        log.error("PL failed: %s", e.message)
        return _error(e.status, e.message, region_id)


def _pdp_error(status: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"status": status, "message": message, "html": None, "json": None},
    )


@app.get("/pdp", response_model=PDPResponse, response_model_by_alias=True)
async def pdp(
    hotel_id: str = Query(..., description="Expedia hotel ID, e.g. 9236409 (URL mein h9236409)"),
    check_in: date = Query(..., description="YYYY-MM-DD"),
    check_out: date = Query(..., description="YYYY-MM-DD"),
    adults: int = Query(2, ge=1, le=14, description="Adults per room"),
    rooms: int = Query(1, ge=1, le=8),
    children_ages: Optional[str] = Query(None, description="Comma separated ages per room, e.g. 5,9"),
    region_id: Optional[str] = Query(None, description="Optional Expedia regionId"),
    domain: Optional[str] = Query(None, description=f"Expedia domain: {', '.join(config.SITES)} ya country code: {', '.join(sorted(config.DOMAIN_ALIASES))}"),
    x_api_key: Optional[str] = Header(None),
):
    _check_key(x_api_key)

    hotel_id = hotel_id.strip().lstrip("hH")
    if not hotel_id.isdigit():
        return _pdp_error(400, "hotel_id must be numeric, e.g. 9236409")
    if check_out <= check_in:
        return _pdp_error(400, "check_out must be after check_in")
    try:
        ages = [int(a) for a in children_ages.split(",") if a.strip()] if children_ages else []
    except ValueError:
        return _pdp_error(400, "children_ages must be comma separated numbers")

    log.info("PDP request hotel=%s %s->%s adults=%s rooms=%s domain=%s",
             hotel_id, check_in, check_out, adults, rooms, domain or config.DEFAULT_DOMAIN)
    try:
        result = await run_in_threadpool(
            get_pdp,
            hotel_id=hotel_id, check_in=check_in, check_out=check_out,
            adults=adults, rooms=rooms, children_ages=ages,
            region_id=region_id, domain=domain,
        )
        return JSONResponse(content=result)
    except ScrapeError as e:
        log.error("PDP failed: %s", e.message)
        return _pdp_error(e.status, e.message)


@app.get("/region")
async def region(
    q: str = Query(..., min_length=2, description="City / area name, e.g. New York, London, Menorca"),
    types: Optional[str] = Query(None, description="Filter, comma separated: CITY,MULTIREGION,NEIGHBORHOOD,AIRPORT,POI,HOTEL"),
    max_results: int = Query(10, ge=1, le=20),
    domain: Optional[str] = Query(None, description=f"Expedia domain: {', '.join(config.SITES)} ya country code: {', '.join(sorted(config.DOMAIN_ALIASES))}"),
    x_api_key: Optional[str] = Header(None),
):
    """City ke naam se Expedia regionId (gaiaId) nikalta hai — /pl ke region_id ke liye."""
    _check_key(x_api_key)
    type_list = [t.strip() for t in types.split(",") if t.strip()] if types else None
    log.info("Region request q=%s types=%s", q, type_list)
    try:
        result = await run_in_threadpool(search_regions, q, domain, max_results, type_list)
        return JSONResponse(content=result)
    except ScrapeError as e:
        log.error("Region failed: %s", e.message)
        return JSONResponse(status_code=e.status,
                            content={"status": e.status, "message": e.message, "query": q, "regions": None})