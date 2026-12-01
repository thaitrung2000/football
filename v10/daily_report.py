import os
import sqlite3
import pandas as pd
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = Path(__file__).resolve().parent / "data"
VN = timezone(timedelta(hours=7))

def read_csv(name):
    path = BASE / name
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()

def report(prefix, title):
    lines = ["", title]
    db = BASE / f"{prefix}.db"

    if db.exists():
        with sqlite3.connect(db) as c:
            total, unique = c.execute("""
                SELECT COUNT(*), COUNT(DISTINCT game_id)
                FROM predictions
            """).fetchone()
        lines.append(f"Tran du doan: {unique}")
        lines.append(f"Snapshots: {total}")

    df = read_csv(f"{prefix}_results.csv")
    clv = read_csv(f"{prefix}_clv.csv")
    market = read_csv(f"{prefix}_market.csv")

    for threshold in [2, 3, 5]:
        lines.append(f"\nEDGE > {threshold}%")

        if df.empty:
            lines.append("Chua co tin hieu")
            continue

        selected = df[df["threshold"] == threshold]
        settled = selected[selected["profit"].notna()]
        pending = len(selected) - len(settled)

        lines.append(f"Tin hieu: {len(selected)}")
        lines.append(f"Cho ket qua: {pending}")
        lines.append(f"Da quyet toan: {len(settled)}")

        if settled.empty:
            lines.append("ROI: N/A")
            continue

        counts = settled["result"].astype(str).str.upper().value_counts()

        for key, label in [
            ("FULL_WIN", "Thang du"),
            ("HALF_WIN", "Thang nua"),
            ("PUSH", "Hoa tien"),
            ("HALF_LOSS", "Thua nua"),
            ("FULL_LOSS", "Thua du"),
        ]:
            lines.append(f"{label}: {counts.get(key, 0)}")

        profit = settled["profit"].sum()
        roi = profit / len(settled)

        lines.append(f"Loi nhuan: {profit:+.2f}u")
        lines.append(f"ROI: {roi:+.2%}")

        if not clv.empty:
            subset = clv[
                (clv["threshold"] == threshold) &
                (clv["clv_status"] == "LAST_OBSERVED")
            ]
            values = subset["clv_proxy"].dropna()
            if len(values):
                lines.append(f"CLV proxy: {values.mean():+.2%}")
                lines.append(f"Mau CLV: {len(values)}")
            else:
                lines.append("CLV proxy: N/A")

    lines.append("\nSO SANH VOI SBOBET")

    if not market.empty and market["weight"].sum() > 0:
        weight = market["weight"].sum()

        for metric in ["ll", "brier"]:
            m = market[f"market_{metric}"].sum() / weight
            v = market[f"v10_{metric}"].sum() / weight

            label = "Log Loss" if metric == "ll" else "Brier"
            lines.append(f"{label}:")
            lines.append(f"SBOBET: {m:.5f}")
            lines.append(f"V10: {v:.5f}")
            lines.append(f"Gap: {v-m:+.5f}")
    else:
        lines.append("Log Loss: N/A")
        lines.append("Brier Score: N/A")

    return lines

now = datetime.now(VN)

lines = [
    "V10 DAILY REPORT",
    "=" * 24,
    now.strftime("%d/%m/%Y %H:%M (VN)"),
    "SBOBET - Handicap main line",
    "Bao cao luy ke",
]

lines += report("shadow_v10", "V10 CHINH - 2 NGAY")
lines += ["=" * 24]
lines += report("shadow_v10_early", "V10 EARLY - 4 NGAY")
lines += report("shadow_v10_lite", "V10 LITE 50% - 2 NGAY")
lines += [
    "=" * 24,
    "Shadow Mode - Khong cuoc tien that",
    "CLV proxy khong phai closing odds chinh thuc.",
]

message = "\n".join(lines)
print(message)

if os.getenv("SEND_TELEGRAM") == "1":
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    if len(message) > 4096:
        raise RuntimeError("BAO CAO QUA DAI")

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": message},
            timeout=30,
        )
    except requests.RequestException:
        raise RuntimeError("LOI KET NOI TELEGRAM") from None

    if response.status_code != 200 or not response.json().get("ok"):
        raise RuntimeError(f"TELEGRAM HTTP {response.status_code}")

    print("DA GUI V10 DAILY REPORT")
else:
    print("DRY RUN - KHONG GUI TELEGRAM")
