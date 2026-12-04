import os
import json
import requests
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = "https://soccer.highlightly.net"

HEADERS = {
    "x-rapidapi-key": os.environ["HIGHLIGHTLY_API_KEY"]
}

ROOT = Path("v11/fixtures")
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()

RESERVE = 10
MAX_REQUESTS = 16
QUOTA_FILE = Path('v11/quota_runtime.txt')

used = 0
updated = 0
new = 0
remaining = None

def main():
    global used, updated, new, remaining

    paths = sorted(
        p for p in ROOT.glob("*.json")
        if not p.stem.endswith("_partial")
    )

    if not paths:
        return

    shift = TODAY.toordinal() % len(paths)
    paths = paths[shift:] + paths[:shift]

    for path in paths:
        if path.stem.endswith("_partial"):
            continue

        rows = json.loads(path.read_text(encoding="utf-8"))

        if not rows:
            continue

        lid = rows[0]["league"]["id"]
        matches = {m["id"]: m for m in rows}

        dates = {
            (TODAY - timedelta(days=i)).isoformat()
            for i in range(3)
        }

        for m in rows:
            status = m.get("state", {}).get("description")

            if status in {
                "Finished",
                "Finished after extra time",
                "Finished after penalties",
                "Abandoned",
                "Cancelled"
            }:
                continue

            date = m.get("date", "")[:10]

            if date and date <= TODAY.isoformat():
                dates.add(date)

        for date in sorted(dates, reverse=True):

            if used >= MAX_REQUESTS:
                return

            if remaining is not None and remaining <= RESERVE:
                return

            try:
                used += 1

                r = requests.get(
                    f"{BASE}/matches",
                    headers=HEADERS,
                    params={
                        "leagueId": lid,
                        "season": 2026,
                        "date": date,
                        "limit": 100,
                        "offset": 0
                    },
                    timeout=30
                )

                q = r.headers.get(
                    "x-ratelimit-requests-remaining"
                )

                remaining = int(q) if q is not None else None

                print(path.stem, date,
                      "| HTTP:", r.status_code,
                      "| Quota:", remaining)

                if not r.ok:
                    remaining = None
                    print("LOI API - DUNG")
                    return

                payload = r.json()
                incoming = payload.get("data", [])

                for m in incoming:
                    if m.get("league", {}).get("id") != lid:
                        continue

                    if m.get("league", {}).get("season") != 2026:
                        continue

                    mid = m["id"]
                    old = matches.get(mid)

                    if old is None:
                        new += 1
                    else:
                        old_status = old.get(
                            "state", {}
                        ).get("description")

                        new_status = m.get(
                            "state", {}
                        ).get("description")

                        if old_status == "Finished" and new_status != "Finished":
                            continue

                        if old_status != "Finished" and new_status == "Finished":
                            updated += 1

                    matches[mid] = m

                tmp = path.with_suffix(".tmp")

                tmp.write_text(
                    json.dumps(
                        list(matches.values()),
                        ensure_ascii=False,
                        indent=2
                    ),
                    encoding="utf-8"
                )

                tmp.replace(path)

                if remaining is None:
                    return

            except Exception as e:
                remaining = None
                print("LOI:", e)
                return

if __name__ == "__main__":
    QUOTA_FILE.unlink(missing_ok=True)
    main()

    print("\n=== V11 UPDATE FIXTURES ===")
    print("Request da dung:", used)
    print("Tran moi:", new)
    print("Tran moi ket thuc:", updated)
    print("Quota con lai:", remaining)
    if remaining is not None:
        QUOTA_FILE.write_text(str(remaining))
    else:
        QUOTA_FILE.unlink(missing_ok=True)
        print("QUOTA KHONG HOP LE - DUNG COLLECT ALL")
