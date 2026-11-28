import requests

from football_predictor.config import API_KEY, API_BASE_URL


class FootballAPI:
    def __init__(self):
        self.headers = {
            "x-apisports-key": API_KEY
        }

    def get(self, endpoint, params=None):
        if not API_KEY:
            raise ValueError(
                "Chua co API key. Hay kiem tra file .env"
            )

        url = f"{API_BASE_URL}/{endpoint}"

        response = requests.get(
            url,
            headers=self.headers,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    api = FootballAPI()
    print("Football API client da san sang!")