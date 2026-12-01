import sqlite3
import json
import hashlib
from datetime import timedelta, timezone

import numpy as np
import pandas as pd

from scipy.special import expit, logit

from build_prematch_features import (
    BASE, MODEL, FEATURES,
    stats, history,
    update_history,
    prematch_features
)

from team_mapping import map_team, TEAM_MAPPING

DB = BASE.parent / "data/football.db"
SHADOW_DB = BASE / "data/shadow_v10_lite.db"

VN = timezone(timedelta(hours=7))
NOW = pd.Timestamp.now(tz="UTC")
TODAY = NOW.tz_convert(VN).date()
TOMORROW = TODAY + timedelta(days=1)

MAX_ODDS_AGE_HOURS = 4
TIME_TOLERANCE_MINUTES = 15

model_hash = hashlib.sha256(
    (BASE / "models/v10_ah_efficiency.pkl")
    .read_bytes()
).hexdigest()

assert MODEL["shadow_only"] is True

conn = sqlite3.connect(DB)

fixtures = pd.read_sql_query("""
    SELECT *
    FROM api_ninjas_fixtures
    WHERE status = 'scheduled'
""", conn)

odds = pd.read_sql_query("""
    SELECT *
    FROM odds_history
    WHERE LOWER(bookmaker) = 'sbobet'
      AND market_type = 'asian_handicap'
""", conn)

conn.close()

fixtures["kickoff"] = pd.to_datetime(
    fixtures.start_time,
    utc=True, errors="coerce",
    format="mixed"
)

odds["kickoff"] = pd.to_datetime(
    odds.match_date,
    utc=True, errors="coerce",
    format="mixed"
)

odds["capture"] = pd.to_datetime(
    odds.captured_at,
    utc=True, errors="coerce",
    format="mixed"
)

for d in [fixtures, odds]:

    d["home_norm"] = [
        map_team(l, t)
        for l, t in zip(d.league, d.home_team)
    ]

    d["away_norm"] = [
        map_team(l, t)
        for l, t in zip(d.league, d.away_team)
    ]

fixtures = fixtures[
    fixtures.league.isin(TEAM_MAPPING)
    & (fixtures.kickoff > NOW)
].copy()

fixtures["vn_date"] = (
    fixtures.kickoff.dt.tz_convert(VN).dt.date
)

fixtures = fixtures[
    fixtures.vn_date.between(TODAY, TOMORROW)
]

odds = odds[
    (odds.capture <= NOW)
    & (odds.capture < odds.kickoff)
    & (odds.kickoff > NOW)
].copy()

known = {}

for league, g in stats[
    stats.season == 2026
].groupby("league"):

    known[league] = (
        set(g.home_team) | set(g.away_team)
    )

out = sqlite3.connect(SHADOW_DB)

out.execute("""
    CREATE TABLE IF NOT EXISTS predictions (
        game_id TEXT NOT NULL,
        captured_at TEXT NOT NULL,
        predicted_at TEXT NOT NULL,
        payload TEXT NOT NULL,
        PRIMARY KEY (game_id, captured_at)
    )
""")

count = 0
saved = 0
signals = {2: 0, 3: 0, 5: 0}

print("=" * 65)
print("V10 AH EFFICIENCY - SHADOW MODE")
print("SBOBET ONLY - MAIN LINE ONLY")
print("KHONG CUOC TIEN THAT")
print("KHONG GUI TELEGRAM")
print("FIXTURES:", len(fixtures))
print("STATS LAST DATE:", stats.date.max())
print("=" * 65)

for f in fixtures.itertuples(index=False):

    candidates = odds[
        (odds.league == f.league)
        & (odds.home_norm == f.home_norm)
        & (odds.away_norm == f.away_norm)
        & (
            (odds.kickoff - f.kickoff)
            .abs().dt.total_seconds()
            <= TIME_TOLERANCE_MINUTES * 60
        )
    ].copy()

    if candidates.empty:
        print("NO ODDS:", f.home_team, f.away_team)
        continue

    if candidates.event_id.nunique() != 1:
        print("AMBIGUOUS EVENT:", f.game_id)
        continue

    latest = candidates.capture.max()

    age = (NOW - latest).total_seconds() / 3600

    if age > MAX_ODDS_AGE_HOURS:
        print("STALE ODDS:", f.game_id)
        continue

    candidates = candidates[
        candidates.capture == latest
    ].copy()

    candidates = (
        candidates.sort_values("id")
        .drop_duplicates("line", keep="last")
    )

    candidates = candidates[
        (candidates.odds_status == "open")
        & np.isfinite(candidates.line)
        & np.isfinite(candidates.home_or_over)
        & np.isfinite(candidates.away_or_under)
        & (candidates.home_or_over > 1)
        & (candidates.away_or_under > 1)
    ].copy()

    if candidates.empty:
        continue

    candidates["balance"] = abs(
        candidates.home_or_over
        - candidates.away_or_under
    )

    main = candidates.sort_values(
        ["balance", "line"]
    ).iloc[0]

    if not {
        f.home_norm, f.away_norm
    }.issubset(known.get(f.league, set())):

        print("UNKNOWN TEAM:", f.game_id)
        continue

    # Chi dung lich su truoc ngay du doan
    # va truoc ngay thi dau.
    cutoff = min(
        NOW.tz_localize(None).normalize(),
        f.kickoff.tz_localize(None).normalize()
    )

    history.clear()

    past = stats[stats.date < cutoff]

    update_history(past)

    feat = prematch_features(
        f.league, f.home_norm, f.away_norm
    )

    if not (
        feat["history_valid"]
        and feat["efficiency_valid"]
    ):
        print("INVALID FEATURES:", f.game_id)
        continue

    home_odds = float(main.home_or_over)
    away_odds = float(main.away_or_under)

    market_home = (
        (1 / home_odds)
        / (1 / home_odds + 1 / away_odds)
    )

    X = pd.DataFrame(
        [{c: feat[c] for c in FEATURES}],
        columns=FEATURES
    )

    X = MODEL["scaler"].transform(X)

    correction = float(
        (X @ MODEL["beta"])[0]
    )

    p_home = float(expit(
        logit(np.clip(
            market_home, 1e-8, 1-1e-8
        )) + 0.50 * correction
    ))

    p_away = 1 - p_home

    p_home_25 = float(expit(
        logit(np.clip(
            market_home, 1e-8, 1-1e-8
        )) + 0.25 * correction
    ))

    p_away_25 = 1 - p_home_25

    edge_home = p_home * home_odds - 1
    edge_away = p_away * away_odds - 1

    side = (
        "HOME" if edge_home >= edge_away
        else "AWAY"
    )

    edge = max(edge_home, edge_away)

    flags = {
        str(t): bool(edge > t / 100)
        for t in [2, 3, 5]
    }

    for t in signals:
        signals[t] += int(flags[str(t)])

    record = {
        "version": MODEL["version"],
        "model_hash": model_hash,
        "game_id": f.game_id,
        "event_id": str(main.event_id),
        "league": f.league,
        "home": f.home_team,
        "away": f.away_team,
        "kickoff": f.kickoff.isoformat(),
        "captured_at": latest.isoformat(),
        "predicted_at": NOW.isoformat(),
        "bookmaker": "sbobet",
        "line": float(main.line),
        "home_odds": home_odds,
        "away_odds": away_odds,
        "market_home": market_home,
        "market_away": 1 - market_home,
        "alpha": 0.50,
        "variant": "V10_LITE_50",
        "v10_home_25": p_home_25,
        "v10_away_25": p_away_25,
        "v10_home": p_home,
        "v10_away": p_away,
        "edge_home": edge_home,
        "edge_away": edge_away,
        "best_side": side,
        "best_edge": edge,
        "thresholds": flags,
        "home_history": feat["home_history"],
        "away_history": feat["away_history"],
        "feature_cutoff": cutoff.isoformat(),
        "features": {
            c: float(feat[c])
            for c in FEATURES
        },
        "shadow_only": True
    }

    cur = out.execute("""
        INSERT OR IGNORE INTO predictions
        VALUES (?, ?, ?, ?)
    """, (
        f.game_id,
        latest.isoformat(),
        NOW.isoformat(),
        json.dumps(record, allow_nan=False)
    ))

    saved += cur.rowcount
    count += 1

    print("\n" + "-" * 65)
    print(f.home_team, "vs", f.away_team)
    print("KICKOFF VN:",
          f.kickoff.tz_convert(VN))
    print("MAIN LINE:", main.line)
    print("ODDS:", home_odds, "/", away_odds)
    print("HISTORY:",
          feat["home_history"],
          feat["away_history"])
    print("MARKET HOME:", f"{market_home:.2%}")
    print("V10 HOME:", f"{p_home:.2%}")
    print("V10 AWAY:", f"{p_away:.2%}")
    print("EDGE HOME:", f"{edge_home:+.2%}")
    print("EDGE AWAY:", f"{edge_away:+.2%}")
    print("SHADOW 2%:", flags["2"])
    print("SHADOW 3%:", flags["3"])
    print("SHADOW 5%:", flags["5"])

out.commit()
out.close()

print("\n" + "=" * 65)
print("MATCHES PREDICTED:", count)
print("NEW RECORDS:", saved)

for t, n in signals.items():
    print(f"SHADOW EDGE {t}%:", n)

print("DATABASE:", SHADOW_DB)
print("HOAN TAT V10 LITE 50 SHADOW MODE")
