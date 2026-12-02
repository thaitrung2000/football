import sqlite3
import json
import hashlib
import re
import unicodedata
from datetime import datetime, timezone, timedelta

import joblib
import numpy as np
import pandas as pd
from scipy.special import expit, logit

from build_prematch_features import (
    BASE, stats, history,
    update_history, prematch_features
)

from window5_solver import (
    market_prob, solve_total,
    solve_ah, calculate_ev
)

DB = BASE.parent / "data/football.db"
SHADOW_DB = BASE / "data/shadow_window5.db"
MODEL_PATH = BASE / "models/window5_shadow.pkl"

MODEL = joblib.load(MODEL_PATH)
FEATURES = MODEL["features"]

assert len(FEATURES) == 16
assert MODEL["shadow_only"] is True

MODEL_HASH = hashlib.sha256(
    MODEL_PATH.read_bytes()
).hexdigest()

NOW = datetime.now(timezone.utc)
VN = timezone(timedelta(hours=7))
TODAY = NOW.astimezone(VN).date()
TOMORROW = TODAY + timedelta(days=1)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = s.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


def mainline(rows):

    rows = rows.sort_values("id")
    rows = rows.drop_duplicates(
        "line", keep="last"
    )

    rows = rows[
        (rows.odds_status == "open")
        & (rows.home_or_over > 1)
        & (rows.away_or_under > 1)
    ].copy()

    if rows.empty:
        return None

    rows["gap"] = abs(
        rows.home_or_over -
        rows.away_or_under
    )

    return rows.sort_values(
        ["gap", "line"]
    ).iloc[0]


def main():

    print("WINDOW5 SHADOW MODE")
    print("TELEGRAM: OFF")

    with sqlite3.connect(DB) as c:

        fixtures = pd.read_sql_query("""
            SELECT *
            FROM api_ninjas_fixtures
            WHERE status='scheduled'
        """, c)

        odds = pd.read_sql_query("""
            SELECT *
            FROM odds_history
            WHERE LOWER(bookmaker)='sbobet'
              AND market_type IN
                  ('asian_handicap','totals')
        """, c)

    fixtures["kickoff"] = pd.to_datetime(
        fixtures.start_time,
        utc=True, errors="coerce"
    )

    odds["kickoff"] = pd.to_datetime(
        odds.match_date,
        utc=True, errors="coerce"
    )

    odds["capture"] = pd.to_datetime(
        odds.captured_at,
        utc=True, errors="coerce"
    )

    fixtures = fixtures[
        (fixtures.kickoff > NOW)
        & fixtures.kickoff.dt.tz_convert(
            VN
        ).dt.date.between(TODAY, TOMORROW)
    ]

    odds = odds[
        (odds.capture <= NOW)
        & (odds.capture >= NOW-timedelta(hours=4))
        & (odds.capture < odds.kickoff)
    ].copy()

    odds["hn"] = odds.home_team.map(norm)
    odds["an"] = odds.away_team.map(norm)

    print("UPCOMING FIXTURES:", len(fixtures))
    print("FRESH ODDS ROWS:", len(odds))

    SHADOW_DB.parent.mkdir(
        parents=True, exist_ok=True
    )

    c = sqlite3.connect(SHADOW_DB)

    c.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            game_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            predicted_at TEXT NOT NULL,
            kickoff TEXT NOT NULL,
            league TEXT,
            home_team TEXT,
            away_team TEXT,
            ah_line REAL,
            ou_line REAL,
            home_odds REAL,
            away_odds REAL,
            over_odds REAL,
            under_odds REAL,
            side TEXT,
            probability REAL,
            market_probability REAL,
            ev REAL,
            payload TEXT,
            PRIMARY KEY(game_id,captured_at)
        )
    """)

    saved = 0
    skipped = 0
    duplicates = 0

    for f in fixtures.itertuples(index=False):

        candidates = odds[
            (odds.hn == norm(f.home_team))
            & (odds.an == norm(f.away_team))
            & (odds.league.map(norm) == norm(f.league))
            & (
                abs(odds.kickoff-f.kickoff)
                <= timedelta(minutes=15)
            )
        ]

        if candidates.event_id.nunique() != 1:
            skipped += 1
            continue

        capture = candidates.capture.max()

        snap = candidates[
            candidates.capture == capture
        ]

        ah = mainline(
            snap[snap.market_type=="asian_handicap"]
        )

        ou = mainline(
            snap[snap.market_type=="totals"]
        )

        if ah is None or ou is None:
            skipped += 1
            continue

        history.clear()

        cutoff = min(
            pd.Timestamp(NOW).tz_localize(
                None
            ).normalize(),
            f.kickoff.tz_localize(
                None
            ).normalize()
        )

        update_history(
            stats[stats.date < cutoff]
        )

        try:
            feat = prematch_features(
                f.league,
                f.home_team,
                f.away_team
            )

            if not feat["history_valid"]:
                skipped += 1
                continue

            x = pd.DataFrame(
                [{k:feat[k] for k in FEATURES}],
                columns=FEATURES
            )

            if not np.isfinite(x.to_numpy()).all():
                skipped += 1
                continue

            x = MODEL["scaler"].transform(x)

            ho = float(ah.home_or_over)
            ao = float(ah.away_or_under)
            oo = float(ou.home_or_over)
            uo = float(ou.away_or_under)

            mp = market_prob(ho, ao)

            correction = float(
                (x @ MODEL["beta"])[0]
            )

            pred = float(
                expit(logit(mp)+correction)
            )

            total = solve_total(
                float(ou.line), oo, uo
            )

            _, _, base = solve_ah(
                total, float(ah.line), mp
            )

            lh, la, p = solve_ah(
                total, float(ah.line), pred
            )

            eh, ea = calculate_ev(p, ho, ao)

            home = eh >= ea
            side = "HOME" if home else "AWAY"

            probability = (
                p[0]+p[1] if home
                else p[3]+p[4]
            )

            market_probability = (
                base[0]+base[1] if home
                else base[3]+base[4]
            )

            ev = max(eh, ea)

            payload = {
                "version": MODEL["version"],
                "model_hash": MODEL_HASH,
                "shadow_only": True,
                "market_effective_home": mp,
                "model_effective_home": pred,
                "correction": correction,
                "expected_home_goals": lh,
                "expected_away_goals": la,
                "expected_total": total,
                "model_home_5way": p.tolist(),
                "market_home_5way": base.tolist(),
                "home_ev": float(eh),
                "away_ev": float(ea),
                "features": {
                    k:float(feat[k])
                    for k in FEATURES
                }
            }

            cur = c.execute("""
                INSERT OR IGNORE INTO predictions
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                str(f.game_id),
                str(ah.event_id),
                capture.isoformat(),
                NOW.isoformat(),
                f.kickoff.isoformat(),
                f.league,
                f.home_team,
                f.away_team,
                float(ah.line),
                float(ou.line),
                ho, ao, oo, uo,
                side,
                float(probability),
                float(market_probability),
                float(ev),
                json.dumps(payload)
            ))

            if cur.rowcount:
                saved += 1
            else:
                duplicates += 1

            print(
                f"{f.home_team} vs {f.away_team}"
                f" | AH={ah.line:+.2f}"
                f" | OU={ou.line:.2f}"
                f" | {side}"
                f" | P={probability:.2%}"
                f" | EV={ev:+.2%}"
                f" | SHADOW"
            )

        except (ValueError, KeyError) as e:
            skipped += 1
            print("SKIP:",f.home_team,str(e))

    c.commit()
    c.close()

    print("NEW SNAPSHOTS:", saved)
    print("DUPLICATES:", duplicates)
    print("SKIPPED:", skipped)
    print("NO ORIGINAL MODEL CHANGED")
    print("NO FOOTBALL DB CHANGED")
    print("NO TELEGRAM SENT")


if __name__ == "__main__":
    main()
