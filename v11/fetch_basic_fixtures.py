import os
import json
import requests
import time
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

key = os.getenv("ISPORTS_API_KEY", "").strip()
assert key, "THIEU API KEY"

d = pd.read_csv(BASE / "basic_prematch.csv")

dates = sorted(
    pd.to_datetime(d["kickoff"], utc=True)
    .dt.strftime("%Y-%m-%d").unique()
)

rows = {}

for i, date in enumerate(dates):
    if i:
        time.sleep(60)

    r = requests.get(
        "https://api.isportsapi.com/sport/football/schedule/basic",
        params={"api_key": key, "date": date},
        timeout=30
    )

    r.raise_for_status()
    data = r.json()

    assert str(data.get("code")) == "0", data.get("message")

    for m in data["data"]:
        rows[str(m["matchId"])] = m

    print(date, "FIXTURES:", len(data["data"]), flush=True)

(BASE / "basic_fixtures.json").write_text(
    json.dumps(list(rows.values()), ensure_ascii=False),
    encoding="utf-8"
)

if rows:
    sample = next(iter(rows.values()))
    print("FIXTURE KEYS:", list(sample.keys()))
    print("SAMPLE FIXTURE:", json.dumps(
        sample, ensure_ascii=False
    ))

print("TOTAL FIXTURES:", len(rows))
print("DA LUU BASIC FIXTURES")
