from datetime import timedelta as td

import os
import sqlite3
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv

# ==============================
# CONFIG
# ==============================

load_dotenv()

API_KEY = os.getenv("INFERSports_API_KEY")

BASE_URL = "https://api.infersports.dev/v1"
DB_PATH = "data/football.db"

LEAGUES = {
    "ENPL": "Premier League",
    "SPA": "La Liga",
    "GER": "Bundesliga",
    "ITA": "Serie A",
    "FRA": "Ligue 1",
    "UCL": "Champions League",
    "UEL": "Europa League",
    "UECL": "Conference League",
}

MARKETS = "asian_handicap,totals,1x2"

BOOKMAKER_PRIORITY = {
    "sbobet": 1,
    "crown": 2,
    "hkjc": 3,
}

# ==============================
# API
# ==============================

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
})


def api_get(path, params=None):
    response = session.get(
        BASE_URL + path,
        params=params,
        timeout=30
    )
    response.raise_for_status()
    return response.json()


# ==============================
# DATABASE
# ==============================

def init_database():
    os.makedirs("data", exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS odds_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                league TEXT,
                match_date TEXT,
                home_team TEXT,
                away_team TEXT,
                bookmaker TEXT NOT NULL,
                market_type TEXT NOT NULL,
                line REAL,
                home_or_over REAL,
                away_or_under REAL,
                odds_status TEXT,
                captured_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_odds_event
            ON odds_history(event_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_odds_market
            ON odds_history(market_type)
        """)

        conn.commit()


# ==============================
# FILTER
# ==============================

def is_valid_match(event):
    if event.get("status") != "scheduled":
        return False

    scheduled = event.get("scheduled_at")

    if not scheduled:
        return False

    try:
        match_time = datetime.fromisoformat(
            scheduled.replace("Z", "+00:00")
        )

        now = datetime.now(timezone.utc)
        vn_today = (now + td(hours=7)).date()
        vn_match = (match_time.astimezone(timezone.utc) + td(hours=7)).date()

        return (
            match_time > now
            and vn_today <= vn_match <= vn_today + td(days=3)
        )

    except (ValueError, TypeError):
        return False


def valid_prices(market, prices):
    if not isinstance(prices, dict):
        return False

    market_type = market.get("market_type")

    if market_type == "1x2":
        values = [
            prices.get("home"),
            prices.get("draw"),
            prices.get("away"),
        ]

    elif market_type == "asian_handicap":
        values = [
            prices.get("home"),
            prices.get("away"),
        ]

    elif market_type == "totals":
        values = [
            prices.get("over"),
            prices.get("under"),
        ]

    else:
        return False

    return all(
        isinstance(value, (int, float))
        for value in values
    )


# ==============================
# SAVE ODDS
# ==============================

def save_market(conn, event, league, market, captured_at):

    if market.get("status") != "open":
        return 0

    if market.get("period") != "full_time":
        return 0

    bookmaker = str(
        market.get("bookmaker", "")
    ).lower()

    if bookmaker != "sbobet":
        return 0

    prices = market.get("prices", {})

    if not valid_prices(market, prices):
        return 0

    market_type = market.get("market_type")

    if market_type == "totals":
        side_a = prices.get("over")
        side_b = prices.get("under")

    else:
        side_a = prices.get("home")
        side_b = prices.get("away")

    cursor = conn.execute("""
        INSERT INTO odds_history (
            event_id,
            league,
            match_date,
            home_team,
            away_team,
            bookmaker,
            market_type,
            line,
            home_or_over,
            away_or_under,
            odds_status,
            captured_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        event["id"],
        league,
        event.get("scheduled_at"),
        event.get("home_team", {}).get("name"),
        event.get("away_team", {}).get("name"),
        bookmaker,
        market_type,
        market.get("line"),
        side_a,
        side_b,
        market.get("status"),
        captured_at,
    ))

    return cursor.rowcount


# ==============================
# MAIN
# ==============================


def build_query_plan(conn, now):
    vn = timezone(td(hours=7))
    today = now.astimezone(vn).date()
    end = today + td(days=3)

    codes = {name: code for code, name in LEAGUES.items()}
    plan = set()

    rows = conn.execute("""
        SELECT league, start_time
        FROM api_ninjas_fixtures
        WHERE status = 'scheduled'
    """)

    for league, start in rows:
        if league not in codes:
            continue

        try:
            kickoff = datetime.fromisoformat(
                start.replace("Z", "+00:00")
            )

            if kickoff.tzinfo is None:
                continue

            kickoff = kickoff.astimezone(timezone.utc)
            day_vn = kickoff.astimezone(vn).date()

            if kickoff > now and today <= day_vn <= end:
                plan.add((
                    kickoff.date().isoformat(),
                    codes[league]
                ))

        except (ValueError, TypeError, AttributeError):
            continue

    return plan


def main():

    if not API_KEY:
        print("LOI: Khong tim thay API key trong file .env")
        return

    init_database()

    now = datetime.now(timezone.utc)
    vn_today = (now + td(hours=7)).date()
    dates = [
        (vn_today + td(days=i)).isoformat()
        for i in (-1, 0, 1, 2, 3)
    ]
    seen_events = set()

    total_events = 0
    total_saved = 0
    errors = 0

    captured_at = datetime.now(
        timezone.utc
    ).isoformat()

    print("=" * 50)
    print("INFERSports ODDS COLLECTOR")
    print("=" * 50)

    with sqlite3.connect(DB_PATH) as conn:

        plan = build_query_plan(conn, now)

        print("API lich toi uu:", len(plan))
        print("API lich bo qua:", len(dates)*len(LEAGUES)-len(plan))

        for query_date in dates:
            for league_code, league_name in LEAGUES.items():

                if (query_date, league_code) not in plan:
                    continue

                print(f"\nDang lay lich: {league_name}")

                try:
                    result = api_get(
                        "/events",
                        params={
                            "sport": "football",
                            "league": league_code,
                            "date": query_date,
                            "status": "scheduled",
                            "limit": 100,
                        }
                    )

                    events = result.get("data", [])

                    print("So tran:", len(events))

                    for event in events:

                        if not is_valid_match(event):
                            continue

                        if event["id"] in seen_events:
                            continue

                        seen_events.add(event["id"])
                        total_events += 1

                        try:
                            odds_result = api_get(
                                f"/events/{event['id']}/odds",
                                params={
                                    "bookmakers": "sbobet",
                                    "markets": MARKETS,
                                    "period": "full_time",
                                    "format": "decimal",
                                }
                            )

                            odds_list = odds_result.get("odds", [])

                            saved = 0

                            for market in odds_list:

                                saved += save_market(
                                    conn,
                                    event,
                                    league_name,
                                    market,
                                    captured_at
                                )

                            conn.commit()
                            total_saved += saved

                            print(
                                f"{event['home_team']['name']} - "
                                f"{event['away_team']['name']}: "
                                f"{saved} odds"
                            )

                        except requests.RequestException as error:
                            errors += 1
                            print("Loi lay odds:", error)

                except requests.RequestException as error:
                    errors += 1
                    print("Loi lay lich:", error)

    print("\n" + "=" * 50)
    print("HOAN TAT")
    print("So tran da kiem tra:", total_events)
    print("So dong odds da luu:", total_saved)
    print("So loi API:", errors)
    print("Database:", DB_PATH)
    print("=" * 50)


if __name__ == "__main__":
    main()
