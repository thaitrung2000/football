import os
import json
import time
import requests
from pathlib import Path

BASE = "https://soccer.highlightly.net"
HEADERS = {
    "x-rapidapi-key": os.environ["HIGHLIGHTLY_API_KEY"]
}

OUT = Path("v11/match_data")
OUT.mkdir(parents=True, exist_ok=True)

RESERVE = 10
MAX_REQUESTS = 90

fixtures = {}

for f in Path("v11/fixtures").glob("*.json"):
    for m in json.loads(f.read_text(encoding="utf-8")):
        if (
            m.get("state", {}).get("description") == "Finished"
            and m.get("league", {}).get("season") == 2026
        ):
            fixtures[m["id"]] = m

DOMESTIC = {
    33973,
    119924,
    67162,
    160772,
    262041,
    262892,
    115669,
    52695
}

def round_number(m):
    try:
        return int(m.get("round", "").split(" - ")[-1])
    except (ValueError, TypeError):
        return 0

latest_round = {}

for m in fixtures.values():
    lid = m["league"]["id"]

    if lid in DOMESTIC:
        latest_round[lid] = max(
            latest_round.get(lid, 0),
            round_number(m)
        )

def priority(m):
    lid = m["league"]["id"]
    rnd = round_number(m)

    if lid in DOMESTIC:
        if rnd >= latest_round.get(lid, 0) - 4:
            return 0
        return 1

    return 2

matches = sorted(
    fixtures.values(),
    key=lambda m: m["date"],
    reverse=True
)

matches.sort(key=priority)

used = 0
saved = 0
failed = 0
quota_file = Path("v11/quota_runtime.txt")
remaining = (
    int(quota_file.read_text())
    if quota_file.exists()
    else None
)

ENDPOINTS = ["matches", "lineups", "box-score"]

def valid(path):
    try:
        return bool(json.loads(
            path.read_text(encoding="utf-8")
        ))
    except Exception:
        return False

def main():
    global used, saved, failed, remaining

    if remaining is None:
        print("QUOTA CHUA XAC DINH - DUNG")
        return

    for m in matches:
        print("\n=== TRAN", m["id"], "===")

        for endpoint in ENDPOINTS:
            folder = OUT / str(m["id"])
            folder.mkdir(exist_ok=True)

            path = folder / f"{endpoint}.json"

            if valid(path):
                continue

            if used >= MAX_REQUESTS:
                return

            if remaining is not None and remaining <= RESERVE:
                return

            (folder / "fixture.json").write_text(
                json.dumps(m, ensure_ascii=False),
                encoding="utf-8"
            )

            try:
                used += 1

                r = requests.get(
                    f"{BASE}/{endpoint}/{m['id']}",
                    headers=HEADERS,
                    timeout=30
                )

                q = r.headers.get(
                    "x-ratelimit-requests-remaining"
                )

                remaining = (
                    int(q) if q is not None else None
                )

                print(
                    used, endpoint,
                    m["homeTeam"]["name"], "-",
                    m["awayTeam"]["name"],
                    "| HTTP:", r.status_code,
                    "| Quota:", remaining
                )

                if not r.ok:
                    failed += 1
                    print("LOI HTTP - DUNG")
                    return

                if r.ok and r.json():
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(
                        json.dumps(r.json(), ensure_ascii=False),
                        encoding="utf-8"
                    )
                    tmp.replace(path)
                    saved += 1
                else:
                    failed += 1

                if remaining is None:
                    print("KHONG DOC DUOC QUOTA - DUNG")
                    return

                time.sleep(0.5)

            except Exception as e:
                failed += 1
                print("LOI:", e)
                return

main()

print("\n=== TONG KET V11 ===")
print("Tong tran:", len(matches))
print("Request da dung:", used)
print("File moi:", saved)
print("So loi:", failed)
print("Quota con lai:", remaining)

for endpoint in ENDPOINTS:
    n = sum(
        valid(OUT / str(m["id"]) / f"{endpoint}.json")
        for m in matches
    )
    print(endpoint, ":", n, "/", len(matches))

complete = sum(
    all(
        valid(OUT / str(m["id"]) / f"{e}.json")
        for e in ENDPOINTS
    )
    for m in matches
)

print("TRAN DU 3 FILE:", complete)
