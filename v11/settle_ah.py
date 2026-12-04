import csv
from collections import Counter
from pathlib import Path

def settle(diff, line, odds):
    q = round(line * 4)

    if q % 2:
        lines = [(q-1)/4, (q+1)/4]
    else:
        lines = [q/4, q/4]

    results = [
        1 if diff+h > 0 else
        -1 if diff+h < 0 else 0
        for h in lines
    ]

    result = sum(results)/2

    labels = {
        1: "FULL_WIN",
        0.5: "HALF_WIN",
        0: "PUSH",
        -0.5: "HALF_LOSS",
        -1: "FULL_LOSS"
    }

    profit = sum(
        odds-1 if x == 1 else
        -1 if x == -1 else 0
        for x in results
    )/2

    return labels[result], round(profit, 6)

# UNIT TEST
tests = [
    (1, -0.5, "FULL_WIN"),
    (1, -0.75, "HALF_WIN"),
    (1, -1, "PUSH"),
    (1, -1.25, "HALF_LOSS"),
    (1, -1.5, "FULL_LOSS"),
    (0, 0.25, "HALF_WIN"),
    (0, -0.25, "HALF_LOSS"),
    (0, 0, "PUSH")
]

for diff, line, expected in tests:
    assert settle(diff, line, 1.95)[0] == expected

print("UNIT TEST: 8/8 OK")

rows = []
home_counts = Counter()
away_counts = Counter()

with open("v11/ah_opening.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        diff = int(r["home_score"])-int(r["away_score"])
        line = float(r["handicap_home"])

        hr, hp = settle(diff, line, float(r["home_odds"]))
        ar, ap = settle(-diff, -line, float(r["away_odds"]))

        r.update({
            "home_result": hr,
            "away_result": ar,
            "home_profit": hp,
            "away_profit": ap
        })

        home_counts[hr] += 1
        away_counts[ar] += 1
        rows.append(r)

        print(
            r["home"], "-", r["away"],
            "|", r["home_score"], "-", r["away_score"],
            "| AH:", line,
            "| HOME:", hr,
            "| AWAY:", ar
        )

assert rows

with open("v11/ah_settled.csv", "w",
          newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(rows)

print("\n=== TONG KET ===")
print("SO TRAN:", len(rows))
print("HOME:", dict(home_counts))
print("AWAY:", dict(away_counts))
print("DA LUU: v11/ah_settled.csv")
print("KHONG GOI API")
print("KHONG SUA V10")
print("KHONG GUI TELEGRAM")
