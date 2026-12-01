import sqlite3
import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "data/football.db"
SHADOW_DB = BASE / "data/shadow_v10_early.db"


def settle_home(hs, aws, line):

    q = int(round(line * 4))
    assert abs(line * 4 - q) < 1e-8

    lines = (
        [(q-1)/4, (q+1)/4]
        if q % 2 else [q/4]
    )

    return float(np.mean([
        np.sign(hs-aws+h)
        for h in lines
    ]))


conn = sqlite3.connect(DB)

fixtures = pd.read_sql_query("""
    SELECT game_id, status,
           home_score, away_score
    FROM api_ninjas_fixtures
""", conn)

conn.close()

assert not fixtures.game_id.duplicated().any()

fixtures = fixtures.set_index("game_id")

conn = sqlite3.connect(SHADOW_DB)

records = [
    json.loads(r[0])
    for r in conn.execute(
        "SELECT payload FROM predictions"
    )
]

conn.close()

records.sort(key=lambda r: (
    pd.Timestamp(r["predicted_at"]),
    pd.Timestamp(r["captured_at"])
))

seen = set()
rows = []

for r in records:

    game_id = r["game_id"]

    if game_id in seen:
        continue

    if not (
        pd.Timestamp(r["captured_at"])
        <= pd.Timestamp(r["predicted_at"])
        < pd.Timestamp(r["kickoff"])
    ):
        continue

    seen.add(game_id)

    if game_id not in fixtures.index:
        continue

    f = fixtures.loc[game_id]

    if f.status != "final":
        continue

    if pd.isna(f.home_score) or pd.isna(f.away_score):
        continue

    if f.home_score < 0 or f.away_score < 0:
        continue

    result = settle_home(
        int(f.home_score),
        int(f.away_score),
        r["line"]
    )

    w = max(result, 0)
    l = max(-result, 0)

    market = float(np.clip(
        r["market_home"], 1e-12, 1-1e-12
    ))

    v10 = float(np.clip(
        r["v10_home"], 1e-12, 1-1e-12
    ))

    rows.append({
        "game_id": game_id,
        "league": r["league"],
        "home": r["home"],
        "away": r["away"],
        "kickoff": r["kickoff"],
        "predicted_at": r["predicted_at"],
        "line": r["line"],
        "score": f"{int(f.home_score)}-{int(f.away_score)}",
        "result": result,
        "market_prob": market,
        "v10_prob": v10,
        "weight": w+l,
        "market_ll": -(
            w*np.log(market)
            + l*np.log(1-market)
        ),
        "v10_ll": -(
            w*np.log(v10)
            + l*np.log(1-v10)
        ),
        "market_brier":
            w*(1-market)**2 + l*market**2,
        "v10_brier":
            w*(1-v10)**2 + l*v10**2
    })

print("=" * 65)
print("V10 VS SBOBET MARKET")
print("TOTAL SNAPSHOTS:", len(records))
print("UNIQUE MATCHES:", len(seen))
print("SETTLED MATCHES:", len(rows))
print("=" * 65)

if rows:

    df = pd.DataFrame(rows)

    output = BASE / "data/shadow_v10_early_market.csv"

    df.to_csv(output, index=False)

    def report(d, name):

        weight = d.weight.sum()

        print("\n" + "-" * 65)
        print(name)
        print("MATCHES:", len(d))
        print("EFFECTIVE SAMPLE:", weight)

        if weight <= 0:
            print("METRICS: N/A")
            return

        market_ll = d.market_ll.sum()/weight
        v10_ll = d.v10_ll.sum()/weight

        market_bs = d.market_brier.sum()/weight
        v10_bs = d.v10_brier.sum()/weight

        print("MARKET LOG LOSS:", round(market_ll, 6))
        print("V10 LOG LOSS:", round(v10_ll, 6))
        print("LOG LOSS GAP:",
              round(v10_ll-market_ll, 6))

        print("MARKET BRIER:", round(market_bs, 6))
        print("V10 BRIER:", round(v10_bs, 6))
        print("BRIER GAP:",
              round(v10_bs-market_bs, 6))

    report(df, "ALL MATCHES")

    for league, g in df.groupby("league"):
        report(g, league)

    print("\nREPORT:", output)

else:
    print("CHUA CO TRAN QUYET TOAN")
    print("LOG LOSS: N/A")
    print("BRIER SCORE: N/A")

print("\nKHONG SUA MODEL")
print("KHONG GUI TELEGRAM")
print("HOAN TAT V10 MARKET COMPARISON")
