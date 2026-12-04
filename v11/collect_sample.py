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

groups = []

for f in sorted(Path("v11/fixtures").glob("*.json")):
    rows = json.loads(f.read_text(encoding="utf-8"))

    done = [
        m for m in rows
        if m.get("state", {}).get("description") == "Finished"
        and m.get("league", {}).get("season") == 2026
    ]

    done.sort(key=lambda m: m["date"], reverse=True)

    if done:
        groups.append(done)

selected = []
seen = set()

for i in range(15):
    for group in groups:
        if i < len(group):
            m = group[i]
            if m["id"] not in seen:
                selected.append(m)
                seen.add(m["id"])
        if len(selected) >= 15:
            break
    if len(selected) >= 15:
        break

requests_used = 0
remaining = None
success = 0
failed = 0

def main():
    global requests_used, remaining, success, failed

    for m in selected:
        mid = m["id"]
        print("\n==============================")
        print(m["league"]["name"])
        print(m["homeTeam"]["name"], "vs",
              m["awayTeam"]["name"])

        folder = OUT / str(mid)
        folder.mkdir(exist_ok=True)

        (folder / "fixture.json").write_text(
            json.dumps(m, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

        for endpoint in ["matches", "lineups", "box-score"]:
            path = folder / f"{endpoint}.json"

            if path.exists():
                try:
                    if json.loads(path.read_text(encoding="utf-8")):
                        print(endpoint, "DA CO")
                        continue
                except Exception:
                    pass

            if requests_used >= 45:
                return

            if remaining is not None and remaining <= 10:
                return

            try:
                requests_used += 1

                r = requests.get(
                    f"{BASE}/{endpoint}/{mid}",
                    headers=HEADERS,
                    timeout=30
                )

                quota = r.headers.get(
                    "x-ratelimit-requests-remaining"
                )

                if quota is not None:
                    remaining = int(quota)

                print(endpoint, "| HTTP:", r.status_code,
                      "| Quota:", remaining)

                if r.status_code == 429:
                    return

                if r.ok:
                    p = r.json()

                    if p:
                        path.write_text(
                            json.dumps(p, ensure_ascii=False, indent=2),
                            encoding="utf-8"
                        )
                        success += 1
                    else:
                        failed += 1
                        print("DU LIEU RONG")
                else:
                    failed += 1

                time.sleep(0.5)

            except Exception as e:
                failed += 1
                print("LOI:", e)

main()

print("\n=== TONG KET V11 SAMPLE ===")
print("So tran duoc chon:", len(selected))
print("Request da dung:", requests_used)
print("File tai thanh cong:", success)
print("So loi:", failed)
print("Quota con lai:", remaining)
print("Thu muc:", OUT)
