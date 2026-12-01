TEAM_MAPPING = {
    "Premier League": {
        "AFC Bournemouth": "Bournemouth",
        "Brighton & Hove Albion": "Brighton",
        "Coventry City": "Coventry",
        "Hull City": "Hull",
        "Ipswich Town": "Ipswich",
        "Leeds United": "Leeds",
        "Manchester City": "Man City",
        "Manchester United": "Man United",
        "Newcastle United": "Newcastle",
        "Nottingham Forest": "Nott'm Forest",
        "Nottm Forest": "Nott'm Forest",
        "Tottenham Hotspur": "Tottenham",
    },

    "La Liga": {
        "Alavés": "Alaves",
        "Athletic Club": "Ath Bilbao",
        "Atlético Madrid": "Ath Madrid",
        "Atletico Madrid": "Ath Madrid",
        "Celta Vigo": "Celta",
        "Deportivo": "La Coruna",
        "Espanyol": "Espanol",
        "Málaga": "Malaga",
        "Racing Santander": "Santander",
        "Rayo Vallecano": "Vallecano",
        "Real Betis": "Betis",
        "Real Sociedad": "Sociedad",
    },

    "Bundesliga": {
        "1. FC Union Berlin": "Union Berlin",
        "Bayer Leverkusen": "Leverkusen",
        "Borussia Dortmund": "Dortmund",
        "Borussia Mönchengladbach": "M'gladbach",
        "Eintracht Frankfurt": "Ein Frankfurt",
        "FC Augsburg": "Augsburg",
        "FC Cologne": "FC Koln",
        "Hamburg SV": "Hamburg",
        "SC Freiburg": "Freiburg",
        "SC Paderborn 07": "Paderborn",
        "SV Elversberg": "Elversberg",
        "TSG Hoffenheim": "Hoffenheim",
        "VfB Stuttgart": "Stuttgart",
    },

    "Serie A": {
        "AC Milan": "Milan",
        "AS Roma": "Roma",
        "Internazionale": "Inter",
    },

    "Ligue 1": {
        "AJ Auxerre": "Auxerre",
        "AS Monaco": "Monaco",
        "Le Havre AC": "Le Havre",
        "Paris Saint-Germain": "Paris SG",
        "Stade Rennais": "Rennes",
        "Stade Rennes": "Rennes",
    }
}


def map_team(league, team):
    team = str(team).strip()

    return TEAM_MAPPING.get(
        league, {}
    ).get(team, team)
