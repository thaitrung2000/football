from pathlib import Path
import pandas as pd

LEAGUES = {
    "E0": "Premier League",
    "SP1": "La Liga",
    "D1": "Bundesliga",
    "I1": "Serie A",
    "F1": "Ligue 1"
}

COLS = {
    "HomeTeam": "home_team",
    "AwayTeam": "away_team",
    "FTHG": "home_score",
    "FTAG": "away_score",
    "HS": "home_shots",
    "AS": "away_shots",
    "HST": "home_sot",
    "AST": "away_sot",
    "HC": "home_corners",
    "AC": "away_corners",
    "HF": "home_fouls",
    "AF": "away_fouls",
    "HY": "home_yellow",
    "AY": "away_yellow",
    "HR": "home_red",
    "AR": "away_red"
}

frames = []

for p in Path("data").rglob("*.csv"):

    try:
        d = pd.read_csv(p, low_memory=False)
    except Exception:
        continue

    required = {"Div", "Date", *COLS.keys()}

    if not required.issubset(d.columns):
        continue

    d = d[["Div", "Date", *COLS.keys()]].copy()

    d["league"] = d.Div.map(LEAGUES)

    d["date"] = pd.to_datetime(
        d.Date,
        dayfirst=True,
        format="mixed",
        errors="coerce"
    ).dt.normalize()

    d = d.rename(columns=COLS)

    d = d.drop(columns=["Div", "Date"])

    frames.append(d)

assert frames, "KHONG TIM THAY DATA"

d = pd.concat(frames, ignore_index=True)

d = d.dropna(subset=[
    "date", "league", "home_team", "away_team"
])

keys = [
    "date", "league",
    "home_team", "away_team"
]

assert not d.duplicated(keys).any()

d["season"] = (
    d.date.dt.year
    - (d.date.dt.month < 7).astype(int)
)

stats = list(COLS.values())[2:]

for c in stats:
    d[c] = pd.to_numeric(
        d[c], errors="coerce"
    )

valid = d[stats].notna().all(axis=1)

valid &= (d[stats] >= 0).all(axis=1)

valid &= d.home_sot <= d.home_shots
valid &= d.away_sot <= d.away_shots

d["stats_valid"] = valid

d = d.sort_values(keys)

d.to_csv(
    "data/advanced_match_stats.csv",
    index=False
)

print("SO FILE:", len(frames))
print("TONG TRAN:", len(d))
print("TRAN HOP LE:", valid.sum())
print("TRAN KHONG HOP LE:", (~valid).sum())

print("\nTHEO MUA:")
print(d.groupby("season").agg(
    matches=("date", "size"),
    valid=("stats_valid", "sum")
))

print("\nTHEO GIAI:")
print(d.groupby("league").agg(
    matches=("date", "size"),
    valid=("stats_valid", "sum")
))

print("\nHOAN TAT ADVANCED STATS")
