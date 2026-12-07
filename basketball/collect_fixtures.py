import os
import json
import requests
from pathlib import Path

BASE = "https://nba.highlightly.net"
SEASON = 2027

HEADERS = {
    "x-rapidapi-key": os.environ["HIGHLIGHTLY_API_KEY"]
}

OUT = Path("basketball/data")
OUT.mkdir(parents=True, exist_ok=True)

matches = {}
offset = 0
complete = False
requests_used = 0

while True:
    r = requests.get(
        f"{BASE}/matches",
        headers=HEADERS,
        params={
            "season": SEASON,
            "league": "NBA",
            "limit": 100,
            "offset": offset
        },
        timeout=30
    )

    requests_used += 1

    remaining = int(r.headers.get(
        "x-ratelimit-requests-remaining", -1
    ))

    print("HTTP:", r.status_code,
          "| Offset:", offset,
          "| Quota:", remaining)

    if not r.ok:
        print(r.text[:500])
        break

    p = r.json()

    if not isinstance(p, dict):
        print("CANH BAO: JSON khong co pagination")
        break

    rows = p.get("data", [])
    pagination = p.get("pagination", {})
    total = pagination.get("totalCount")

    print("Rows:", len(rows), "| Total:", total)

    if any(
        m.get("league") != "NBA"
        or m.get("season") != SEASON
        for m in rows
    ):
        print("CANH BAO: API khong loc dung NBA/season")
        break

    old_count = len(matches)

    for m in rows:
        matches[m["id"]] = m

    if total is not None and offset + len(rows) >= total:
        complete = True
        break

    if not rows or len(matches) == old_count:
        print("CANH BAO: Phan trang bat thuong")
        break

    if 0 <= remaining <= 30:
        print("DUNG DE GIU QUOTA")
        break

    offset += len(rows)

    if requests_used >= 30:
        print("DUNG: Dat gioi han audit 30 request")
        break

rows = list(matches.values())

finished = [
    m for m in rows
    if m.get("state", {}).get("description") == "Finished"
]

teams = {
    t["id"]
    for m in rows
    for t in (m["homeTeam"], m["awayTeam"])
}

path = OUT / (
    "fixtures.json" if complete
    else "fixtures_partial.json"
)

path.write_text(
    json.dumps(rows, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("\n===== NBA V1 =====")
print("Season:", SEASON)
print("Tong tran:", len(rows))
print("Da da:", len(finished))
print("So doi:", len(teams))
print("Tai day du:", complete)
print("Requests:", requests_used)
print("Da luu:", path)

if not complete:
    print("INCOMPLETE: Giu nguyen fixtures.json cu")
    raise SystemExit(1)
