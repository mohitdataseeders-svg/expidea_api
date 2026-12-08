"""
PL scraper ko bina API ke direct test karne ke liye.

Project root se chalao:
    python -m scraper.test_pl
Output: output/pl_page1.json
"""
import json
import logging
import os
from datetime import date

from scraper.expedia_pl import get_pl

logging.basicConfig(level="INFO", format="%(asctime)s | %(levelname)s | %(message)s")

if __name__ == "__main__":
    result = get_pl(
        region_id="2621",                 # New York
        check_in=date(2027, 1, 14),
        check_out=date(2027, 1, 16),
        adults=2,
        rooms=1,
        page=1,
        domain="co.uk",
    )

    os.makedirs("output", exist_ok=True)
    path = "output/pl_page1.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)

    listings = result["hotels"]["data"]["propertySearch"]["propertySearchListings"]
    print("Saved:", path)
    print("Listings on page:", len(listings))
    print("Pagination:", result["pagination_info"])
