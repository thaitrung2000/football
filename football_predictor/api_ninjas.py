
import os
import requests

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("API_NINJAS_KEY")
BASE_URL = "https://api.api-ninjas.com/v1"


class APINinjas:
    LEAGUES = {
        "Premier League": "epl",
        "La Liga": "laliga",
        "Bundesliga": "bundesliga",
        "Serie A": "seriea",
        "Ligue 1": "ligue1",
        "Champions League": "ucl",
        "Europa League": "uel",
        "Conference League": "uecl",
    }

    def __init__(self):
        if not API_KEY:
            raise ValueError(
                "Chua tim thay API_NINJAS_KEY trong file .env"
            )

        self.headers = {"X-Api-Key": API_KEY}

    def get_matches(self, league="epl", date=None,
                    season=2026, offset=0):
        params = {
            "league": league,
            "season": season,
            "offset": offset,
        }

        if date:
            params["date"] = date

        response = requests.get(
            f"{BASE_URL}/soccermatches",
            headers=self.headers,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        return response.json()

    def get_all_season_matches(self, league="epl", season=2026):
        all_matches = []
        offset = 0
        limit = 50

        while True:
            print(f"  Dang tai offset {offset}...")

            matches = self.get_matches(
                league=league,
                season=season,
                offset=offset
            )

            if not matches:
                break

            all_matches.extend(matches)
            print(f"  Da nhan: {len(matches)} tran")

            if len(matches) < limit:
                break

            offset += limit

        return all_matches

    def get_all_leagues(self, season=2026):
        all_matches = {}

        for league_name, league_code in self.LEAGUES.items():
            print(f"\nDang lay du lieu: {league_name}")

            try:
                matches = self.get_all_season_matches(
                    league=league_code,
                    season=season
                )

                all_matches[league_name] = matches
                print(f"Tong so tran: {len(matches)}")

            except requests.RequestException as error:
                print(f"Loi API: {error}")
                all_matches[league_name] = []

        return all_matches


if __name__ == "__main__":
    api = APINinjas()

    matches = api.get_all_season_matches(
        league="epl",
        season=2026
    )

    print("\nTong so tran EPL:", len(matches))

    for match in matches[:5]:
        print(
            match.get("home_team", {}).get("name"),
            "-",
            match.get("away_team", {}).get("name")
        )
