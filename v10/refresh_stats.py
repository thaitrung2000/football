from pathlib import Path
from io import BytesIO
import subprocess
import sys
import tempfile

import requests
import pandas as pd

BASE = Path(__file__).resolve().parent
HISTORY = BASE / "data/history"

SEASON = "2627"
LEAGUES = ["E0", "SP1", "D1", "I1", "F1"]

REQUIRED = [
    "Div", "Date", "HomeTeam", "AwayTeam",
    "FTHG", "FTAG", "HS", "AS", "HST", "AST",
    "HC", "AC", "HF", "AF", "HY", "AY",
    "HR", "AR"
]

print("V10 STATS REFRESH")

with tempfile.TemporaryDirectory(dir=BASE) as tmp:

    tmp = Path(tmp)

    for league in LEAGUES:

        url = (
            "https://www.football-data.co.uk/"
            f"mmz4281/{SEASON}/{league}.csv"
        )

        response = requests.get(url, timeout=60)
        response.raise_for_status()

        df = pd.read_csv(BytesIO(response.content))

        missing = set(REQUIRED) - set(df.columns)

        if missing:
            raise ValueError(f"{league}: {missing}")

        df = df.dropna(
            subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"]
        ).copy()

        dates = pd.to_datetime(
            df.Date, dayfirst=True,
            format="mixed", errors="raise"
        )

        assert len(df) > 0
        assert df.Div.eq(league).all()
        assert not df.duplicated(
            ["Date", "HomeTeam", "AwayTeam"]
        ).any()

        filename = f"{SEASON}_{league}.csv"
        old_path = HISTORY / filename

        if old_path.exists():

            old = pd.read_csv(old_path).dropna(
                subset=["HomeTeam", "AwayTeam",
                        "FTHG", "FTAG"]
            )

            keys = ["Date", "HomeTeam", "AwayTeam"]

            old_keys = set(map(tuple, old[keys].values))
            new_keys = set(map(tuple, df[keys].values))

            if not old_keys.issubset(new_keys):
                raise ValueError(
                    f"{league}: HISTORICAL MATCHES MISSING"
                )

        (tmp / filename).write_bytes(response.content)

        print(
            league,
            "MATCHES:", len(df),
            "LAST DATE:", dates.max().date()
        )

    for file in tmp.glob("*.csv"):
        file.replace(HISTORY / file.name)

for script in [
    "build_advanced_stats.py",
    "build_shot_features.py",
    "build_efficiency_features.py"
]:
    subprocess.run(
        [sys.executable, script],
        cwd=BASE,
        check=True
    )

print("HOAN TAT V10 STATS REFRESH")
print("KHONG HUAN LUYEN LAI MODEL")
