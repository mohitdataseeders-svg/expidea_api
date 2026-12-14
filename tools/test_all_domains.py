"""
Saare domains par PL + PDP ek saath test karta hai (live API par).

Chalao (project root se):
    python -m tools.test_all_domains
    python -m tools.test_all_domains --base http://127.0.0.1:8000      (local test)
    python -m tools.test_all_domains --domains com.au,co.id,sa         (sirf kuch domains)

Test data: London (region 2114), hotel Montcalm East (9236409), aaj se 30 din baad 2 nights.
"""
import argparse
import time
from datetime import date, timedelta

import requests

DEFAULT_BASE = "https://expidea-api.onrender.com"
DOMAINS = ["com", "co.uk", "de", "es", "mx", "com.hk", "com.au", "co.in", "co.id", "sa"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--domains", default=",".join(DOMAINS))
    ap.add_argument("--region", default="2114")
    ap.add_argument("--hotel", default="9236409")
    ap.add_argument("--api-key", default="")
    a = ap.parse_args()

    ci = date.today() + timedelta(days=30)
    co = ci + timedelta(days=2)
    headers = {"x-api-key": a.api_key} if a.api_key else {}
    print(f"Base: {a.base} | dates {ci} -> {co}\n")
    print(f"{'domain':8} | {'PL':28} | {'PDP':28}")
    print("-" * 72)

    for d in [x.strip() for x in a.domains.split(",") if x.strip()]:
        common = {"check_in": ci.isoformat(), "check_out": co.isoformat(), "adults": 2, "domain": d}

        t0 = time.time()
        try:
            r = requests.get(f"{a.base}/pl", params={**common, "region_id": a.region, "page": 1},
                             headers=headers, timeout=300)
            j = r.json()
            if j.get("status") == 200:
                pi = j["pagination_info"]
                pl = f"OK {pi['total_properties']} hotels ({time.time() - t0:.0f}s)"
            else:
                pl = f"FAIL {j.get('status')}: {str(j.get('message'))[:16]}"
        except Exception as e:
            pl = f"ERR {str(e)[:22]}"

        t0 = time.time()
        try:
            r = requests.get(f"{a.base}/pdp", params={**common, "hotel_id": a.hotel},
                             headers=headers, timeout=300)
            j = r.json()
            if j.get("status") == 200:
                po = j["json"][2]["data"]["propertyOffers"]
                rooms = len(po.get("categorizedListings") or [])
                pdp = f"OK {rooms} rooms ({time.time() - t0:.0f}s)"
            else:
                pdp = f"FAIL {j.get('status')}: {str(j.get('message'))[:16]}"
        except Exception as e:
            pdp = f"ERR {str(e)[:22]}"

        print(f"{d:8} | {pl:28} | {pdp:28}")


if __name__ == "__main__":
    main()
