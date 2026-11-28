"""Location text -> list of country names. Multi-location strings match if ANY part matches.
The names here are the choices offered in the setup wizard for 'home country' and 'target countries'."""
import re

PATTERNS = {
    "India": r"\bindia\b|bengaluru|bangalore|hyderabad|\bpune\b|mumbai|gurgaon|gurugram|noida|chennai|new delhi|\bdelhi\b|kolkata|ahmedabad",
    "UAE": r"united arab emirates|\buae\b|dubai|abu dhabi",
    "Ireland": r"\bireland\b|dublin|\bcork\b|galway",
    "UK": r"united kingdom|\buk\b|\bu\.k\.|england|scotland|\bwales\b|london|manchester|edinburgh|glasgow|belfast|cardiff|\bleeds\b",
    "Germany": r"germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|stuttgart|cologne|köln",
    "Netherlands": r"netherlands|amsterdam|rotterdam|the hague|utrecht|eindhoven",
    "Singapore": r"singapore",
    "Australia": r"australia|sydney|melbourne|brisbane|perth|canberra",
    "Canada": r"canada|toronto|vancouver|montreal|ottawa|calgary|waterloo",
    "USA": r"united states|\busa\b|\bu\.s\.|\bus\b|new york|san francisco|california|texas|seattle|boston|chicago|austin",
    "France": r"\bfrance\b|paris|lyon|toulouse|marseille",
    "Spain": r"\bspain\b|madrid|barcelona|valencia",
    "Italy": r"\bitaly\b|milan|rome|turin",
    "Portugal": r"portugal|lisbon|porto",
    "Sweden": r"sweden|stockholm|gothenburg|malmö",
    "Denmark": r"denmark|copenhagen|aarhus",
    "Norway": r"norway|oslo|bergen",
    "Finland": r"finland|helsinki|espoo",
    "Switzerland": r"switzerland|zurich|zürich|geneva|basel",
    "Austria": r"austria|vienna|wien",
    "Belgium": r"belgium|brussels|antwerp",
    "Poland": r"poland|warsaw|krakow|kraków|wroclaw|gdansk",
    "Japan": r"\bjapan\b|tokyo|osaka",
    "South Korea": r"south korea|\bkorea\b|seoul",
    "New Zealand": r"new zealand|auckland|wellington",
    "Saudi Arabia": r"saudi|riyadh|jeddah",
    "Qatar": r"\bqatar\b|doha",
    "Israel": r"\bisrael\b|tel aviv|jerusalem",
    "Brazil": r"\bbrazil\b|brasil|são paulo|sao paulo|rio de janeiro",
    "Mexico": r"\bmexico\b|mexico city|guadalajara|monterrey",
    "South Africa": r"south africa|johannesburg|cape town",
    "Malaysia": r"malaysia|kuala lumpur",
    "Philippines": r"philippines|manila|cebu",
    "Indonesia": r"indonesia|jakarta",
    "Vietnam": r"vietnam|hanoi|ho chi minh",
    "Pakistan": r"pakistan|karachi|lahore|islamabad",
    "Bangladesh": r"bangladesh|dhaka",
    "Sri Lanka": r"sri lanka|colombo",
    "Nepal": r"\bnepal\b|kathmandu",
    "Nigeria": r"nigeria|lagos|abuja",
    "Kenya": r"\bkenya\b|nairobi",
    "Egypt": r"\begypt\b|cairo",
    "Turkey": r"\bturkey\b|türkiye|istanbul|ankara",
}
_COMPILED = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}

ISO = {"IN": "India", "AE": "UAE", "IE": "Ireland", "GB": "UK", "UK": "UK", "DE": "Germany",
       "NL": "Netherlands", "SG": "Singapore", "AU": "Australia", "CA": "Canada", "US": "USA",
       "FR": "France", "ES": "Spain", "IT": "Italy", "PT": "Portugal", "SE": "Sweden", "DK": "Denmark",
       "NO": "Norway", "FI": "Finland", "CH": "Switzerland", "AT": "Austria", "BE": "Belgium", "PL": "Poland",
       "JP": "Japan", "KR": "South Korea", "NZ": "New Zealand", "SA": "Saudi Arabia", "QA": "Qatar",
       "IL": "Israel", "BR": "Brazil", "MX": "Mexico", "ZA": "South Africa", "MY": "Malaysia",
       "PH": "Philippines", "ID": "Indonesia", "VN": "Vietnam", "PK": "Pakistan", "BD": "Bangladesh",
       "LK": "Sri Lanka", "NP": "Nepal", "NG": "Nigeria", "KE": "Kenya", "EG": "Egypt", "TR": "Turkey"}


def infer_countries(text: str | None) -> list[str]:
    if not text:
        return []
    return [name for name, rx in _COMPILED.items() if rx.search(text)]
