# 🌍 Air Quality ML Dashboard

An interactive web dashboard for exploring global air quality data — powered by Flask, Chart.js, Leaflet.js, and a scikit-learn ML model.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![Flask](https://img.shields.io/badge/Flask-3.0-black?logo=flask)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.3-orange?logo=scikit-learn)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Features

- **Overview Cards** — total records, countries covered, average AQI, most common air quality category
- **Top 10 Country Rankings** — bar chart of countries by average AQI
- **Category Breakdown** — doughnut chart showing distribution across Good / Moderate / Unhealthy / Hazardous etc.
- **Data Explorer** — paginated, filterable, sortable table with 9 columns; CSV export in one click
- **Distribution Chart** — per-column histogram toggled inside the explorer
- **World AQI Map** — Leaflet choropleth map; hover any country to see its average AQI and dominant category
- **ML Prediction** — enter weather parameters and get an AQI category prediction from a trained HistGradientBoostingClassifier

---

## Project Structure

```
Air_Quality/
├── app.py              # Flask REST API + server logic
├── air_quality.py      # Model training script
├── preprocess.py       # Data cleaning & preprocessing pipeline
├── run.bat             # Windows one-click launcher
├── requirements.txt
├── templates/
│   └── index.html      # Single-page dashboard UI
├── static/
│   ├── css/style.css
│   └── js/main.js
└── data/
    └── README.md       # Instructions to download the dataset
```

---

## Quick Start

### 1. Clone the repo
```bash
git clone https://github.com/vaibhav211102/Air-Quality.git
cd Air-Quality
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Download the dataset
Download **GlobalWeatherRepository.csv** from Kaggle:
[https://www.kaggle.com/datasets/nelgiriyewithana/global-weather-repository](https://www.kaggle.com/datasets/nelgiriyewithana/global-weather-repository)

Place the CSV file inside the `data/` folder.

### 4. Train the ML model
```bash
python air_quality.py
```
This generates `air_quality_model.pkl` (~600 MB, excluded from Git).

### 5. (Optional) Preprocess / clean the data
```bash
python preprocess.py
```
Saves a cleaned CSV to `data/processed/clean_data.csv`.

### 6. Run the dashboard

**Windows — double-click:**
```
run.bat
```

**Or from terminal:**
```bash
python app.py
```

Open your browser at **[http://localhost:5000](http://localhost:5000)**

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/status` | App health + dataset info |
| GET | `/api/countries` | List of all countries |
| GET | `/api/overview` | Summary stats (total, avg AQI, etc.) |
| GET | `/api/country/<name>` | Stats for a specific country |
| GET | `/api/data` | Paginated, filtered, sorted table data |
| GET | `/api/export` | Download filtered data as CSV |
| GET | `/api/map` | Per-country avg AQI for the world map |
| GET | `/api/distribution` | Category distribution (for chart) |
| GET | `/api/geojson` | Cached GeoJSON for Leaflet map |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, Flask |
| ML Model | scikit-learn `HistGradientBoostingClassifier` |
| Data | pandas, numpy |
| Frontend Charts | Chart.js |
| World Map | Leaflet.js + GeoJSON |
| Styling | Vanilla CSS (no framework) |

---

## Screenshots

> Dashboard overview, world map, and data explorer — all in a single page.

---

## Notes

- The trained model file (`air_quality_model.pkl`) is **not included** in this repo due to its size (~600 MB). Run `python air_quality.py` after adding the dataset to regenerate it.
- Country names in the dataset are normalized across 300+ language variants (Arabic, Russian, Turkish, French, etc.) into English automatically.

---

## License

MIT — free to use and modify.
