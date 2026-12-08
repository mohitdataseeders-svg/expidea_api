"""
PDP scraper ko bina API ke direct test karne ke liye.

Project root se chalao:
    python -m scraper.test_pdp
Output: output/pdp_9236409.json
"""
import json
import logging
import os
from datetime import date

from scraper.expedia_pdp import get_pdp

logging.basicConfig(level="INFO", format="%(asctime)s | %(levelname)s | %(message)s")

if __name__ == "__main__":
    hotel_id = "9236409"   # Montcalm East, London
    result = get_pdp(
        hotel_id=hotel_id,
        check_in=date(2027, 1, 14),
        check_out=date(2027, 1, 16),
        adults=2,
        rooms=1,
        domain="co.uk",
    )

    os.makedirs("output", exist_ok=True)
    path = f"output/pdp_{hotel_id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)

    rooms = result["json"][2]["data"]["propertyOffers"].get("categorizedListings") or []
    print("Saved:", path)
    print("HTML length:", len(result["html"]))
    print("GraphQL parts:", [list(x["data"].keys()) for x in result["json"]])
    print("Room types:", len(rooms))
    for r in rooms:
        print("  -", (r.get("header") or {}).get("text"))
