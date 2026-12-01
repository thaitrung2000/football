import re
import unicodedata

ALIASES = {
    "Leverkusen": "Bayer Leverkusen",
    "M'gladbach": "Borussia Mönchengladbach",
    "Man City": "Manchester City",
    "Man United": "Manchester United",
    "Milan": "AC Milan",
    "Monaco": "AS Monaco",
    "Newcastle": "Newcastle United",
    "Nott'm Forest": "Nottingham Forest",
    "Paris SG": "Paris Saint-Germain",
    "Rennes": "Stade Rennais",
    "Roma": "AS Roma",
    "Sociedad": "Real Sociedad",
    "Stuttgart": "VfB Stuttgart",
    "Tottenham": "Tottenham Hotspur",
    "Union Berlin": "1. FC Union Berlin",
    "Vallecano": "Rayo Vallecano",
    "West Ham": "West Ham United",
    "Wolves": "Wolverhampton Wanderers",
    "Wolfsburg": "VfL Wolfsburg",
    "Leicester": "Leicester City",
    "Inter": "Internazionale",
    "Ath Madrid": "Atletico Madrid",
    "Ath Bilbao": "Athletic Club",
    "Brighton": "Brighton & Hove Albion",
    "Bournemouth": "AFC Bournemouth",
    "St Pauli": "FC St. Pauli",
    "St Etienne": "Saint-Etienne",
    "Verona": "Hellas Verona",
    "Oviedo": "Real Oviedo",
    "Valladolid": "Real Valladolid",
}

def normalize(name):
    name = unicodedata.normalize("NFKD", str(name))
    name = name.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", name.lower())

LOOKUP = {
    normalize(k): normalize(v)
    for k, v in ALIASES.items()
}

def canonical_team(name):
    key = normalize(name)
    return LOOKUP.get(key, key)

EXTRA_ALIASES = {
    "Augsburg": "FC Augsburg",
    "Betis": "Real Betis",
    "Celta": "Celta Vigo",
    "Dortmund": "Borussia Dortmund",
    "Ein Frankfurt": "Eintracht Frankfurt",
    "Espanol": "Espanyol",
    "FC Koln": "1. FC Köln",
    "Freiburg": "SC Freiburg",
    "Heidenheim": "1. FC Heidenheim",
    "Hoffenheim": "TSG Hoffenheim",
    "Ipswich": "Ipswich Town",
    "Le Havre": "Le Havre AC",
    "Leeds": "Leeds United",
    "Hamburg": "Hamburger SV",
    "Bochum": "VfL Bochum",
    "Darmstadt": "SV Darmstadt 98",
    "Auxerre": "AJ Auxerre",
    "Nantes": "FC Nantes",
    "Mallorca": "RCD Mallorca",
    "Girona": "Girona FC",
}

LOOKUP.update({
    normalize(k): normalize(v)
    for k, v in EXTRA_ALIASES.items()
})

VERIFIED_ALIASES = {
    "FC Koln": "FC Cologne",
    "Hamburg": "Hamburg SV",
    "Hamburger SV": "Hamburg SV",
    "Ath Madrid": "Atlético Madrid",
    "Ath Bilbao": "Athletic Club",
    "Auxerre": "AJ Auxerre",
    "Espanol": "Espanyol",
    "Le Havre": "Le Havre AC",
    "Ipswich": "Ipswich Town",
    "Leeds": "Leeds United",
}

LOOKUP.update({
    normalize(k): normalize(v)
    for k, v in VERIFIED_ALIASES.items()
})
