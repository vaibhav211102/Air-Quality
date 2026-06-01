"""
Flask backend for Air Quality Dashboard
Run : python app.py
Open: http://localhost:5000
"""

import io
import os
import sys
import threading
import urllib.request
import webbrowser
import joblib
import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, Response
from sklearn.preprocessing import LabelEncoder

# Fix Windows console encoding so emoji/unicode prints don't crash
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

app = Flask(__name__)

# ─── Paths ───────────────────────────────────────────────
_HERE     = os.path.dirname(os.path.abspath(__file__))
DATA_DIR  = os.path.join(_HERE, "data")
MODEL_PATH = os.path.join(_HERE, "air_quality_model.pkl")

def find_csv() -> str:
    """Return path to dataset: check ./data/ first, then ~/Downloads/"""
    env = os.environ.get("AQ_DATA")
    if env and os.path.exists(env):
        return env
    if os.path.exists(DATA_DIR):
        for f in sorted(os.listdir(DATA_DIR)):
            if f.lower().endswith(".csv"):
                return os.path.join(DATA_DIR, f)
    return os.path.join(os.path.expanduser("~"), "Downloads", "GlobalWeatherRepository.csv")

# ─── Country-name normalisation ───────────────────────────
# Many datasets ship country names in local languages.
# This map converts common non-English names → English.
COUNTRY_NAME_MAP = {
    # ── Portuguese ──────────────────────────────────────
    "Alemanha": "Germany", "Bélgica": "Belgium", "Belgica": "Belgium",
    "Espanha": "Spain", "França": "France", "Franca": "France",
    "Grécia": "Greece", "Grecia": "Greece",
    "Holanda": "Netherlands", "Países Baixos": "Netherlands",
    "Itália": "Italy", "Italia": "Italy",
    "Letônia": "Latvia", "Letonia": "Latvia",
    "Malásia": "Malaysia", "Malasia": "Malaysia", "Malasia": "Malaysia",
    "Marrocos": "Morocco",
    "Polônia": "Poland", "Polonia": "Poland",
    "Romênia": "Romania", "Romania": "Romania",
    "Suécia": "Sweden", "Suecia": "Sweden",
    "Suíça": "Switzerland", "Suica": "Switzerland",
    "Turquia": "Turkey",
    "Checa, República": "Czech Republic",
    "Coreia do Sul": "South Korea",
    "Emirados Árabes Unidos": "United Arab Emirates",
    "Estados Unidos": "United States",
    "Reino Unido": "United Kingdom",
    "África do Sul": "South Africa",
    "Nova Zelândia": "New Zealand",
    "Países Baixos": "Netherlands",
    # ── French ──────────────────────────────────────────
    "Mexique": "Mexico", "Brésil": "Brazil", "Bresil": "Brazil",
    "Chine": "China", "Allemagne": "Germany", "Belgique": "Belgium",
    "Espagne": "Spain", "Grèce": "Greece", "Grece": "Greece",
    "Pays-Bas": "Netherlands", "Italie": "Italy",
    "Lettonie": "Latvia", "Maroc": "Morocco", "Pologne": "Poland",
    "Roumanie": "Romania", "Suède": "Sweden", "Suede": "Sweden",
    "Suisse": "Switzerland", "Turquie": "Turkey", "Russie": "Russia",
    "États-Unis": "United States", "Etats-Unis": "United States",
    "Royaume-Uni": "United Kingdom", "Corée du Sud": "South Korea",
    "Émirats arabes unis": "United Arab Emirates",
    "Afrique du Sud": "South Africa", "Nouvelle-Zélande": "New Zealand",
    "République tchèque": "Czech Republic",
    # ── Spanish ─────────────────────────────────────────
    "Alemania": "Germany", "Bélgica": "Belgium",
    "España": "Spain", "Francia": "France",
    "Grecia": "Greece", "Países Bajos": "Netherlands",
    "Holanda": "Netherlands", "Letonia": "Latvia",
    "Malasia": "Malaysia", "Marruecos": "Morocco",
    "Polonia": "Poland", "Rumanía": "Romania", "Rumania": "Romania",
    "Suecia": "Sweden", "Suiza": "Switzerland",
    "Turquía": "Turkey", "Rusia": "Russia", "México": "Mexico",
    "Estados Unidos": "United States", "Reino Unido": "United Kingdom",
    "Corea del Sur": "South Korea", "China": "China",
    "Emiratos Árabes Unidos": "United Arab Emirates",
    "Sudáfrica": "South Africa", "Nueva Zelanda": "New Zealand",
    "República Checa": "Czech Republic",
    # ── German ──────────────────────────────────────────
    "Belgien": "Belgium", "Frankreich": "France",
    "Griechenland": "Greece", "Niederlande": "Netherlands",
    "Schweden": "Sweden", "Schweiz": "Switzerland",
    "Türkei": "Turkey", "Rumänien": "Romania",
    "Lettland": "Latvia", "Komoren": "Comoros",
    "Mexiko": "Mexico", "Russland": "Russia",
    "Vereinigte Staaten": "United States",
    "Vereinigtes Königreich": "United Kingdom",
    "Südkorea": "South Korea", "Tschechische Republik": "Czech Republic",
    "Südafrika": "South Africa", "Neuseeland": "New Zealand",
    # ── Italian ─────────────────────────────────────────
    "Belgio": "Belgium", "Spagna": "Spain", "Francia": "France",
    "Grecia": "Greece", "Paesi Bassi": "Netherlands",
    "Lettonia": "Latvia", "Marocco": "Morocco", "Polonia": "Poland",
    "Romania": "Romania", "Svezia": "Sweden", "Svizzera": "Switzerland",
    "Turchia": "Turkey", "Russia": "Russia", "Messico": "Mexico",
    "Stati Uniti": "United States", "Regno Unito": "United Kingdom",
    "Corea del Sud": "South Korea", "Sudafrica": "South Africa",
    "Nuova Zelanda": "New Zealand", "Repubblica Ceca": "Czech Republic",
    # ── Russian (Cyrillic) ────────────────────────────────
    "Турция": "Turkey",          "Россия": "Russia",
    "Германия": "Germany",       "Франция": "France",
    "Испания": "Spain",          "Италия": "Italy",
    "Китай": "China",            "Япония": "Japan",
    "Бразилия": "Brazil",        "Мексика": "Mexico",
    "Канада": "Canada",          "Австралия": "Australia",
    "Индия": "India",            "Южная Корея": "South Korea",
    "Нидерланды": "Netherlands", "Бельгия": "Belgium",
    "Швейцария": "Switzerland",  "Австрия": "Austria",
    "Швеция": "Sweden",          "Норвегия": "Norway",
    "Дания": "Denmark",          "Финляндия": "Finland",
    "Польша": "Poland",          "Румыния": "Romania",
    "Греция": "Greece",          "Португалия": "Portugal",
    "Чехия": "Czech Republic",   "Венгрия": "Hungary",
    "США": "United States",      "Великобритания": "United Kingdom",
    "Южная Африка": "South Africa",
    "ОАЭ": "United Arab Emirates",
    "Саудовская Аравия": "Saudi Arabia",
    "Аргентина": "Argentina",    "Колумбия": "Colombia",
    "Перу": "Peru",              "Чили": "Chile",
    "Пакистан": "Pakistan",      "Бангладеш": "Bangladesh",
    "Вьетнам": "Vietnam",        "Малайзия": "Malaysia",
    "Индонезия": "Indonesia",    "Таиланд": "Thailand",
    "Филиппины": "Philippines",  "Израиль": "Israel",
    "Иран": "Iran",              "Египет": "Egypt",
    "Марокко": "Morocco",        "Латвия": "Latvia",
    "Эфиопия": "Ethiopia",       "Кения": "Kenya",
    "Нигерия": "Nigeria",        "Ганa": "Ghana",
    "Украина": "Ukraine",        "Беларусь": "Belarus",
    "Казахстан": "Kazakhstan",   "Узбекистан": "Uzbekistan",
    "Сингапур": "Singapore",
    "Куба": "Cuba",          "Ямайка": "Jamaica",
    "Алжир": "Algeria",      "Тунис": "Tunisia",
    "Ливия": "Libya",        "Иордания": "Jordan",
    "Сирия": "Syria",        "Ирак": "Iraq",
    "Ливан": "Lebanon",      "Афганистан": "Afghanistan",
    "Мьянма": "Myanmar",     "Камбоджа": "Cambodia",
    "Непал": "Nepal",        "Кувейт": "Kuwait",
    "Оман": "Oman",          "Йемен": "Yemen",
    "Катар": "Qatar",        "Бахрейн": "Bahrain",
    "Танзания": "Tanzania",  "Уганда": "Uganda",
    "Камерун": "Cameroon",   "Сенегал": "Senegal",
    "Мозамбик": "Mozambique","Зимбабве": "Zimbabwe",
    "Замбия": "Zambia",      "Венесуэла": "Venezuela",
    "Боливия": "Bolivia",    "Эквадор": "Ecuador",
    "Исландия": "Iceland",   "Косово": "Kosovo",
    "Азербайджан": "Azerbaijan", "Грузия": "Georgia",
    "Армения": "Armenia",    "Таджикистан": "Tajikistan",
    "Кыргызстан": "Kyrgyzstan", "Туркменистан": "Turkmenistan",
    "Монголия": "Mongolia",  "Мьянма": "Myanmar",
    "Шри-Ланка": "Sri Lanka","Вьетнам": "Vietnam",
    # ── Turkish ──────────────────────────────────────────
    "Türkmenistan": "Turkmenistan",
    "Kolombiya": "Colombia", "İzlanda": "Iceland",
    "Kosova": "Kosovo",      "ABD": "United States",
    "İngiltere": "United Kingdom",
    "Almanya": "Germany",    "Fransa": "France",
    "İtalya": "Italy",       "İspanya": "Spain",
    "Japonya": "Japan",      "Brezilya": "Brazil",
    "Meksika": "Mexico",     "Avustralya": "Australia",
    "Kanada": "Canada",      "Güney Kore": "South Korea",
    "Rusya": "Russia",       "Mısır": "Egypt",
    "Fas": "Morocco",        "Arjantin": "Argentina",
    "Suudi Arabistan": "Saudi Arabia",
    "Endonezya": "Indonesia","Nijerya": "Nigeria",
    "Güney Afrika": "South Africa",
    "İsveç": "Sweden",       "Hollanda": "Netherlands",
    "Belçika": "Belgium",    "İsviçre": "Switzerland",
    "Avusturya": "Austria",  "Danimarka": "Denmark",
    "Norveç": "Norway",      "Finlandiya": "Finland",
    "Polonya": "Poland",     "Romanya": "Romania",
    "Yunanistan": "Greece",  "Portekiz": "Portugal",
    "Çek Cumhuriyeti": "Czech Republic",
    "Macaristan": "Hungary", "Ukrayna": "Ukraine",
    "Kazakistan": "Kazakhstan", "Singapur": "Singapore",
    "Tayland": "Thailand",   "Malezya": "Malaysia",
    "Filipinler": "Philippines", "İsrail": "Israel",
    "Suriye": "Syria",       "Irak": "Iraq",
    "Lübnan": "Lebanon",     "Afganistan": "Afghanistan",
    "Küba": "Cuba",          "Venezüela": "Venezuela",
    "Bolivya": "Bolivia",    "Ekvador": "Ecuador",
    "Tunus": "Tunisia",      "Cezayir": "Algeria",
    "Libya": "Libya",        "Ürdün": "Jordan",
    "Etiyopya": "Ethiopia",  "Kenya": "Kenya",
    "Tanzanya": "Tanzania",  "Kameron": "Cameroon",
    "Azerbaycan": "Azerbaijan", "Gürcistan": "Georgia",
    "Ermenistan": "Armenia", "Moğolistan": "Mongolia",
    "Sri Lanka": "Sri Lanka","Vietnam": "Vietnam",
    "Yeni Zelanda": "New Zealand",
    # ── Arabic ───────────────────────────────────────────
    "كولومبيا": "Colombia",
    "كوسوفو": "Kosovo",      "آيسلندا": "Iceland",
    "تركمانستان": "Turkmenistan",
    "الولايات المتحدة": "United States",
    "الولايات المتحدة الأمريكية": "United States",
    "المملكة المتحدة": "United Kingdom",
    "فرنسا": "France",       "ألمانيا": "Germany",
    "إيطاليا": "Italy",      "إسبانيا": "Spain",
    "روسيا": "Russia",       "الصين": "China",
    "اليابان": "Japan",      "الهند": "India",
    "البرازيل": "Brazil",    "المكسيك": "Mexico",
    "أستراليا": "Australia", "كندا": "Canada",
    "كوريا الجنوبية": "South Korea",
    "تركيا": "Turkey",       "إيران": "Iran",
    "مصر": "Egypt",          "المغرب": "Morocco",
    "الأرجنتين": "Argentina",
    "المملكة العربية السعودية": "Saudi Arabia",
    "الإمارات العربية المتحدة": "United Arab Emirates",
    "الإمارات": "United Arab Emirates",
    "باكستان": "Pakistan",   "إندونيسيا": "Indonesia",
    "نيجيريا": "Nigeria",
    "جنوب أفريقيا": "South Africa",
    "إثيوبيا": "Ethiopia",   "غانا": "Ghana",
    "السويد": "Sweden",      "هولندا": "Netherlands",
    "بلجيكا": "Belgium",     "سويسرا": "Switzerland",
    "النمسا": "Austria",     "الدنمارك": "Denmark",
    "النرويج": "Norway",     "فنلندا": "Finland",
    "بولندا": "Poland",      "رومانيا": "Romania",
    "اليونان": "Greece",     "البرتغال": "Portugal",
    "الجمهورية التشيكية": "Czech Republic",
    "المجر": "Hungary",      "أوكرانيا": "Ukraine",
    "كازاخستان": "Kazakhstan","سنغافورة": "Singapore",
    "تايلاند": "Thailand",   "ماليزيا": "Malaysia",
    "الفلبين": "Philippines","إسرائيل": "Israel",
    "سوريا": "Syria",        "العراق": "Iraq",
    "لبنان": "Lebanon",      "أفغانستان": "Afghanistan",
    "الجزائر": "Algeria",    "تونس": "Tunisia",
    "ليبيا": "Libya",        "الأردن": "Jordan",
    "كوبا": "Cuba",          "فنزويلا": "Venezuela",
    "بوليفيا": "Bolivia",    "الإكوادور": "Ecuador",
    "كينيا": "Kenya",        "تنزانيا": "Tanzania",
    "الكاميرون": "Cameroon", "السنغال": "Senegal",
    "موزمبيق": "Mozambique", "زيمبابوي": "Zimbabwe",
    "زامبيا": "Zambia",      "اليمن": "Yemen",
    "الكويت": "Kuwait",      "قطر": "Qatar",
    "البحرين": "Bahrain",    "عُمان": "Oman",
    "أذربيجان": "Azerbaijan","أرمينيا": "Armenia",
    "جورجيا": "Georgia",     "منغوليا": "Mongolia",
    "سريلانكا": "Sri Lanka", "نيبال": "Nepal",
    "بنغلاديش": "Bangladesh","فيتنام": "Vietnam",
    "نيوزيلندا": "New Zealand", "أيسلندا": "Iceland",
    "كوسوفو": "Kosovo",
    # ── French gaps (less common countries) ──────────────
    "Islande": "Iceland",
    "Colombie": "Colombia",  "Turkménistan": "Turkmenistan",
    "Azerbaïdjan": "Azerbaijan", "Géorgie": "Georgia",
    "Arménie": "Armenia",    "Biélorussie": "Belarus",
    "Ouzbékistan": "Uzbekistan", "Tadjikistan": "Tajikistan",
    "Kirghizistan": "Kyrgyzstan",
    "Singapour": "Singapore","Thaïlande": "Thailand",
    "Argentine": "Argentina","Pérou": "Peru",
    "Équateur": "Ecuador",   "Bolivie": "Bolivia",
    "Jamaïque": "Jamaica",   "Éthiopie": "Ethiopia",
    "Tanzanie": "Tanzania",  "Ouganda": "Uganda",
    "Cameroun": "Cameroon",  "Sénégal": "Senegal",
    "Zambie": "Zambia",      "Tunisie": "Tunisia",
    "Algérie": "Algeria",    "Libye": "Libya",
    "Jordanie": "Jordan",    "Liban": "Lebanon",
    "Arabie saoudite": "Saudi Arabia",
    "Koweït": "Kuwait",      "Bahreïn": "Bahrain",
    "Yémen": "Yemen",        "Australie": "Australia",
    "Cambodge": "Cambodia",  "Afghanistan": "Afghanistan",
    "Népal": "Nepal",        "Sri Lanka": "Sri Lanka",
    "Mongolie": "Mongolia",  "Myanmar": "Myanmar",
    "Mozambique": "Mozambique",
    # ── Spanish gaps (less common countries) ─────────────
    "Islandia": "Iceland",
    "Turkmenistán": "Turkmenistan",
    "Azerbaiyán": "Azerbaijan",
    "Bielorrusia": "Belarus","Uzbekistán": "Uzbekistan",
    "Tayikistán": "Tajikistan", "Kirguistán": "Kyrgyzstan",
    "Singapur": "Singapore", "Tailandia": "Thailand",
    "Filipinas": "Philippines",
    "Kenia": "Kenya",        "Etiopía": "Ethiopia",
    "Zimbabue": "Zimbabwe",  "Túnez": "Tunisia",
    "Argelia": "Algeria",    "Libia": "Libya",
    "Jordania": "Jordan",    "Líbano": "Lebanon",
    "Siria": "Syria",        "Irak": "Iraq",
    "Afganistán": "Afghanistan",
    "Arabia Saudita": "Saudi Arabia",
    "Arabia Saudí": "Saudi Arabia",
    "Baréin": "Bahrain",     "Omán": "Oman",
    "Kuwait": "Kuwait",      "Yemen": "Yemen",
    "Camboya": "Cambodia",   "Nepal": "Nepal",
    "Mongolia": "Mongolia",
    # ── German gaps ──────────────────────────────────────
    "Island": "Iceland",     "Kolumbien": "Colombia",
    "Turkmenistan": "Turkmenistan",
    "Aserbaidschan": "Azerbaijan", "Georgien": "Georgia",
    "Armenien": "Armenia",   "Usbekistan": "Uzbekistan",
    "Tadschikistan": "Tajikistan", "Kirgisistan": "Kyrgyzstan",
    "Singapur": "Singapore", "Thailand": "Thailand",
    "Philippinen": "Philippines",
    "Argentinien": "Argentina", "Peru": "Peru",
    "Ecuador": "Ecuador",    "Bolivien": "Bolivia",
    "Jamaika": "Jamaica",    "Äthiopien": "Ethiopia",
    "Tansania": "Tanzania",  "Uganda": "Uganda",
    "Kamerun": "Cameroon",   "Senegal": "Senegal",
    "Sambia": "Zambia",      "Tunesien": "Tunisia",
    "Algerien": "Algeria",   "Libyen": "Libya",
    "Jordanien": "Jordan",   "Libanon": "Lebanon",
    "Syrien": "Syria",       "Afghanistan": "Afghanistan",
    "Saudi-Arabien": "Saudi Arabia",
    "Bahrain": "Bahrain",    "Jemen": "Yemen",
    "Kambodscha": "Cambodia","Nepal": "Nepal",
    "Mongolei": "Mongolia",
    # ── Common full-name / ISO variants ──────────────────
    "United States of America": "United States",
    "Russian Federation": "Russia",
    "Iran, Islamic Republic of": "Iran",
    "Syrian Arab Republic": "Syria",
    "Lao People's Democratic Republic": "Laos",
    "Bolivia, Plurinational State of": "Bolivia",
    "Venezuela, Bolivarian Republic of": "Venezuela",
    "Tanzania, United Republic of": "Tanzania",
    "Congo, Democratic Republic of the": "DR Congo",
    "Congo, The Democratic Republic of the": "DR Congo",
    "Macedonia, the Former Yugoslav Republic of": "North Macedonia",
    "Moldova, Republic of": "Moldova",
    "Palestine, State of": "Palestine",
    "Saint-Vincent-et-les-Grenadines": "Saint Vincent and the Grenadines",
    "Saint Vincent & the Grenadines": "Saint Vincent and the Grenadines",
    "Trinidad & Tobago": "Trinidad and Tobago",
    "Bosnia & Herzegovina": "Bosnia and Herzegovina",
    "Bosnie-Herzégovine": "Bosnia and Herzegovina",
    "Cabo Verde": "Cape Verde",
    "Timor-Leste": "East Timor",
    "Eswatini": "Swaziland",
    # ── Common abbreviations ─────────────────────────────
    "Cote d'Ivoire": "Côte d'Ivoire",
    "Ivory Coast": "Côte d'Ivoire",
    "Korea, South": "South Korea",
    "Korea, Republic of": "South Korea",
    "Viet Nam": "Vietnam", "Việt Nam": "Vietnam",
    "UAE": "United Arab Emirates",
    "USA": "United States", "US": "United States",
    "UK": "United Kingdom",
}

# Build a sorted list of canonical English names (longest first) for substring matching
_CANONICAL_NAMES: list[str] = sorted(
    set(COUNTRY_NAME_MAP.values()),
    key=len, reverse=True,
)

def normalize_country(name: str) -> str:
    """Normalize a raw country name to its canonical English form.

    Strategy (in order):
    1. Exact map lookup  — fastest, covers 99 % of cases
    2. Case-insensitive map lookup  — catches mixed-case variants
    3. Substring scan  — catches combined names like "USA United States of America"
       and any English country name embedded in a longer local-language string
    4. Return original  — leave it for the caller to decide what to do
    """
    # 1. Exact
    if name in COUNTRY_NAME_MAP:
        return COUNTRY_NAME_MAP[name]

    # 2. Case-insensitive
    low = name.lower()
    for k, v in COUNTRY_NAME_MAP.items():
        if k.lower() == low:
            return v

    # 3. Substring — find the longest canonical English name contained in `name`
    for canonical in _CANONICAL_NAMES:
        if canonical.lower() in low:
            return canonical

    return name

# ─── AQI Config ──────────────────────────────────────────
AQI_PREFERENCE = [
    "air_quality_us-epa-index",
    "air_quality_gb-defra-index",
    "air_quality_PM2.5",
]
DROP_COLS = [
    "location_name", "timezone", "last_updated",
    "sunrise", "sunset", "moonrise", "moonset",
    "moon_phase", "moon_illumination",
]

# ─── Global state ────────────────────────────────────────
state: dict = {}

# ─── GeoJSON cache (fetched once on first /api/geojson call) ─
_GEOJSON_URLS = [
    "https://cdn.jsdelivr.net/gh/datasets/geo-countries@main/data/countries.geojson",
    "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson",
]
_geojson_bytes: bytes | None = None
_geojson_lock  = threading.Lock()

def _fetch_geojson() -> bytes | None:
    global _geojson_bytes
    with _geojson_lock:
        if _geojson_bytes is not None:
            return _geojson_bytes
        for url in _GEOJSON_URLS:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "AirQDashboard/1.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    _geojson_bytes = r.read()
                    print(f"GeoJSON cached ({len(_geojson_bytes)//1024} KB) from {url}")
                    return _geojson_bytes
            except Exception as e:
                print(f"GeoJSON fetch failed ({url}): {e}")
    return None


# ─── Helpers ─────────────────────────────────────────────
def categorize_aqi(value: float, column: str) -> str:
    if "us-epa-index" in column:
        m = {1: "Good", 2: "Moderate", 3: "Unhealthy for Sensitive Groups",
             4: "Unhealthy", 5: "Very Unhealthy", 6: "Hazardous"}
        return m.get(int(value), "Unknown")
    elif "gb-defra-index" in column:
        v = int(value)
        if v <= 3:   return "Low"
        elif v <= 6: return "Moderate"
        elif v <= 9: return "High"
        else:        return "Very High"
    else:
        if value <= 12.0:    return "Good"
        elif value <= 35.4:  return "Moderate"
        elif value <= 55.4:  return "Unhealthy for Sensitive Groups"
        elif value <= 150.4: return "Unhealthy"
        elif value <= 250.4: return "Very Unhealthy"
        else:                return "Hazardous"


def bootstrap():
    """Load dataset + model into global state at startup."""
    csv_path = find_csv()
    if not os.path.exists(csv_path):
        state["error"] = (
            f"CSV not found. Put your dataset in the 'data/' folder "
            f"(checked: {csv_path})"
        )
        print(f"Warning: {state['error']}")
        return

    print(f"Loading CSV: {csv_path}")
    df = pd.read_csv(csv_path)
    df = df.drop(columns=[c for c in DROP_COLS if c in df.columns], errors="ignore").copy()

    # Normalise country names (non-English → English)
    if "country" in df.columns:
        df["country"] = df["country"].astype(str).map(normalize_country)

    for col in df.columns:
        try:
            df[col] = pd.to_numeric(df[col])
        except Exception:
            pass

    aqi_col = next((c for c in AQI_PREFERENCE if c in df.columns), None)
    if aqi_col is None:
        state["error"] = "No AQI column found in dataset"
        print(f"Warning: {state['error']}")
        return

    df = df.dropna(subset=[aqi_col]).reset_index(drop=True)
    df["Category"] = df[aqi_col].apply(lambda v: categorize_aqi(v, aqi_col))

    le = LabelEncoder()
    df["country_enc"] = le.fit_transform(df["country"].astype(str))

    state["df"]      = df
    state["aqi_col"] = aqi_col
    state["le"]      = le

    # Load trained model if available
    if os.path.exists(MODEL_PATH):
        md = joblib.load(MODEL_PATH)
        state["pipeline"] = md["pipeline"]
        state["features"]  = [f for f in md["features"] if f in df.columns]
        print(f"Model loaded: {MODEL_PATH}")
    else:
        state["pipeline"] = None
        state["features"]  = []
        print("No model found — run air_quality.py first to train it.")

    print(f"Data loaded: {len(df):,} rows | {df['country'].nunique()} countries | AQI: {aqi_col}")


# ─── Routes ──────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    if "error" in state:
        return jsonify({"ok": False, "error": state["error"]}), 503
    df = state["df"]
    return jsonify({
        "ok":              True,
        "total_records":   int(len(df)),
        "total_countries": int(df["country"].nunique()),
        "aqi_col":         state["aqi_col"],
        "model_loaded":    state["pipeline"] is not None,
    })


@app.route("/api/countries")
def api_countries():
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503
    countries = sorted(state["df"]["country"].dropna().unique().tolist())
    return jsonify({"countries": countries})


@app.route("/api/overview")
def api_overview():
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    aqi_col = state["aqi_col"]

    cat_dist  = df["Category"].value_counts().to_dict()
    cntry_avg = df.groupby("country")[aqi_col].mean()

    top_best = (cntry_avg.nsmallest(10).reset_index()
                .rename(columns={"country": "country", aqi_col: "avg_aqi"})
                .to_dict("records"))
    top_worst = (cntry_avg.nlargest(10).reset_index()
                 .rename(columns={"country": "country", aqi_col: "avg_aqi"})
                 .to_dict("records"))

    for row in top_best + top_worst:
        row["avg_aqi"] = round(float(row["avg_aqi"]), 2)

    return jsonify({
        "category_distribution": cat_dist,
        "top_best_countries":    top_best,
        "top_worst_countries":   top_worst,
        "global_avg_aqi":        round(float(df[aqi_col].mean()), 2),
        "total_records":         int(len(df)),
        "total_countries":       int(df["country"].nunique()),
    })


@app.route("/api/country/<path:country_name>")
def api_country(country_name):
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    aqi_col = state["aqi_col"]

    # Normalise the incoming name too
    country_name = normalize_country(country_name)
    mask    = df["country"].str.lower() == country_name.lower()
    matches = df[mask]

    if matches.empty:
        suggestions = [c for c in df["country"].unique()
                       if country_name.lower() in c.lower()][:5]
        return jsonify({"error": f"No data for '{country_name}'",
                        "suggestions": suggestions}), 404

    WANT = [aqi_col, "Category", "temperature_celsius", "humidity", "wind_kph",
            "precip_mm", "pressure_mb", "cloud", "uv_index",
            "feels_like_celsius", "visibility_km", "gust_kph"]
    show_cols = [c for c in WANT if c in matches.columns]

    avg_stats = {
        col: round(float(matches[col].mean()), 2)
        for col in show_cols
        if col != "Category" and pd.api.types.is_numeric_dtype(matches[col])
    }

    cat_breakdown = matches["Category"].value_counts().to_dict()
    dominant_cat  = matches["Category"].mode()[0]

    result = {
        "country":            country_name,
        "total_records":      int(len(matches)),
        "avg_aqi":            round(float(matches[aqi_col].mean()), 2),
        "dominant_category":  dominant_cat,
        "category_breakdown": cat_breakdown,
        "avg_stats":          avg_stats,
        "aqi_col":            aqi_col,
    }

    # ML prediction using current dataset rows (median of actual data)
    if state["pipeline"] is not None and state["features"]:
        feats  = state["features"]
        sample = matches[feats].median().to_frame().T
        pred   = state["pipeline"].predict(sample)[0]
        proba  = state["pipeline"].predict_proba(sample)[0]
        result["ml_prediction"] = pred
        result["ml_confidence"] = {
            cls: round(float(p), 4)
            for cls, p in zip(state["pipeline"].classes_, proba)
        }

    return jsonify(result)


@app.route("/api/map")
def api_map():
    """Per-country average AQI for the world choropleth map."""
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    aqi_col = state["aqi_col"]

    country_aqi = df.groupby("country")[aqi_col].mean().round(2)
    country_cat = (
        df.groupby("country")["Category"]
        .agg(lambda s: s.mode()[0])
        .to_dict()
    )

    return jsonify({
        "countries":  {str(k): float(v) for k, v in country_aqi.items()},
        "categories": country_cat,
        "aqi_col":    aqi_col,
        "global_min": round(float(df[aqi_col].min()), 2),
        "global_max": round(float(df[aqi_col].max()), 2),
    })


@app.route("/api/geojson")
def api_geojson():
    """Proxy + cache the world countries GeoJSON so the browser never hits GitHub."""
    data = _fetch_geojson()
    if data is None:
        return jsonify({"error": "GeoJSON unavailable — check server internet connection"}), 503
    return Response(data, mimetype="application/json",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.route("/api/distribution")
def api_distribution():
    """Category distribution, optionally filtered — used by Explorer chart."""
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    country = request.args.get("country",  "").strip()
    cat     = request.args.get("category", "").strip()

    view = df
    if country:
        view = view[view["country"].str.lower().str.contains(country.lower(), na=False)]
    if cat:
        view = view[view["Category"] == cat]

    dist = view["Category"].value_counts().to_dict()
    return jsonify({"distribution": dist, "total": int(len(view))})


@app.route("/api/export")
def api_export():
    """Download filtered+sorted data as CSV."""
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    aqi_col = state["aqi_col"]

    country  = request.args.get("country",  "").strip()
    category = request.args.get("category", "").strip()
    sort_col = request.args.get("sort",     aqi_col)
    order    = request.args.get("order",    "asc")

    SHOW = ["country", "Category", aqi_col,
            "temperature_celsius", "humidity", "wind_kph",
            "precip_mm", "uv_index", "cloud", "pressure_mb"]
    cols = [c for c in SHOW if c in df.columns]
    view = df[cols].copy()

    if country:
        view = view[view["country"].str.lower().str.contains(country.lower(), na=False)]
    if category:
        view = view[view["Category"] == category]
    if sort_col in view.columns:
        view = view.sort_values(sort_col, ascending=(order.lower() != "desc"))

    csv_data = view.to_csv(index=False)
    filename = "airq_export.csv"
    if country:  filename = f"airq_{country.lower()}.csv"
    if category: filename = f"airq_{category.lower().replace(' ','_')}.csv"

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/api/data")
def api_data():
    if "df" not in state:
        return jsonify({"error": "Data not loaded"}), 503

    df      = state["df"]
    aqi_col = state["aqi_col"]

    # Query params
    country  = request.args.get("country",  "").strip()
    category = request.args.get("category", "").strip()
    sort_col = request.args.get("sort",     aqi_col)
    order    = request.args.get("order",    "asc")
    try:
        page     = max(1, int(request.args.get("page",     1)))
        per_page = min(100, max(5, int(request.args.get("per_page", 25))))
    except ValueError:
        page, per_page = 1, 25

    # Columns to expose
    SHOW = ["country", "Category", aqi_col,
            "temperature_celsius", "humidity", "wind_kph",
            "precip_mm", "uv_index", "cloud", "pressure_mb"]
    cols = [c for c in SHOW if c in df.columns]
    view = df[cols].copy()

    # Filter
    if country:
        view = view[view["country"].str.lower().str.contains(country.lower(), na=False)]
    if category:
        view = view[view["Category"] == category]

    # Sort
    if sort_col in view.columns:
        view = view.sort_values(sort_col, ascending=(order.lower() != "desc"))

    total = len(view)
    pages = max(1, (total + per_page - 1) // per_page)
    page  = min(page, pages)
    chunk = view.iloc[(page - 1) * per_page : page * per_page]

    rows = []
    for _, row in chunk.iterrows():
        r = {}
        for c in cols:
            v = row[c]
            if pd.isna(v) if not isinstance(v, str) else False:
                r[c] = None
            elif isinstance(v, (np.integer,)):
                r[c] = int(v)
            elif isinstance(v, float):
                r[c] = round(float(v), 2)
            else:
                r[c] = v
        rows.append(r)

    cats = sorted(df["Category"].dropna().unique().tolist())

    return jsonify({
        "rows":       rows,
        "columns":    cols,
        "aqi_col":    aqi_col,
        "total":      total,
        "page":       page,
        "per_page":   per_page,
        "pages":      pages,
        "categories": cats,
    })


# ─── Start ───────────────────────────────────────────────
if __name__ == "__main__":
    bootstrap()

    PORT = 5000
    URL  = f"http://127.0.0.1:{PORT}"

    def _open_browser():
        import time
        time.sleep(1.5)
        webbrowser.open(URL)

    threading.Thread(target=_open_browser, daemon=True).start()

    print(f"\n  Dashboard  ->  {URL}\n")

    try:
        from waitress import serve
        serve(app, host="127.0.0.1", port=PORT, threads=4)
    except ImportError:
        app.run(debug=False, port=PORT, use_reloader=False)
