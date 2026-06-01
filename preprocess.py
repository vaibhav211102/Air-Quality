"""
preprocess.py — Air Quality Dataset Cleaner
============================================
Cleans the raw GlobalWeatherRepository CSV and saves a tidy version
to  data/processed/clean_data.csv  ready for training and the dashboard.

Usage
-----
  python preprocess.py                    # auto-detect CSV in data/ or ~/Downloads/
  python preprocess.py --data my.csv      # explicit path
  python preprocess.py --no-save          # report only, don't write output

What it does
------------
  1. Load raw CSV
  2. Normalize country names (local-language → English)
  3. Drop irrelevant / duplicate-unit columns
  4. Drop exact duplicate rows
  5. Drop rows missing the AQI target column
  6. Add human-readable 'Category' column
  7. Clip extreme outliers (3 × IQR fence)
  8. Report: rows/columns before & after, missing-value summary, class balance
  9. Save to data/processed/clean_data.csv
"""

import os
import sys
import argparse
import textwrap

import numpy as np
import pandas as pd

# ── Fix Windows console encoding ─────────────────────────────────────────
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ─────────────────────────────────────────────────────────────────────────
# PATHS
# ─────────────────────────────────────────────────────────────────────────
_HERE      = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = os.path.join(_HERE, "data")
OUTPUT_DIR = os.path.join(DATA_DIR, "processed")
OUTPUT_CSV = os.path.join(OUTPUT_DIR, "clean_data.csv")


def _find_csv() -> str:
    if os.path.exists(DATA_DIR):
        for f in sorted(os.listdir(DATA_DIR)):
            if f.lower().endswith(".csv"):
                return os.path.join(DATA_DIR, f)
    return os.path.join(os.path.expanduser("~"), "Downloads",
                        "GlobalWeatherRepository.csv")


# ─────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(
    description="Preprocess the Air Quality / Global Weather CSV",
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog=textwrap.dedent("""
        Examples:
          python preprocess.py
          python preprocess.py --data path/to/data.csv
          python preprocess.py --no-save
          python preprocess.py --no-clip
    """),
)
parser.add_argument("--data",    type=str, default=None,
                    help="Path to raw CSV (auto-detected if omitted)")
parser.add_argument("--out",     type=str, default=OUTPUT_CSV,
                    help=f"Output path (default: {OUTPUT_CSV})")
parser.add_argument("--no-save", action="store_true",
                    help="Skip writing the output CSV")
parser.add_argument("--no-clip", action="store_true",
                    help="Skip IQR-based outlier clipping")
args = parser.parse_args()

CSV_PATH = args.data or _find_csv()

if not os.path.exists(CSV_PATH):
    print(f"\n  ❌  CSV not found: {CSV_PATH}")
    print("     Put your dataset in data/ or use --data <path>\n")
    raise SystemExit(1)

# ─────────────────────────────────────────────────────────────────────────
# COUNTRY NAME NORMALISATION MAP
# (shared with app.py — keep them in sync)
# ─────────────────────────────────────────────────────────────────────────
COUNTRY_NAME_MAP: dict[str, str] = {
    # ── Portuguese ──────────────────────────────────────────────────────
    "Alemanha": "Germany",       "Bélgica": "Belgium",      "Belgica": "Belgium",
    "Espanha": "Spain",          "França": "France",         "Franca": "France",
    "Grécia": "Greece",          "Grecia": "Greece",
    "Holanda": "Netherlands",    "Países Baixos": "Netherlands",
    "Itália": "Italy",           "Italia": "Italy",
    "Letônia": "Latvia",         "Letonia": "Latvia",
    "Malásia": "Malaysia",       "Malasia": "Malaysia",
    "Marrocos": "Morocco",
    "Polônia": "Poland",         "Polonia": "Poland",
    "Romênia": "Romania",        "Romania": "Romania",
    "Suécia": "Sweden",          "Suecia": "Sweden",
    "Suíça": "Switzerland",      "Suica": "Switzerland",
    "Turquia": "Turkey",
    "Checa, República": "Czech Republic",
    "Coreia do Sul": "South Korea",
    "Emirados Árabes Unidos": "United Arab Emirates",
    "Estados Unidos": "United States",
    "Reino Unido": "United Kingdom",
    "África do Sul": "South Africa",
    "Nova Zelândia": "New Zealand",
    # ── French ──────────────────────────────────────────────────────────
    "Mexique": "Mexico",         "Brésil": "Brazil",        "Bresil": "Brazil",
    "Chine": "China",            "Allemagne": "Germany",    "Belgique": "Belgium",
    "Espagne": "Spain",          "Grèce": "Greece",         "Grece": "Greece",
    "Pays-Bas": "Netherlands",   "Italie": "Italy",
    "Lettonie": "Latvia",        "Maroc": "Morocco",        "Pologne": "Poland",
    "Roumanie": "Romania",       "Suède": "Sweden",         "Suede": "Sweden",
    "Suisse": "Switzerland",     "Turquie": "Turkey",       "Russie": "Russia",
    "États-Unis": "United States", "Etats-Unis": "United States",
    "Royaume-Uni": "United Kingdom",
    "Corée du Sud": "South Korea",
    "Émirats arabes unis": "United Arab Emirates",
    "Afrique du Sud": "South Africa",
    "Nouvelle-Zélande": "New Zealand",
    "République tchèque": "Czech Republic",
    # ── Spanish ─────────────────────────────────────────────────────────
    "Alemania": "Germany",       "España": "Spain",          "Francia": "France",
    "Países Bajos": "Netherlands",
    "Letonia": "Latvia",         "Marruecos": "Morocco",
    "Rumanía": "Romania",        "Rumania": "Romania",
    "Turquía": "Turkey",         "Rusia": "Russia",         "México": "Mexico",
    "Corea del Sur": "South Korea",
    "Emiratos Árabes Unidos": "United Arab Emirates",
    "Sudáfrica": "South Africa", "Nueva Zelanda": "New Zealand",
    "República Checa": "Czech Republic",
    # ── German ──────────────────────────────────────────────────────────
    "Belgien": "Belgium",        "Frankreich": "France",
    "Griechenland": "Greece",    "Niederlande": "Netherlands",
    "Schweden": "Sweden",        "Schweiz": "Switzerland",
    "Türkei": "Turkey",          "Rumänien": "Romania",
    "Lettland": "Latvia",        "Komoren": "Comoros",
    "Mexiko": "Mexico",          "Russland": "Russia",
    "Vereinigte Staaten": "United States",
    "Vereinigtes Königreich": "United Kingdom",
    "Südkorea": "South Korea",   "Tschechische Republik": "Czech Republic",
    "Südafrika": "South Africa", "Neuseeland": "New Zealand",
    # ── Italian ─────────────────────────────────────────────────────────
    "Belgio": "Belgium",         "Spagna": "Spain",
    "Paesi Bassi": "Netherlands",
    "Marocco": "Morocco",
    "Svezia": "Sweden",          "Svizzera": "Switzerland",
    "Turchia": "Turkey",         "Russia": "Russia",        "Messico": "Mexico",
    "Stati Uniti": "United States", "Regno Unito": "United Kingdom",
    "Sudafrica": "South Africa", "Nuova Zelanda": "New Zealand",
    "Repubblica Ceca": "Czech Republic",
    # ── Russian (Cyrillic) ──────────────────────────────────────────────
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
    "Монголия": "Mongolia",  "Шри-Ланка": "Sri Lanka",
    # ── Turkish ──────────────────────────────────────────────────────────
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
    "Etiyopya": "Ethiopia",  "Tanzanya": "Tanzania",
    "Azerbaycan": "Azerbaijan", "Gürcistan": "Georgia",
    "Ermenistan": "Armenia", "Moğolistan": "Mongolia",
    "Sri Lanka": "Sri Lanka","Yeni Zelanda": "New Zealand",
    # ── Arabic ───────────────────────────────────────────────────────────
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
    # ── French gaps (less common countries) ──────────────────────────────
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
    "Cambodge": "Cambodia",  "Népal": "Nepal",
    "Mongolie": "Mongolia",
    # ── Spanish gaps (less common countries) ─────────────────────────────
    "Islandia": "Iceland",
    "Turkmenistán": "Turkmenistan",
    "Azerbaiyán": "Azerbaijan",
    "Bielorrusia": "Belarus","Uzbekistán": "Uzbekistan",
    "Tayikistán": "Tajikistan", "Kirguistán": "Kyrgyzstan",
    "Tailandia": "Thailand", "Filipinas": "Philippines",
    "Kenia": "Kenya",        "Etiopía": "Ethiopia",
    "Zimbabue": "Zimbabwe",  "Túnez": "Tunisia",
    "Argelia": "Algeria",    "Libia": "Libya",
    "Jordania": "Jordan",    "Líbano": "Lebanon",
    "Siria": "Syria",        "Irak": "Iraq",
    "Afganistán": "Afghanistan",
    "Arabia Saudita": "Saudi Arabia",
    "Arabia Saudí": "Saudi Arabia",
    "Baréin": "Bahrain",     "Omán": "Oman",
    "Yemen": "Yemen",        "Camboya": "Cambodia",
    "Nepal": "Nepal",        "Mongolia": "Mongolia",
    # ── German gaps ──────────────────────────────────────────────────────
    "Island": "Iceland",     "Kolumbien": "Colombia",
    "Aserbaidschan": "Azerbaijan", "Georgien": "Georgia",
    "Armenien": "Armenia",   "Usbekistan": "Uzbekistan",
    "Tadschikistan": "Tajikistan", "Kirgisistan": "Kyrgyzstan",
    "Philippinen": "Philippines",
    "Argentinien": "Argentina", "Bolivien": "Bolivia",
    "Jamaika": "Jamaica",    "Äthiopien": "Ethiopia",
    "Tansania": "Tanzania",  "Uganda": "Uganda",
    "Kamerun": "Cameroon",   "Sambia": "Zambia",
    "Tunesien": "Tunisia",   "Algerien": "Algeria",
    "Libyen": "Libya",       "Jordanien": "Jordan",
    "Libanon": "Lebanon",    "Syrien": "Syria",
    "Saudi-Arabien": "Saudi Arabia",
    "Bahrain": "Bahrain",    "Jemen": "Yemen",
    "Kambodscha": "Cambodia","Mongolei": "Mongolia",
    # ── Common full-name / ISO variants ─────────────────────────────────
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
    # ── Common abbreviations / misspellings ─────────────────────────────
    "Cote d'Ivoire": "Côte d'Ivoire", "Ivory Coast": "Côte d'Ivoire",
    "Korea, South": "South Korea",    "Korea, Republic of": "South Korea",
    "Viet Nam": "Vietnam",            "Việt Nam": "Vietnam",
    "UAE": "United Arab Emirates",
    "USA": "United States",    "US": "United States",
    "UK": "United Kingdom",
}


_CANONICAL_NAMES: list[str] = sorted(
    set(COUNTRY_NAME_MAP.values()),
    key=len, reverse=True,
)

def normalize_country(name: str) -> str:
    if name in COUNTRY_NAME_MAP:
        return COUNTRY_NAME_MAP[name]
    low = name.lower()
    for k, v in COUNTRY_NAME_MAP.items():
        if k.lower() == low:
            return v
    # Substring fallback — catches "USA United States of America" etc.
    for canonical in _CANONICAL_NAMES:
        if canonical.lower() in low:
            return canonical
    return name


# ─────────────────────────────────────────────────────────────────────────
# AQI CATEGORISATION
# ─────────────────────────────────────────────────────────────────────────
AQI_PREFERENCE = [
    "air_quality_us-epa-index",
    "air_quality_gb-defra-index",
    "air_quality_PM2.5",
]


def categorize_aqi(value: float, column: str) -> str:
    if "us-epa-index" in column:
        return {1: "Good", 2: "Moderate",
                3: "Unhealthy for Sensitive Groups",
                4: "Unhealthy", 5: "Very Unhealthy",
                6: "Hazardous"}.get(int(value), "Unknown")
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


# ─────────────────────────────────────────────────────────────────────────
# COLUMNS TO DROP
# ─────────────────────────────────────────────────────────────────────────
# Time-based / not useful for ML or display
TEMPORAL_COLS = [
    "last_updated", "last_updated_epoch",
    "sunrise", "sunset", "moonrise", "moonset",
    "moon_phase", "moon_illumination",
]
# Duplicate units (keep metric; drop imperial / redundant)
DUPLICATE_UNIT_COLS = [
    "temperature_fahrenheit",   # kept: temperature_celsius
    "feels_like_fahrenheit",    # kept: feels_like_celsius
    "visibility_miles",         # kept: visibility_km
    "pressure_in",              # kept: pressure_mb
    "precip_in",                # kept: precip_mm
    "wind_mph",                 # kept: wind_kph
    "gust_mph",                 # kept: gust_kph
]
# Free-text / irrelevant
TEXT_COLS = [
    "location_name", "timezone",
    "condition_text", "wind_direction",
]
ALL_DROP = TEMPORAL_COLS + DUPLICATE_UNIT_COLS + TEXT_COLS


# ─────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────
def _bar(count: int, total: int, width: int = 20) -> str:
    filled = round(width * count / max(total, 1))
    return "█" * filled + "░" * (width - filled)


def _pct(n: int, d: int) -> str:
    return f"{100*n/max(d,1):.1f}%"


def _section(title: str) -> None:
    print(f"\n{'─'*60}")
    print(f"  {title}")
    print(f"{'─'*60}")


# ─────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("  Air Quality — Dataset Preprocessor")
print("="*60)
print(f"\n  Input : {CSV_PATH}")
print(f"  Output: {args.out if not args.no_save else '(not saved — --no-save)'}")

# ── Step 1: Load ──────────────────────────────────────────────────────────
_section("STEP 1 · Load")
df_raw = pd.read_csv(CSV_PATH)
n_rows_raw, n_cols_raw = df_raw.shape
print(f"  Rows   : {n_rows_raw:,}")
print(f"  Columns: {n_cols_raw}")

df = df_raw.copy()

# ── Step 2: Normalize country names ───────────────────────────────────────
_section("STEP 2 · Normalize country names")
if "country" in df.columns:
    before_unique = df["country"].nunique()
    df["country"] = df["country"].astype(str).map(normalize_country)
    after_unique  = df["country"].nunique()
    translated    = (df["country"] != df_raw["country"].astype(str)).sum()
    print(f"  Country names translated : {translated:,} rows")
    print(f"  Unique countries before  : {before_unique}")
    print(f"  Unique countries after   : {after_unique}")
else:
    print("  ⚠  No 'country' column found — skipping")

# ── Step 3: Drop columns ──────────────────────────────────────────────────
_section("STEP 3 · Drop irrelevant / duplicate-unit columns")
actually_dropped = [c for c in ALL_DROP if c in df.columns]
not_found        = [c for c in ALL_DROP if c not in df.columns]
df = df.drop(columns=actually_dropped, errors="ignore")

print(f"  Dropped  ({len(actually_dropped)}) : {', '.join(actually_dropped) or 'none'}")
if not_found:
    print(f"  Not in dataset ({len(not_found)}) : {', '.join(not_found)}")
print(f"  Columns remaining : {len(df.columns)}")

# ── Step 4: Coerce numerics ───────────────────────────────────────────────
_section("STEP 4 · Coerce numeric columns")
coerced = []
for col in df.columns:
    if col != "country":
        before_dtype = df[col].dtype
        converted    = pd.to_numeric(df[col], errors="coerce")
        if converted.dtype != before_dtype:
            df[col] = converted
            coerced.append(col)
print(f"  Columns coerced to numeric : {len(coerced)}")
if coerced:
    print(f"  → {', '.join(coerced)}")

# ── Step 5: Drop duplicates ───────────────────────────────────────────────
_section("STEP 5 · Drop duplicate rows")
n_before = len(df)
df = df.drop_duplicates().reset_index(drop=True)
n_dupes  = n_before - len(df)
print(f"  Duplicate rows removed : {n_dupes:,}  ({_pct(n_dupes, n_before)})")
print(f"  Rows remaining         : {len(df):,}")

# ── Step 6: AQI column & Category ─────────────────────────────────────────
_section("STEP 6 · AQI column & Category label")
aqi_col = next((c for c in AQI_PREFERENCE if c in df.columns), None)
if aqi_col is None:
    print("  ❌  No AQI column found in dataset — cannot continue")
    raise SystemExit(1)

print(f"  Using AQI column : {aqi_col}")

n_before  = len(df)
df = df.dropna(subset=[aqi_col]).reset_index(drop=True)
n_dropped = n_before - len(df)
print(f"  Rows dropped (missing AQI) : {n_dropped:,}")

df["Category"] = df[aqi_col].apply(lambda v: categorize_aqi(v, aqi_col))
df = df[df["Category"] != "Unknown"].reset_index(drop=True)

print(f"\n  Class distribution:")
vc    = df["Category"].value_counts()
total = len(df)
for cat, cnt in vc.items():
    bar = _bar(cnt, total)
    print(f"    {cat:<40} {cnt:>7,}  {bar}  {_pct(cnt,total):>6}")

# ── Step 7: Missing value report ──────────────────────────────────────────
_section("STEP 7 · Missing value summary")
miss = df.isnull().sum()
miss = miss[miss > 0].sort_values(ascending=False)
if miss.empty:
    print("  ✅  No missing values after cleaning!")
else:
    print(f"  {'Column':<45} {'Missing':>8}  {'%':>6}")
    print(f"  {'─'*45}  {'─'*8}  {'─'*6}")
    for col, cnt in miss.items():
        print(f"  {col:<45} {cnt:>8,}  {_pct(cnt,total):>6}")

# ── Step 8: Outlier clipping (optional) ───────────────────────────────────
if not args.no_clip:
    _section("STEP 8 · Outlier clipping  (3 × IQR fence)")
    CLIP_COLS = [
        "temperature_celsius", "humidity", "wind_kph", "pressure_mb",
        "precip_mm", "cloud", "uv_index", "visibility_km", "gust_kph",
        "feels_like_celsius", "wind_degree",
        "air_quality_Carbon_Monoxide", "air_quality_Ozone",
        "air_quality_Nitrogen_dioxide", "air_quality_Sulphur_dioxide",
        "air_quality_PM2.5", "air_quality_PM10",
    ]
    clip_cols = [c for c in CLIP_COLS if c in df.columns and
                 pd.api.types.is_numeric_dtype(df[c])]

    total_clipped = 0
    for col in clip_cols:
        q1, q3 = df[col].quantile([0.25, 0.75])
        iqr    = q3 - q1
        lo, hi = q1 - 3 * iqr, q3 + 3 * iqr
        n_lo   = (df[col] < lo).sum()
        n_hi   = (df[col] > hi).sum()
        if n_lo + n_hi > 0:
            df[col] = df[col].clip(lower=lo, upper=hi)
            total_clipped += n_lo + n_hi
            print(f"  {col:<45}  lo={n_lo:,}  hi={n_hi:,}")

    if total_clipped == 0:
        print("  ✅  No extreme outliers detected")
    else:
        print(f"\n  Total values clipped : {total_clipped:,}")
else:
    _section("STEP 8 · Outlier clipping  [SKIPPED — --no-clip]")

# ── Final summary ─────────────────────────────────────────────────────────
_section("SUMMARY")
print(f"  Raw    : {n_rows_raw:,} rows  ×  {n_cols_raw} columns")
print(f"  Clean  : {len(df):,} rows  ×  {len(df.columns)} columns")
print(f"  Removed: {n_rows_raw - len(df):,} rows  ({_pct(n_rows_raw - len(df), n_rows_raw)} of original)")

print(f"\n  Column list ({len(df.columns)}):")
for i, col in enumerate(df.columns, 1):
    dtype = str(df[col].dtype)
    nn    = df[col].notna().sum()
    print(f"    {i:>3}. {col:<45}  {dtype:<10}  {nn:,} non-null")

# ── Step 9: Save ──────────────────────────────────────────────────────────
if not args.no_save:
    _section("STEP 9 · Save")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    df.to_csv(args.out, index=False, encoding="utf-8")
    size_kb = os.path.getsize(args.out) / 1024
    print(f"  ✅  Saved to : {args.out}")
    print(f"      Size    : {size_kb:,.1f} KB")
    print(f"      Rows    : {len(df):,}")
    print(f"      Columns : {len(df.columns)}")
else:
    print("\n  (Output not saved — --no-save flag set)")

print("\n" + "="*60)
print("  Preprocessing complete!")
print("="*60 + "\n")
