import sqlite3
import pandas as pd
from pathlib import Path
from team_aliases import canonical_team

LEAGUES = {
    "E0": "Premier League",
    "SP1": "La Liga",
    "D1": "Bundesliga",
    "I1": "Serie A",
    "F1": "Ligue 1",
}

frames = []

for path in sorted(Path("data/history").glob("*.csv")):
    season, code = path.stem.split("_")
    df = pd.read_csv(path)
    df = df.rename(columns={
        "Date": "date",
        "HomeTeam": "home_team",
        "AwayTeam": "away_team",
        "FTHG": "home_score",
        "FTAG": "away_score",
    })

    df["date"] = pd.to_datetime(
        df["date"], dayfirst=True, format="mixed",
        errors="coerce"
    )
    df["league"] = LEAGUES[code]
    df["season"] = 2000 + int(season[:2])
    df["source"] = "football_data"
    frames.append(df)

with sqlite3.connect("data/football.db") as conn:
    current = pd.read_sql_query("""
        SELECT date, league, season,
               home_team, away_team,
               home_score, away_score
        FROM api_ninjas_fixtures
        WHERE LOWER(status) IN ('final', 'completed')
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
    """, conn)

current["date"] = pd.to_datetime(
    current["date"], format="mixed",
    errors="coerce", utc=True
).dt.tz_localize(None).dt.normalize()

current["source"] = "api_ninjas"
frames.append(current)

cols = [
    "date", "league", "season",
    "home_team", "away_team",
    "home_score", "away_score", "source"
]

df = pd.concat(
    [f[cols] for f in frames],
    ignore_index=True
)

df = df.dropna(subset=cols)

df["home_id"] = df["home_team"].map(canonical_team)
df["away_id"] = df["away_team"].map(canonical_team)

before = len(df)

df = df.drop_duplicates(subset=[
    "date", "league", "home_id", "away_id"
])

df = df.sort_values("date").reset_index(drop=True)

df.to_csv("data/dataset_v6.csv", index=False)

print("TONG SO TRAN:", len(df))
print("TRUNG LAP DA XOA:", before - len(df))
print("TU NGAY:", df.date.min())
print("DEN NGAY:", df.date.max())
print("\nTHEO MUA:")
print(df.groupby("season").size())
print("\nTHEO GIAI:")
print(df.groupby("league").size())
print("\nTHEO NGUON:")
print(df.groupby("source").size())
print("\nDA TAO: data/dataset_v6.csv")
