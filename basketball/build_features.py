import sqlite3
import json
import math
import csv
from pathlib import Path

BASE = Path("basketball/data")
CUTOFF = "2026-10-21T00:00:00"

def divide(a, b):
    if b <= 0:
        raise ValueError("Invalid denominator")
    return a / b

def calculate(s, opp, points, conceded, minutes):
    fga = float(s["Field Goals Attempted"])
    fgm = float(s["Field Goals Made"])
    fta = float(s["Free Throws Attempted"])
    ftm = float(s["Free Throws Made"])
    orb = float(s["Offensive Rebounds"])
    drb = float(s["Defensive Rebounds"])
    tov = float(s["Total Turnovers"])
    three = float(s["3PT Made"])

    opp_fga = float(opp["Field Goals Attempted"])
    opp_fta = float(opp["Free Throws Attempted"])
    opp_orb = float(opp["Offensive Rebounds"])
    opp_drb = float(opp["Defensive Rebounds"])
    opp_tov = float(opp["Total Turnovers"])

    poss = fga + 0.44 * fta - orb + tov
    opp_poss = opp_fga + 0.44 * opp_fta - opp_orb + opp_tov
    pace_poss = (poss + opp_poss) / 2

    ortg = 100 * divide(points, pace_poss)
    drtg = 100 * divide(conceded, pace_poss)

    if points != 2 * fgm + three + ftm:
        raise ValueError("Score mismatch")

    return {
        "points": points,
        "conceded": conceded,
        "margin": points - conceded,
        "total": points + conceded,
        "possessions": pace_poss,
        "pace": divide(pace_poss * 48, minutes),
        "ortg": ortg,
        "drtg": drtg,
        "net_rating": ortg - drtg,
        "efg": divide(fgm + 0.5 * three, fga),
        "ts": divide(points, 2 * (fga + 0.44 * fta)),
        "tov_rate": divide(tov, fga + 0.44 * fta + tov),
        "orb_rate": divide(orb, orb + opp_drb),
        "drb_rate": divide(drb, drb + opp_orb),
        "three_rate": divide(
            float(s["3PT Attempted"]), fga
        ),
        "ft_rate": divide(fta, fga),
        "win": int(points > conceded)
    }

def main():
    c = sqlite3.connect(BASE / "nba.db")
    c.row_factory = sqlite3.Row

    matches = c.execute("""
        SELECT *
        FROM matches
        WHERE status='Finished'
        AND date >= ?
        ORDER BY date, match_id
    """, (CUTOFF,)).fetchall()

    output = []
    missing = 0
    invalid = 0

    for m in matches:
        rows = c.execute("""
            SELECT team_id, stats_json
            FROM team_stats
            WHERE match_id=?
        """, (m["match_id"],)).fetchall()

        stats = {
            r["team_id"]: json.loads(r["stats_json"])
            for r in rows
        }

        h = m["home_id"]
        a = m["away_id"]

        if h not in stats or a not in stats:
            missing += 1
            continue

        try:
            raw = json.loads(m["raw_json"])
            score = raw["state"]["score"]

            periods = len(score["homeTeam"])

            if periods < 4 or periods != len(score["awayTeam"]):
                raise ValueError("Invalid periods")

            minutes = 48 + max(0, periods - 4) * 5

            hs = m["home_score"]
            aws = m["away_score"]

            if hs is None or aws is None or hs == aws:
                raise ValueError("Invalid final score")

            records = []

            for tid, oid, pts, opp_pts, home in [
                (h, a, hs, aws, 1),
                (a, h, aws, hs, 0)
            ]:
                metrics = calculate(
                    stats[tid], stats[oid],
                    pts, opp_pts, minutes
                )

                if not all(
                    math.isfinite(v)
                    for v in metrics.values()
                ):
                    raise ValueError("Non-finite metrics")

                records.append({
                    "match_id": m["match_id"],
                    "date": m["date"],
                    "team_id": tid,
                    "opponent_id": oid,
                    "is_home": home,
                    "minutes": minutes,
                    **metrics
                })

            output.extend(records)

        except Exception as e:
            invalid += 1
            print("INVALID:", m["match_id"], str(e))

    c.close()

    print("\n===== NBA V1 FEATURES =====")
    print("Season matches:", len(matches))
    print("Valid matches:", len(output)//2)
    print("Missing stats:", missing)
    print("Invalid matches:", invalid)
    print("Team rows:", len(output))

    if output:
        path = BASE / "team_features.csv"

        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f, fieldnames=list(output[0])
            )
            writer.writeheader()
            writer.writerows(output)

        print("Saved:", path)
    else:
        print("WAITING FOR REGULAR SEASON STATS")

if __name__ == "__main__":
    main()
