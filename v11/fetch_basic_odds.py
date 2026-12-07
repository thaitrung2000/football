import os
import json
import requests
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

key = os.getenv("ISPORTS_API_KEY", "").strip()
assert key, "THIEU ISPORTS_API_KEY"

url = "https://api.isportsapi.com/sport/football/odds/main"

r = requests.get(
    url,
    params={"api_key": key, "companyId": 31},
    timeout=30
)

print("HTTP:", r.status_code)
r.raise_for_status()

d = r.json()
assert str(d.get("code")) == "0", d.get("message")

rows = d["data"]["handicap"]

target_ids = {
    "227584039",
    "337584030",
    "217584038",
    "366584032",
    "347584031",
}

print("RAW TOTAL AH:", len(rows))
print("DATA KEYS:", list(d["data"].keys()))
print("RESPONSE KEYS:", list(d.keys()))

for mid in sorted(target_ids):
    found = [
        x for x in rows
        if x.split(",")[0] == mid
    ]
    print("MATCH ID:", mid)
    print("RAW COUNT:", len(found))
    for x in found:
        print("RAW:", x)
        print("FIELDS:", len(x.split(",")))


rows = [
    x for x in rows
    if len(x.split(",")) == 13
    and x.split(",")[1] == "31"
]

p = BASE / "basic_odds.json"
p.write_text(json.dumps(rows), encoding="utf-8")

print("SBOBET MAIN AH:", len(rows))
print("SAMPLE:", rows[:3])
print("DA LUU:", p.name)
print("TELEGRAM: OFF")
