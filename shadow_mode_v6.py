from v6_features import load_history, build_match_features
import sqlite3
import unicodedata
import re
import heapq
from pathlib import Path
from datetime import timedelta

import joblib
import numpy as np
import pandas as pd
from scipy.stats import poisson, skellam

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "data" / "football.db"
SHADOW_DB = BASE / "data" / "shadow.db"
V2_PATH = BASE / "models" / "asian_handicap_model_v2.pkl"
V4_PATH = BASE / "models" / "goal_model_v4.pkl"

TZ = "Asia/Ho_Chi_Minh"
THRESHOLD = 0.60
TIME_TOLERANCE_MINUTES = 15
MAX_GOALS = 10

ALIASES = {
    "rc deportivo de la coruna": "la coruna",
    "deportivo la coruna": "la coruna",
    "as monaco": "monaco",
    "tsg hoffenheim": "hoffenheim",
    "as roma": "roma",
    "brighton & hove albion": "brighton",
    "newcastle united": "newcastle",
    "tottenham hotspur": "tottenham",
    "aj auxerre": "auxerre",
    "sc freiburg": "freiburg",
    "afc bournemouth": "bournemouth",
    "stade rennais": "stade rennes",
}

def norm_team(value):
    from team_aliases import canonical_team

    aliases = {
        "coventry": "Coventry City",
        "ipswich": "Ipswich Town",
    }

    value = str(value).strip()
    value = aliases.get(value.lower(), value)

    return canonical_team(value)


def dt_utc(value):
    return pd.to_datetime(value, utc=True, errors="coerce")

def match_dt(match):
    return dt_utc(match.get("start_time") or match.get("date"))

def summarize(history, v4=False):
    if not history:
        return {
            "played": 0,
            "form_points": 1.35 if v4 else 0.0,
            "goals_avg": 1.40 if v4 else 0.0,
            "conceded_avg": 1.40 if v4 else 0.0,
        }
    n = len(history)
    return {
        "played": n,
        "form_points": sum(x["points"] for x in history) / n,
        "goals_avg": sum(x["goals_for"] for x in history) / n,
        "conceded_avg": sum(x["goals_against"] for x in history) / n,
    }

def team_history(matches, team, before, venue=None, last_n=5, v4=False):
    out = []
    for m in matches:
        if m.get("status") != "final":
            continue
        if m.get("home_score") is None or m.get("away_score") is None:
            continue
        if venue == "home" and m["home_team"] != team:
            continue
        if venue == "away" and m["away_team"] != team:
            continue
        if venue is None and team not in (m["home_team"], m["away_team"]):
            continue
        md = match_dt(m)
        if pd.isna(md):
            continue
        # V4 training excludes results until three hours after kickoff.
        if v4:
            if md + pd.Timedelta(hours=3) >= before:
                continue
        elif md >= before:
            continue
        hs, aws = int(m["home_score"]), int(m["away_score"])
        if m["home_team"] == team:
            gf, ga = hs, aws
        else:
            gf, ga = aws, hs
        pts = 3 if gf > ga else 1 if gf == ga else 0
        out.append({"datetime": md, "points": pts,
                    "goals_for": gf, "goals_against": ga})
    out.sort(key=lambda x: x["datetime"], reverse=True)
    return out if last_n is None else out[:last_n]

V2_FEATURES = [
    "home_played", "away_played",
    "home_form_points", "away_form_points",
    "home_goals_avg", "away_goals_avg",
    "home_conceded_avg", "away_conceded_avg",
    "home_home_played", "home_home_form_points",
    "away_away_played", "away_away_form_points",
    "home_home_goals_avg", "home_home_conceded_avg",
    "away_away_goals_avg", "away_away_conceded_avg",
]

def build_v2_features(match, matches):
    before = match_dt(match)
    h, a = match["home_team"], match["away_team"]
    ha = summarize(team_history(matches, h, before))
    aa = summarize(team_history(matches, a, before))
    hh = summarize(team_history(matches, h, before, venue="home"))
    aa_away = summarize(team_history(matches, a, before, venue="away"))
    return {
        "home_played": ha["played"], "away_played": aa["played"],
        "home_form_points": ha["form_points"], "away_form_points": aa["form_points"],
        "home_goals_avg": ha["goals_avg"], "away_goals_avg": aa["goals_avg"],
        "home_conceded_avg": ha["conceded_avg"], "away_conceded_avg": aa["conceded_avg"],
        "home_home_played": hh["played"], "home_home_form_points": hh["form_points"],
        "away_away_played": aa_away["played"], "away_away_form_points": aa_away["form_points"],
        "home_home_goals_avg": hh["goals_avg"], "home_home_conceded_avg": hh["conceded_avg"],
        "away_away_goals_avg": aa_away["goals_avg"], "away_away_conceded_avg": aa_away["conceded_avg"],
    }

def build_elo(matches):
    ratings, snapshots, pending = {}, {}, []
    counter = 0
    ordered = sorted(
        [m for m in matches if not pd.isna(match_dt(m))],
        key=match_dt
    )
    for m in ordered:
        now = match_dt(m)
        while pending and pending[0][0] < now:
            _, _, home, away, change = heapq.heappop(pending)
            ratings[home] = ratings.get(home, 1500.0) + change
            ratings[away] = ratings.get(away, 1500.0) - change
        home, away = m["home_team"], m["away_team"]
        rh, ra = ratings.get(home, 1500.0), ratings.get(away, 1500.0)
        snapshots[m["game_id"]] = {
            "home_elo": rh, "away_elo": ra, "elo_difference": rh - ra
        }
        if m.get("status") != "final" or m.get("home_score") is None or m.get("away_score") is None:
            continue
        hs, aws = int(m["home_score"]), int(m["away_score"])
        expected = 1 / (1 + 10 ** ((ra - rh - 65) / 400))
        actual = 1.0 if hs > aws else 0.5 if hs == aws else 0.0
        change = 20 * (actual - expected)
        counter += 1
        heapq.heappush(pending, (
            now + pd.Timedelta(hours=3), counter, home, away, change
        ))
    return snapshots

def opponent_strength(matches, team, before, elo, last_n):
    hist = []
    for m in matches:
        if m.get("status") != "final" or m.get("home_score") is None or m.get("away_score") is None:
            continue
        if team not in (m["home_team"], m["away_team"]):
            continue
        md = match_dt(m)
        if pd.isna(md) or md + pd.Timedelta(hours=3) >= before:
            continue
        snap = elo.get(m["game_id"])
        if snap is None:
            continue
        opp = snap["away_elo"] if m["home_team"] == team else snap["home_elo"]
        hist.append((md, opp))
    hist.sort(key=lambda x: x[0], reverse=True)
    vals = [x[1] for x in hist[:last_n]]
    return float(np.mean(vals)) if vals else 1500.0

def build_v4_features(match, matches, elo):
    before = match_dt(match)
    home, away = match["home_team"], match["away_team"]
    h_all = summarize(team_history(matches, home, before, v4=True), v4=True)
    a_all = summarize(team_history(matches, away, before, v4=True), v4=True)
    h_home = summarize(team_history(matches, home, before, venue="home", v4=True), v4=True)
    a_away = summarize(team_history(matches, away, before, venue="away", v4=True), v4=True)
    result = {
        "home_played": h_all["played"], "away_played": a_all["played"],
        "home_form_points": h_all["form_points"], "away_form_points": a_all["form_points"],
        "home_goals_avg": h_all["goals_avg"], "away_goals_avg": a_all["goals_avg"],
        "home_conceded_avg": h_all["conceded_avg"], "away_conceded_avg": a_all["conceded_avg"],
        "home_home_played": h_home["played"], "home_home_form_points": h_home["form_points"],
        "away_away_played": a_away["played"], "away_away_form_points": a_away["form_points"],
        "home_home_goals_avg": h_home["goals_avg"], "home_home_conceded_avg": h_home["conceded_avg"],
        "away_away_goals_avg": a_away["goals_avg"], "away_away_conceded_avg": a_away["conceded_avg"],
    }
    for side, team in [("home", home), ("away", away)]:
        for period, n in [("last10", 10), ("season", None)]:
            stats = summarize(team_history(matches, team, before, last_n=n, v4=True), v4=True)
            for metric, value in stats.items():
                result[f"{side}_{period}_{metric}"] = value
    result.update(elo.get(match["game_id"], {
        "home_elo": 1500.0, "away_elo": 1500.0, "elo_difference": 0.0
    }))
    for side, team in [("home", home), ("away", away)]:
        for n in [5, 10]:
            result[f"{side}_opponent_elo_{n}"] = opponent_strength(
                matches, team, before, elo, n
            )
    return result

def split_line(line):
    q = round(float(line) * 4)
    if abs(float(line) * 4 - q) < 1e-7 and q % 2:
        return [float(line) - 0.25, float(line) + 0.25]
    return [float(line)]

def result_unit(value, line, market, side):
    # side 0 = HOME/OVER, side 1 = AWAY/UNDER
    if market == "asian_handicap":
        adjusted = value + line if side == 0 else -value - line
    else:
        adjusted = value - line if side == 0 else line - value
    if adjusted > 1e-8:
        return 1.0
    if adjusted < -1e-8:
        return -1.0
    return 0.0

def settle(value, line, market, side):
    parts = [result_unit(value, part, market, side) for part in split_line(line)]
    return float(sum(parts) / len(parts))

def outcome_probs(values, probs, line, market, side):
    cats = {"full_win": 0.0, "half_win": 0.0, "push": 0.0,
            "half_loss": 0.0, "full_loss": 0.0}
    for value, p in zip(values, probs):
        r = settle(value, line, market, side)
        key = {1.0: "full_win", 0.5: "half_win", 0.0: "push",
               -0.5: "half_loss", -1.0: "full_loss"}[r]
        cats[key] += float(p)
    return cats

def ev_of(cats, odds):
    return (
        cats["full_win"] * (odds - 1)
        + cats["half_win"] * (odds - 1) / 2
        - cats["half_loss"] * 0.5
        - cats["full_loss"]
    )

def poisson_distributions(h, a, max_goals=MAX_GOALS):
    hg = np.arange(max_goals + 1)
    ag = np.arange(max_goals + 1)
    ph = poisson.pmf(hg, h)
    pa = poisson.pmf(ag, a)
    matrix = np.outer(ph, pa)
    matrix /= matrix.sum()
    diff_values = np.arange(-max_goals, max_goals + 1)
    diff_probs = np.array([
        matrix[np.arange(max_goals + 1), np.arange(max_goals + 1) - d]
        .sum() if False else 0.0 for d in diff_values
    ])
    # Sum exact score matrix into goal-difference and total-goals distributions.
    diff_probs = []
    total_probs = []
    for d in diff_values:
        diff_probs.append(sum(matrix[x, y] for x in hg for y in ag if x - y == d))
    total_values = np.arange(2 * max_goals + 1)
    for t in total_values:
        total_probs.append(sum(matrix[x, y] for x in hg for y in ag if x + y == t))
    return matrix, diff_values, np.array(diff_probs), total_values, np.array(total_probs)

def mixture_distribution(v2, v4):
    # Both distributions use the same finite support for goals and goal differences.
    return tuple((x, 0.5 * p2 + 0.5 * p4) for x, p2, p4 in zip(v2[::2], v2[1::2], v4[1::2]))

def init_shadow_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS shadow_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            game_id TEXT NOT NULL,
            market_type TEXT NOT NULL,
            model TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            kickoff TEXT NOT NULL,
            home_team TEXT NOT NULL,
            away_team TEXT NOT NULL,
            line REAL NOT NULL,
            home_price REAL NOT NULL,
            away_price REAL NOT NULL,
            selected_side TEXT,
            selected_odds REAL,
            win_probability REAL,
            ev REAL,
            full_win_p REAL,
            half_win_p REAL,
            push_p REAL,
            half_loss_p REAL,
            full_loss_p REAL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            actual_result TEXT,
            profit REAL,
            settled_at TEXT,
            UNIQUE(event_id, market_type, model, captured_at)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shadow_status ON shadow_predictions(status)")
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_shadow_unique_signal
        ON shadow_predictions(event_id, market_type, model)
    """)
    conn.commit()

def main():
    for p in [DB_PATH, V2_PATH, V4_PATH]:
        if not p.exists():
            raise FileNotFoundError(p)

    v2 = joblib.load(V2_PATH)
    v4 = joblib.load(V4_PATH)
    if len(v2["features"]) != 16 or len(v4["features"]) != 39:
        raise ValueError("Feature count model khong dung: V2 phai 16, V4 phai 39.")


    v6_models = {
        "V6_RF": joblib.load("models/v6_random_forest.pkl"),
        "V6_POISSON": joblib.load("models/v6_poisson.pkl"),
        "V6_GB": joblib.load("models/v6_gradient_boosting.pkl"),
    }

    v6_dataset = pd.read_csv("data/dataset_v6.csv")

    for name, model in v6_models.items():
        assert len(model["features"]) == 85
        print("MODEL OK:", name)

    now = pd.Timestamp.now(tz="UTC")
    vn_now = now.tz_convert(TZ)
    day0 = vn_now.date()
    day1 = day0 + timedelta(days=1)

    src = sqlite3.connect(DB_PATH)
    src.row_factory = sqlite3.Row
    fixtures = [dict(r) for r in src.execute("""
        SELECT game_id, date, start_time, home_team, away_team,
               home_score, away_score, status
        FROM api_ninjas_fixtures
    """).fetchall()]
    odds = [dict(r) for r in src.execute("""
        SELECT event_id, league, match_date, home_team, away_team,
               bookmaker, market_type, line, home_or_over,
               away_or_under, odds_status, captured_at
        FROM odds_history
        WHERE LOWER(bookmaker)='sbobet'
          AND LOWER(odds_status)='open'
          AND LOWER(market_type) IN ('asian_handicap','totals')
          AND line IS NOT NULL
          AND home_or_over > 1 AND away_or_under > 1
        ORDER BY captured_at DESC
    """).fetchall()]
    src.close()

    # Only scheduled fixtures today/tomorrow in Vietnam time.
    upcoming = []
    for f in fixtures:
        kickoff = match_dt(f)
        if pd.isna(kickoff) or f.get("status") != "scheduled" or kickoff <= now:
            continue
        local_day = kickoff.tz_convert(TZ).date()
        if day0 <= local_day <= day1:
            upcoming.append((f, kickoff))

    if not upcoming:
        print("Khong co fixtures scheduled hom nay/ngay mai.")
        return

    # Join odds to fixture by normalized home/away and <=15 minute kickoff gap.
    fixture_lookup = {}
    for f, kickoff in upcoming:
        fixture_lookup.setdefault((norm_team(f["home_team"]), norm_team(f["away_team"])), []).append((f, kickoff))

    joined = []
    for o in odds:
        if str(o["bookmaker"]).lower() != "sbobet":
            continue
        key = (norm_team(o["home_team"]), norm_team(o["away_team"]))
        candidates = fixture_lookup.get(key, [])
        odt = dt_utc(o["match_date"])
        if pd.isna(odt):
            continue
        valid = [(f, k) for f, k in candidates if abs((k - odt).total_seconds()) <= TIME_TOLERANCE_MINUTES * 60]
        if not valid:
            continue
        f, kickoff = min(valid, key=lambda z: abs((z[1] - odt).total_seconds()))
        cap = dt_utc(o["captured_at"])
        if pd.isna(cap) or cap > now or cap > kickoff:
            continue
        joined.append((o, f, kickoff, cap))

    # Latest captured snapshot per event/market; within it select most balanced line.
    groups = {}
    for item in joined:
        o, f, kickoff, cap = item
        key = (str(o["event_id"]), str(o["market_type"]).lower())
        groups.setdefault(key, []).append(item)

    mainlines = []
    for key, items in groups.items():
        latest_cap = max(x[3] for x in items)
        latest_items = [x for x in items if x[3] == latest_cap]
        chosen = min(latest_items, key=lambda x: abs(float(x[0]["home_or_over"]) - float(x[0]["away_or_under"])))
        mainlines.append(chosen)

    print("Fixtures upcoming:", len(upcoming))
    print("Odds joined:", len(joined))
    print("Mainlines:", len(mainlines))

    # Build V4 ELO snapshots once.
    elo = build_elo(fixtures)

    out = sqlite3.connect(SHADOW_DB)
    init_shadow_db(out)
    saved = 0

    for odd, fixture, kickoff, captured in mainlines:
        market = str(odd["market_type"]).lower()
        line = float(odd["line"])
        p_home = float(odd["home_or_over"])
        p_away = float(odd["away_or_under"])

        f2 = build_v2_features(fixture, fixtures)
        f4 = build_v4_features(fixture, fixtures, elo)
        X2 = pd.DataFrame([[f2[c] for c in v2["features"]]], columns=v2["features"])
        X4 = pd.DataFrame([[f4[c] for c in v4["features"]]], columns=v4["features"])

        h2 = float(np.clip(v2["home_model"].predict(X2)[0], 1e-6, None))
        a2 = float(np.clip(v2["away_model"].predict(X2)[0], 1e-6, None))
        h4 = float(np.clip(v4["home_model"].predict(X4)[0], 1e-6, None))
        a4 = float(np.clip(v4["away_model"].predict(X4)[0], 1e-6, None))

        dist2 = poisson_distributions(h2, a2)
        dist4 = poisson_distributions(h4, a4)

        # Build exact 50/50 mixture of score matrices, then derive market distributions.
        matrix = 0.5 * dist2[0] + 0.5 * dist4[0]
        model_dists = {
            "V2": (dist2[0], dist2[1], dist2[2], dist2[3], dist2[4]),
            "V4": (dist4[0], dist4[1], dist4[2], dist4[3], dist4[4]),
        }
        diff_values = dist2[1]
        total_values = dist2[3]
        mix_diff = 0.5 * dist2[2] + 0.5 * dist4[2]
        mix_total = 0.5 * dist2[4] + 0.5 * dist4[4]
        model_dists["V5"] = (matrix, diff_values, mix_diff, total_values, mix_total)


        v6_date = pd.Timestamp(fixture["date"]).normalize()

        load_history(v6_dataset, v6_date)

        f6 = build_match_features(
            fixture["home_team"],
            fixture["away_team"],
            v6_date
        )

        for name, model in v6_models.items():
            X6 = pd.DataFrame(
                [[f6[c] for c in model["features"]]],
                columns=model["features"]
            )

            h6 = float(np.clip(
                model["home_model"].predict(X6)[0],
                0.05, None
            ))

            a6 = float(np.clip(
                model["away_model"].predict(X6)[0],
                0.05, None
            ))

            model_dists[name] = poisson_distributions(h6, a6)

        for model_name, d in model_dists.items():
            if market == "asian_handicap":
                values, probs = d[1], d[2]
            else:
                values, probs = d[3], d[4]

            sides = []
            for side, price in [(0, p_home), (1, p_away)]:
                cats = outcome_probs(values, probs, line, market, side)
                win_prob = cats["full_win"] + cats["half_win"]
                ev = ev_of(cats, price)
                if win_prob >= THRESHOLD and ev > 0:
                    sides.append((ev, win_prob, side, price, cats))

            if sides:
                ev, win_prob, side, price, cats = max(sides, key=lambda z: z[0])
                side_name = ("HOME" if side == 0 else "AWAY") if market == "asian_handicap" else ("OVER" if side == 0 else "UNDER")
                status = "PENDING"
            else:
                side_name, price, win_prob, ev = None, None, None, None
                cats = {k: None for k in ["full_win", "half_win", "push", "half_loss", "full_loss"]}
                status = "NO_BET"

            out.execute("""
                INSERT INTO shadow_predictions (
                    event_id, game_id, market_type, model, captured_at,
                    kickoff, home_team, away_team, line, home_price, away_price,
                    selected_side, selected_odds, win_probability, ev,
                    full_win_p, half_win_p, push_p, half_loss_p, full_loss_p, status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(event_id, market_type, model)
            DO UPDATE SET
                captured_at = excluded.captured_at,
                line = excluded.line,
                home_price = excluded.home_price,
                away_price = excluded.away_price,
                selected_side = excluded.selected_side,
                selected_odds = excluded.selected_odds,
                win_probability = excluded.win_probability,
                ev = excluded.ev,
                full_win_p = excluded.full_win_p,
                half_win_p = excluded.half_win_p,
                push_p = excluded.push_p,
                half_loss_p = excluded.half_loss_p,
                full_loss_p = excluded.full_loss_p,
                status = excluded.status
            WHERE shadow_predictions.status != 'SETTLED'
            """, (
                str(odd["event_id"]), str(fixture["game_id"]), market, model_name,
                captured.isoformat(), kickoff.isoformat(),
                fixture["home_team"], fixture["away_team"], line, p_home, p_away,
                side_name, price, win_prob, ev,
                cats["full_win"], cats["half_win"], cats["push"],
                cats["half_loss"], cats["full_loss"], status
            ))
            saved += out.total_changes

    out.commit()
    out.close()
    print("Da ghi/kiem tra shadow predictions.")
    print("Shadow DB:", SHADOW_DB)
    print("Nguong:", THRESHOLD, "| SBOBET only | mainline only | Telegram OFF")

if __name__ == "__main__":
    main()
