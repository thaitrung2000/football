import os
import json
import requests
from pathlib import Path

BASE = "https://soccer.highlightly.net"

HEADERS = {
    "x-rapidapi-key": os.environ["HIGHLIGHTLY_API_KEY"]
}

LEAGUES = {
    "Premier_League": 33973,
    "La_Liga": 119924,
    "Bundesliga": 67162,
    "A_League": 160772,
    "Saudi_Pro_League": 262041,
    "Saudi_First_Division": 262892,
    "Serie_A": 115669,
    "Ligue_1": 52695,
    "Champions_League": 2486,
    "Europa_League": 3337,
    "Conference_League": 722432
}

OUT = Path("v11/fixtures")
OUT.mkdir(parents=True, exist_ok=True)

TOTAL = 0
FINISHED = 0
REQUESTS = 0

for league, lid in LEAGUES.items():
    print("\n===", league, "===")

    offset = 0
    matches = {}
    complete = False

    while True:
        r = requests.get(
            f"{BASE}/matches",
            headers=HEADERS,
            params={
                "leagueId": lid,
                "season": 2026,
                "limit": 100,
                "offset": offset
            },
            timeout=30
        )

        REQUESTS += 1

        remaining = int(r.headers.get(
            "x-ratelimit-requests-remaining", -1
        ))

        print("HTTP:", r.status_code,
              "| Offset:", offset,
              "| Quota:", remaining)

        if not r.ok:
            print(r.text[:300])
            break

        p = r.json()
        rows = p.get("data", [])
        pagination = p.get("pagination", {})
        total = pagination.get("totalCount")

        old_count = len(matches)

        for m in rows:
            if (
                m.get("league", {}).get("id") == lid
                and m.get("league", {}).get("season") == 2026
            ):
                matches[m["id"]] = m

        if total is not None and offset + len(rows) >= total:
            complete = True
            break

        if not rows or len(matches) == old_count:
            print("CANH BAO: Phan trang bat thuong")
            break

        if 0 <= remaining <= 10:
            print("DUNG DE GIU QUOTA")
            break

        offset += len(rows)

    rows = list(matches.values())

    finished = [
        m for m in rows
        if m.get("state", {}).get("description") == "Finished"
    ]

    suffix = "" if complete else "_partial"
    path = OUT / f"{league}{suffix}.json"

    path.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    TOTAL += len(rows)
    FINISHED += len(finished)

    print("Tong tran:", len(rows))
    print("Da da:", len(finished))
    print("Chua xac nhan ket thuc:", len(rows) - len(finished))
    print("Tai day du:", complete)
    print("Da luu:", path)

    if r.status_code == 429 or 0 <= remaining <= 10:
        break

print("\n==============================")
print("TONG KET V11")
print("Tong tran:", TOTAL)
print("Tran da da:", FINISHED)
print("Request da dung:", REQUESTS)
print("Quota con lai:", remaining)
print("==============================")
