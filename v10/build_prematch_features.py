from pathlib import Path
from collections import defaultdict

import numpy as np
import pandas as pd
import joblib

BASE = Path(__file__).resolve().parent

MODEL = joblib.load(
    BASE / "models/v10_ah_efficiency.pkl"
)

FEATURES = MODEL["features"]

assert len(FEATURES) == 48

# Tai su dung ham tinh features goc
source = (
    BASE / "build_efficiency_features.py"
).read_text(encoding="utf-8")

start = source.index("def features(")
end = source.index("reports = []", start)

history = defaultdict(list)
WINDOWS = [5, 10, 20]

exec(source[start:end])

stats = pd.read_csv(
    BASE / "data/advanced_match_stats.csv"
)

stats["date"] = pd.to_datetime(
    stats.date
).dt.normalize()

stats = stats.sort_values("date")


def update_history(games):

    for r in games.itertuples(index=False):

        if not r.stats_valid:
            continue

        if not np.isfinite([
            r.home_score, r.away_score
        ]).all():
            continue

        history[(r.league, r.home_team)].append([
            r.home_shots,
            r.away_shots,
            r.home_sot,
            r.away_sot,
            r.home_score,
            r.away_score
        ])

        history[(r.league, r.away_team)].append([
            r.away_shots,
            r.home_shots,
            r.away_sot,
            r.home_sot,
            r.away_score,
            r.home_score
        ])


def prematch_features(league, home, away):

    row = {}

    row.update(features(
        league, home, "home"
    ))

    row.update(features(
        league, away, "away"
    ))

    row["home_history"] = len(
        history[(league, home)]
    )

    row["away_history"] = len(
        history[(league, away)]
    )

    row["history_valid"] = (
        row["home_history"] >= 5
        and row["away_history"] >= 5
    )

    row["efficiency_valid"] = bool(
        np.isfinite([
            row[c] for c in FEATURES
        ]).all()
    )

    return row


def self_test():

    history.clear()
    reports = []

    for date, games in stats.groupby(
        "date", sort=True
    ):

        for r in games.itertuples(index=False):

            if r.season != 2026:
                continue

            row = {
                "date": date,
                "league": r.league,
                "home_team": r.home_team,
                "away_team": r.away_team
            }

            row.update(prematch_features(
                r.league,
                r.home_team,
                r.away_team
            ))

            reports.append(row)

        update_history(games)

    test = pd.DataFrame(reports)

    ref = pd.read_csv(
        BASE / "data/efficiency_features.csv"
    )

    shots = pd.read_csv(
        BASE / "data/shot_features.csv"
    )

    keys = [
        "date", "league",
        "home_team", "away_team"
    ]

    for d in [ref, shots]:
        d["date"] = pd.to_datetime(d.date)

    ref = ref[ref.season == 2026]

    merged = test.merge(
        ref[keys + FEATURES + [
            "efficiency_valid"
        ]],
        on=keys,
        suffixes=("_new", "_ref"),
        validate="one_to_one"
    )

    assert len(merged) == len(test) == len(ref)

    a = merged[
        [c+"_new" for c in FEATURES]
    ].to_numpy()

    b = merged[
        [c+"_ref" for c in FEATURES]
    ].to_numpy()

    np.testing.assert_allclose(
        a, b,
        rtol=0,
        atol=1e-12,
        equal_nan=True
    )

    assert (
        merged.efficiency_valid_new
        == merged.efficiency_valid_ref
    ).all()

    check = test.merge(
        shots[keys + ["history_valid"]],
        on=keys,
        suffixes=("_new", "_ref"),
        validate="one_to_one"
    )

    assert len(check) == len(test)

    assert (
        check.history_valid_new
        == check.history_valid_ref
    ).all()

    valid = (
        test.history_valid
        & test.efficiency_valid
    )

    print("V10 PREMATCH SELF TEST")
    print("TEST MATCHES:", len(test))
    print("FEATURES:", len(FEATURES))
    print("MAX FEATURE ERROR:",
          np.nanmax(np.abs(a-b)))
    print("HISTORY VALID:",
          test.history_valid.sum())
    print("EFFICIENCY VALID:",
          test.efficiency_valid.sum())
    print("V10 VALID:", valid.sum())
    print("FEATURE CHECK: OK")
    print("HISTORY CHECK: OK")
    print("KHONG SUA MODEL")
    print("KHONG GUI TELEGRAM")


if __name__ == "__main__":
    self_test()
