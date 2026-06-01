/* ============================================================
   AirQ Dashboard — main.js  (fully dynamic, light theme)
   ============================================================ */

// ── App State ─────────────────────────────────────────────────
const S = {
  countries:      [],
  overview:       null,
  aqi_col:        '',
  currentCountry: null,
  charts:         {},
  acIndex:        -1,
  compareIndex:   -1,
  compareOpen:    false,
  refreshSecs:    30,
  refreshLeft:    30,
  refreshTimer:   null,
  HISTORY_KEY:    'airq_history',
};

// ── Chart theme (light) ───────────────────────────────────────
const CHART = {
  textMuted:   '#64748b',
  textDark:    '#1e293b',
  grid:        'rgba(15,23,42,0.07)',
  cardBg:      '#ffffff',
  tooltipBg:   '#1e293b',
  tooltipText: '#f8fafc',
};

// ── AQI Colours & CSS Classes ─────────────────────────────────
const CAT_COLOR = {
  'Good':                           '#16a34a',
  'Moderate':                       '#d97706',
  'Unhealthy for Sensitive Groups': '#ea580c',
  'Unhealthy':                      '#dc2626',
  'Very Unhealthy':                 '#7c3aed',
  'Hazardous':                      '#991b1b',
  'Low':                            '#16a34a',
  'High':                           '#ea580c',
  'Very High':                      '#dc2626',
};
const CAT_BG = {
  'Good':                           'rgba(22,163,74,0.15)',
  'Moderate':                       'rgba(217,119,6,0.15)',
  'Unhealthy for Sensitive Groups': 'rgba(234,88,12,0.15)',
  'Unhealthy':                      'rgba(220,38,38,0.15)',
  'Very Unhealthy':                 'rgba(124,58,237,0.15)',
  'Hazardous':                      'rgba(153,27,27,0.15)',
  'Low':                            'rgba(22,163,74,0.15)',
  'High':                           'rgba(234,88,12,0.15)',
  'Very High':                      'rgba(220,38,38,0.15)',
};
const CAT_CSS = {
  'Good':                           'cat-good',
  'Moderate':                       'cat-moderate',
  'Unhealthy for Sensitive Groups': 'cat-usg',
  'Unhealthy':                      'cat-unhealthy',
  'Very Unhealthy':                 'cat-veryunhlth',
  'Hazardous':                      'cat-hazardous',
  'Low':                            'cat-low',
  'High':                           'cat-high',
  'Very High':                      'cat-very-high',
};
const WEATHER_META = {
  temperature_celsius: { icon: '🌡️', label: 'Temperature',  unit: '°C'   },
  humidity:            { icon: '💧', label: 'Humidity',      unit: '%'    },
  wind_kph:            { icon: '💨', label: 'Wind Speed',    unit: ' kph' },
  precip_mm:           { icon: '🌧️', label: 'Precipitation', unit: ' mm'  },
  pressure_mb:         { icon: '⏲️', label: 'Pressure',      unit: ' mb'  },
  cloud:               { icon: '☁️', label: 'Cloud Cover',   unit: '%'    },
  uv_index:            { icon: '☀️', label: 'UV Index',      unit: ''     },
  feels_like_celsius:  { icon: '🤔', label: 'Feels Like',    unit: '°C'   },
  visibility_km:       { icon: '👁️', label: 'Visibility',    unit: ' km'  },
  gust_kph:            { icon: '🌬️', label: 'Wind Gust',     unit: ' kph' },
};

// ── Shared tooltip defaults ───────────────────────────────────
Chart.defaults.plugins.tooltip.backgroundColor = CHART.tooltipBg;
Chart.defaults.plugins.tooltip.titleColor       = CHART.tooltipText;
Chart.defaults.plugins.tooltip.bodyColor        = CHART.tooltipText;
Chart.defaults.plugins.tooltip.cornerRadius     = 8;
Chart.defaults.plugins.tooltip.padding          = 10;
Chart.defaults.font.family = "'Segoe UI', system-ui, sans-serif";

// ══════════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════════
document.addEventListener('DOMContentLoaded', () => {
  setupSearch();
  setupCompareSearch();
  renderHistoryChips();
  init();
});

async function init() {
  await loadStatus();
  await Promise.all([loadCountries(), loadOverview()]);
  initDataExplorer();
  initWorldMap();          // non-blocking — resolves independently
  startAutoRefresh();
  hideLoader();
}

// ── API helper ────────────────────────────────────────────────
async function apiFetch(url) {
  const r = await fetch(url);
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw e; }
  return r.json();
}

// ── Loader ────────────────────────────────────────────────────
function hideLoader() {
  const el = document.getElementById('loaderOverlay');
  el.classList.add('fade-out');
  setTimeout(() => el.remove(), 600);
}

// ══════════════════════════════════════════════════════════════
// ANIMATED COUNTER
// ══════════════════════════════════════════════════════════════
function animateCounter(el, to, duration = 900, decimals = 0) {
  const start = performance.now();
  const step  = ts => {
    const p = Math.min((ts - start) / duration, 1);
    const v = easeOutCubic(p) * to;
    el.textContent = decimals ? v.toFixed(decimals) : Math.round(v).toLocaleString();
    if (p < 1) requestAnimationFrame(step);
    else el.textContent = decimals ? to.toFixed(decimals) : to.toLocaleString();
  };
  requestAnimationFrame(step);
}
const easeOutCubic = t => 1 - Math.pow(1 - t, 3);

// ══════════════════════════════════════════════════════════════
// AUTO-REFRESH
// ══════════════════════════════════════════════════════════════
function startAutoRefresh() {
  S.refreshLeft = S.refreshSecs;
  clearInterval(S.refreshTimer);
  S.refreshTimer = setInterval(async () => {
    S.refreshLeft--;
    updateRefreshUI();
    if (S.refreshLeft <= 0) {
      S.refreshLeft = S.refreshSecs;
      await doRefresh();
    }
  }, 1000);
}

function updateRefreshUI() {
  const fill = document.getElementById('refreshProgressFill');
  const pct  = ((S.refreshSecs - S.refreshLeft) / S.refreshSecs) * 100;
  if (fill) fill.style.width = pct + '%';
  const txt = document.getElementById('lastUpdatedText');
  if (txt) txt.textContent = `Refresh in ${S.refreshLeft}s`;
}

async function doRefresh() {
  const btn = document.getElementById('refreshBtn');
  if (btn) btn.classList.add('spinning');

  await loadOverview();

  if (S.currentCountry) {
    const d = await apiFetch(`/api/country/${encodeURIComponent(S.currentCountry)}`).catch(() => null);
    if (d) refreshCountryDetail(d);
  }

  const now = new Date().toLocaleTimeString();
  const txt = document.getElementById('lastUpdatedText');
  if (txt) txt.textContent = `Updated ${now}`;
  const sec = document.getElementById('sectionUpdated');
  if (sec) sec.textContent = `Refreshed ${now}`;

  if (btn) setTimeout(() => btn.classList.remove('spinning'), 700);
}

async function manualRefresh() {
  S.refreshLeft = S.refreshSecs;
  updateRefreshUI();
  await doRefresh();
}

// ══════════════════════════════════════════════════════════════
// STATUS
// ══════════════════════════════════════════════════════════════
async function loadStatus() {
  const pill = document.getElementById('statusPill');
  const txt  = document.getElementById('statusText');
  try {
    const d = await apiFetch('/api/status');
    S.aqi_col = d.aqi_col || '';
    pill.classList.add('ok');
    txt.textContent = 'Live';
    document.getElementById('aqiLabel').textContent = fmtCol(d.aqi_col);
    animateCounter(document.getElementById('totalRecords'),   d.total_records,   900);
    animateCounter(document.getElementById('totalCountries'), d.total_countries, 700);
    document.getElementById('modelStatus').textContent = d.model_loaded ? 'Ready ✓' : 'No Model';
  } catch (err) {
    pill.classList.add('err');
    txt.textContent = 'Error';
    const msg = err?.error || 'Cannot reach backend. Is app.py running?';
    toast(`⚠️ ${msg}`, 6000);
  }
}

function fmtCol(col) {
  if (!col) return 'AQI';
  if (col.includes('us-epa'))   return 'US-EPA (1–6)';
  if (col.includes('gb-defra')) return 'GB-DEFRA (1–10)';
  if (col.includes('PM2.5'))    return 'PM2.5 µg/m³';
  return col;
}

// ══════════════════════════════════════════════════════════════
// COUNTRIES
// ══════════════════════════════════════════════════════════════
async function loadCountries() {
  try {
    const d = await apiFetch('/api/countries');
    S.countries = d.countries;
  } catch { S.countries = []; }
}

// ══════════════════════════════════════════════════════════════
// OVERVIEW
// ══════════════════════════════════════════════════════════════
async function loadOverview() {
  try {
    const d = await apiFetch('/api/overview');
    S.overview = d;
    animateCounter(document.getElementById('globalAvg'), d.global_avg_aqi, 800, 2);
    renderCategoryChart(d.category_distribution);
    renderRankingChart(d.top_best_countries, 'best');
    rankingData.best  = d.top_best_countries;
    rankingData.worst = d.top_worst_countries;
  } catch (e) { console.error('Overview error:', e); }
}

// ── Category doughnut ─────────────────────────────────────────
function renderCategoryChart(dist) {
  destroyChart('category');
  const labels = Object.keys(dist);
  const data   = Object.values(dist);
  const ctx    = document.getElementById('categoryChart').getContext('2d');
  S.charts.category = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data,
        backgroundColor: labels.map(l => CAT_BG[l]   || 'rgba(100,116,139,0.15)'),
        borderColor:     labels.map(l => CAT_COLOR[l] || '#64748b'),
        borderWidth: 2,
        hoverOffset: 10,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      animation: { animateRotate: true, duration: 800 },
      plugins: {
        legend: {
          position: 'right',
          labels: {
            color: CHART.textMuted, font: { size: 12, weight: '500' },
            padding: 16, boxWidth: 12, usePointStyle: true,
          }
        },
        tooltip: { callbacks: { label: ctx => {
          const tot = ctx.chart.data.datasets[0].data.reduce((a,b) => a+b, 0);
          return ` ${ctx.label}: ${ctx.parsed.toLocaleString()} (${((ctx.parsed/tot)*100).toFixed(1)}%)`;
        }}}
      },
      cutout: '62%',
    }
  });
}

// ── Rankings bar chart ────────────────────────────────────────
const rankingData = { best: [], worst: [] };

// Only keep rows whose country name is pure Latin / common-extended (no Arabic/CJK/Cyrillic etc.)
function isLatinName(name) {
  return /^[ -ɏḀ-ỿ\s\-'.&,()]+$/.test(name);
}

function renderRankingChart(rows, type) {
  destroyChart('ranking');
  // Filter out any remaining non-Latin country names that won't render in Chart.js
  const clean = rows.filter(r => isLatinName(r.country));

  const isBest  = type === 'best';
  const barColor = isBest ? 'rgba(22,163,74,0.80)' : 'rgba(220,38,38,0.80)';
  const borColor = isBest ? '#16a34a'              : '#dc2626';

  const ctx = document.getElementById('rankingChart').getContext('2d');
  S.charts.ranking = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: clean.map(r => r.country),
      datasets: [{
        label: 'Avg AQI',
        data: clean.map(r => r.avg_aqi),
        backgroundColor: barColor,
        borderColor:     borColor,
        borderWidth: 1.5,
        borderRadius: 6,
        borderSkipped: false,
      }]
    },
    options: {
      indexAxis: 'y', responsive: true, maintainAspectRatio: false,
      animation: { duration: 700 },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ctx => ` AQI: ${ctx.parsed.x}` } }
      },
      scales: {
        x: {
          grid: { color: CHART.grid },
          ticks: { color: CHART.textMuted, font: { size: 11 } },
          border: { color: CHART.grid },
        },
        y: {
          grid: { display: false },
          ticks: { color: CHART.textDark, font: { size: 12, weight: '600' } },
          border: { display: false },
        }
      }
    }
  });
}

function showRanking(type) {
  document.getElementById('btnBest').classList.toggle('active',  type === 'best');
  document.getElementById('btnWorst').classList.toggle('active', type === 'worst');
  document.getElementById('rankingTitle').textContent =
    type === 'best' ? 'Top 10 Cleanest Countries' : 'Top 10 Most Polluted Countries';
  renderRankingChart(rankingData[type], type);
}

// ══════════════════════════════════════════════════════════════
// SEARCH — Main
// ══════════════════════════════════════════════════════════════
function setupSearch() {
  const input = document.getElementById('searchInput');
  const list  = document.getElementById('autocompleteList');
  const clear = document.getElementById('searchClear');

  input.addEventListener('input', () => {
    const q = input.value.trim();
    clear.classList.toggle('hidden', !q);
    q.length ? showAC(q, list, 'acIndex') : closeAC(list);
  });

  input.addEventListener('keydown', e => {
    const items = list.querySelectorAll('li');
    if (e.key === 'ArrowDown') { S.acIndex = Math.min(S.acIndex+1, items.length-1); hlAC(items,'acIndex'); e.preventDefault(); }
    if (e.key === 'ArrowUp')   { S.acIndex = Math.max(S.acIndex-1, 0);              hlAC(items,'acIndex'); e.preventDefault(); }
    if (e.key === 'Enter') {
      if (S.acIndex >= 0 && items[S.acIndex]) selectCountry(items[S.acIndex].dataset.country);
      else if (input.value.trim()) selectCountry(input.value.trim());
    }
    if (e.key === 'Escape') closeAC(list);
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('.search-section')) closeAC(list);
  });
}

// ── Shared autocomplete helpers ───────────────────────────────
function showAC(q, listEl, indexKey) {
  const re   = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
  const hits = S.countries.filter(c => c.toLowerCase().includes(q.toLowerCase())).slice(0, 8);
  if (!hits.length) { closeAC(listEl); return; }

  S[indexKey] = -1;
  listEl.innerHTML = hits.map(c =>
    `<li data-country="${c}">${c.replace(re, '<mark>$1</mark>')}</li>`
  ).join('');

  listEl.querySelectorAll('li').forEach(li => {
    li.onclick = () => {
      if (listEl.id === 'compareAutocompleteList') selectCompareCountry(li.dataset.country);
      else selectCountry(li.dataset.country);
    };
  });

  listEl.classList.add('open');
}

function hlAC(items, indexKey) {
  items.forEach((li, i) => li.classList.toggle('active', i === S[indexKey]));
  if (items[S[indexKey]]) items[S[indexKey]].scrollIntoView({ block: 'nearest' });
}

function closeAC(listEl) {
  listEl.classList.remove('open');
}

function clearSearch() {
  document.getElementById('searchInput').value = '';
  document.getElementById('searchClear').classList.add('hidden');
  closeAC(document.getElementById('autocompleteList'));
  document.getElementById('countryDetail').classList.add('hidden');
  S.currentCountry = null;
  document.title   = 'AirQ Dashboard';
  document.getElementById('searchInput').focus();
}

// ══════════════════════════════════════════════════════════════
// SELECT COUNTRY (main search)
// ══════════════════════════════════════════════════════════════
async function selectCountry(name) {
  document.getElementById('searchInput').value = name;
  document.getElementById('searchClear').classList.remove('hidden');
  closeAC(document.getElementById('autocompleteList'));

  const detail = document.getElementById('countryDetail');
  detail.classList.remove('hidden');
  showSkeleton();
  document.getElementById('searchSpinner').classList.remove('hidden');

  try {
    const d = await apiFetch(`/api/country/${encodeURIComponent(name)}`);
    S.currentCountry = name;
    document.title   = `${name} — AirQ Dashboard`;
    addToHistory(name);
    renderCountryDetail(d);
    detail.scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) {
    hideSkeleton(false);
    detail.classList.add('hidden');
    const sugg = e.suggestions?.length ? `  Try: ${e.suggestions.join(', ')}` : '';
    toast(`❌ ${e.error || 'Not found'}.${sugg}`, 4500);
  } finally {
    document.getElementById('searchSpinner').classList.add('hidden');
  }
}

function refreshCountryDetail(d) {
  document.getElementById('countryName').textContent = d.country;
  document.getElementById('countryMeta').textContent = buildMeta(d);
  const badge = document.getElementById('categoryBadge');
  badge.textContent = d.dominant_category;
  badge.className   = `category-badge ${CAT_CSS[d.dominant_category] || ''}`;
  renderGauge(d.avg_aqi, d.aqi_col);
  renderWeatherGrid(d.avg_stats, d.aqi_col);
  renderBreakdownChart(d.category_breakdown);
  renderMLPrediction(d);
}

// ── Skeleton helpers ──────────────────────────────────────────
function showSkeleton() {
  document.getElementById('skeletonGrid').classList.remove('hidden');
  document.getElementById('detailGrid').classList.add('hidden');
  document.getElementById('compareResult').classList.add('hidden');
}
function hideSkeleton(showGrid = true) {
  document.getElementById('skeletonGrid').classList.add('hidden');
  if (showGrid) document.getElementById('detailGrid').classList.remove('hidden');
}

// ══════════════════════════════════════════════════════════════
// RENDER COUNTRY DETAIL
// ══════════════════════════════════════════════════════════════
function renderCountryDetail(d) {
  hideSkeleton(true);

  document.getElementById('countryName').textContent = d.country;
  document.getElementById('countryMeta').textContent = buildMeta(d);

  const badge = document.getElementById('categoryBadge');
  badge.textContent = d.dominant_category;
  badge.className   = `category-badge ${CAT_CSS[d.dominant_category] || ''}`;

  renderGauge(d.avg_aqi, d.aqi_col);
  renderWeatherGrid(d.avg_stats, d.aqi_col);
  renderBreakdownChart(d.category_breakdown);
  renderMLPrediction(d);

  S.compareOpen = false;
  document.getElementById('compareSearchBar').classList.add('hidden');
  document.getElementById('compareToggle').classList.remove('active');
  document.getElementById('compareResult').classList.add('hidden');
  document.getElementById('compareInput').value = '';
}

function buildMeta(d) {
  return `${d.total_records.toLocaleString()} records · Avg AQI: ${d.avg_aqi} · ${fmtCol(d.aqi_col)}`;
}

// ── AQI Gauge ─────────────────────────────────────────────────
function gaugeConfig(col) {
  if (col.includes('us-epa'))   return { max: 6, segments: [
    { label:'Good',     color:'#16a34a', max:1 }, { label:'Mod',       color:'#d97706', max:2 },
    { label:'USG',      color:'#ea580c', max:3 }, { label:'Unhealthy', color:'#dc2626', max:4 },
    { label:'V.Unhlth', color:'#7c3aed', max:5 }, { label:'Hazardous', color:'#991b1b', max:6 },
  ]};
  if (col.includes('gb-defra')) return { max: 10, segments: [
    { label:'Low',    color:'#16a34a', max:3  }, { label:'Moderate', color:'#d97706', max:6  },
    { label:'High',   color:'#ea580c', max:9  }, { label:'V.High',   color:'#dc2626', max:10 },
  ]};
  return { max: 300, segments: [
    { label:'Good',     color:'#16a34a', max:12    }, { label:'Mod',      color:'#d97706', max:35.4  },
    { label:'USG',      color:'#ea580c', max:55.4  }, { label:'Unhealthy',color:'#dc2626', max:150.4 },
    { label:'V.Unhlth', color:'#7c3aed', max:250.4 }, { label:'Hazardous',color:'#991b1b', max:300   },
  ]};
}

function renderGauge(avgAqi, col) {
  destroyChart('gauge');
  const cfg     = gaugeConfig(col);
  const clamped = Math.min(avgAqi, cfg.max);
  const seg     = cfg.segments.find(s => clamped <= s.max) || cfg.segments.at(-1);

  const gv = document.getElementById('gaugeValue');
  gv.textContent = avgAqi;
  gv.style.color = seg.color;
  document.getElementById('gaugeUnit').textContent = fmtCol(col);

  const ctx = document.getElementById('gaugeChart').getContext('2d');
  S.charts.gauge = new Chart(ctx, {
    type: 'doughnut',
    data: { datasets: [{
      data: [clamped, cfg.max - clamped],
      backgroundColor: [seg.color, '#e8edf5'],
      borderWidth: 0, circumference: 180, rotation: 270,
    }]},
    options: {
      responsive: true, maintainAspectRatio: true, aspectRatio: 2, cutout: '72%',
      animation: { animateRotate: true, duration: 900 },
      plugins: { legend: { display: false }, tooltip: { enabled: false } }
    }
  });

  document.getElementById('gaugeScale').innerHTML = cfg.segments.map(s =>
    `<span class="scale-item"><span class="scale-dot" style="background:${s.color}"></span>${s.label}</span>`
  ).join('');
}

// ── Weather grid ──────────────────────────────────────────────
function renderWeatherGrid(avgStats, col) {
  const skip  = [col, 'country_enc'];
  const items = Object.entries(avgStats)
    .filter(([k]) => !skip.includes(k) && WEATHER_META[k])
    .map(([k, v]) => {
      const m = WEATHER_META[k];
      return `<div class="weather-item">
        <div class="weather-item-icon">${m.icon}</div>
        <div class="weather-item-value">${v}${m.unit}</div>
        <div class="weather-item-label">${m.label}</div>
      </div>`;
    });
  document.getElementById('weatherGrid').innerHTML = items.join('') ||
    `<p style="color:var(--text-muted);font-size:13px">No weather data.</p>`;
}

// ── Category breakdown doughnut ───────────────────────────────
function renderBreakdownChart(breakdown) {
  destroyChart('breakdown');
  const labels = Object.keys(breakdown);
  const ctx    = document.getElementById('breakdownChart').getContext('2d');
  S.charts.breakdown = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: Object.values(breakdown),
        backgroundColor: labels.map(l => CAT_BG[l]   || 'rgba(100,116,139,0.15)'),
        borderColor:     labels.map(l => CAT_COLOR[l] || '#64748b'),
        borderWidth: 2, hoverOffset: 8,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      animation: { animateRotate: true, duration: 700 },
      plugins: {
        legend: {
          position: 'right',
          labels: { color: CHART.textMuted, font: { size: 11 }, padding: 10, boxWidth: 10, usePointStyle: true }
        },
        tooltip: { callbacks: { label: ctx => {
          const tot = ctx.chart.data.datasets[0].data.reduce((a,b) => a+b, 0);
          return ` ${ctx.label}: ${ctx.parsed} (${((ctx.parsed/tot)*100).toFixed(1)}%)`;
        }}}
      },
      cutout: '55%',
    }
  });
}

// ── ML Prediction ─────────────────────────────────────────────
function renderMLPrediction(d) {
  const noModel = document.getElementById('mlNoModel');
  const content = document.getElementById('mlContent');
  if (!d.ml_prediction) { noModel.classList.remove('hidden'); content.innerHTML = ''; return; }
  noModel.classList.add('hidden');

  const sorted = Object.entries(d.ml_confidence).sort((a,b) => b[1]-a[1]);
  const bars   = sorted.map(([cat, prob]) => {
    const pct  = (prob*100).toFixed(1);
    const bold = cat === d.ml_prediction ? `font-weight:700;color:var(--text)` : '';
    return `<div class="ml-bar-row">
      <span class="ml-bar-label" style="${bold}">${cat}</span>
      <div class="ml-bar-track">
        <div class="ml-bar-fill" style="width:0%;background:${CAT_COLOR[cat]||'#64748b'}"
             data-target="${pct}"></div>
      </div>
      <span class="ml-bar-pct">${pct}%</span>
    </div>`;
  }).join('');

  content.innerHTML = `
    <div class="ml-predicted">
      <span class="ml-predicted-label">Predicted category (from current data):</span>
      <span class="ml-predicted-badge ${CAT_CSS[d.ml_prediction]||''}">${d.ml_prediction}</span>
    </div>
    <div class="ml-bars">${bars}</div>`;

  // Animate bars after a frame so CSS transition fires
  requestAnimationFrame(() => {
    document.querySelectorAll('.ml-bar-fill[data-target]').forEach(el => {
      el.style.width = el.dataset.target + '%';
    });
  });
}

// ══════════════════════════════════════════════════════════════
// COMPARE
// ══════════════════════════════════════════════════════════════
function toggleCompare() {
  S.compareOpen = !S.compareOpen;
  document.getElementById('compareSearchBar').classList.toggle('hidden', !S.compareOpen);
  document.getElementById('compareToggle').classList.toggle('active', S.compareOpen);
  if (S.compareOpen) document.getElementById('compareInput').focus();
  else {
    document.getElementById('compareResult').classList.add('hidden');
    destroyChart('compare');
  }
}

function setupCompareSearch() {
  const input = document.getElementById('compareInput');
  const list  = document.getElementById('compareAutocompleteList');

  input.addEventListener('input', () => {
    const q = input.value.trim();
    q.length ? showAC(q, list, 'compareIndex') : closeAC(list);
  });

  input.addEventListener('keydown', e => {
    const items = list.querySelectorAll('li');
    if (e.key === 'ArrowDown') { S.compareIndex = Math.min(S.compareIndex+1, items.length-1); hlAC(items,'compareIndex'); e.preventDefault(); }
    if (e.key === 'ArrowUp')   { S.compareIndex = Math.max(S.compareIndex-1, 0);              hlAC(items,'compareIndex'); e.preventDefault(); }
    if (e.key === 'Enter' && S.compareIndex >= 0 && items[S.compareIndex]) selectCompareCountry(items[S.compareIndex].dataset.country);
    if (e.key === 'Escape') closeAC(list);
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('.compare-search-bar')) closeAC(list);
  });
}

async function selectCompareCountry(name) {
  document.getElementById('compareInput').value = name;
  closeAC(document.getElementById('compareAutocompleteList'));
  if (!S.currentCountry) { toast('Search a country first.', 2500); return; }

  toast(`Comparing ${S.currentCountry} vs ${name}…`, 2000);
  try {
    const [d1, d2] = await Promise.all([
      apiFetch(`/api/country/${encodeURIComponent(S.currentCountry)}`),
      apiFetch(`/api/country/${encodeURIComponent(name)}`),
    ]);
    renderComparison(d1, d2);
  } catch (e) {
    toast(`❌ ${e.error || 'Could not load comparison'}`, 3500);
  }
}

function renderComparison(d1, d2) {
  const section = document.getElementById('compareResult');
  section.classList.remove('hidden');
  document.getElementById('compareTitle').textContent = `${d1.country}  vs  ${d2.country}`;

  const SHOW_STATS = ['temperature_celsius','humidity','wind_kph','precip_mm','uv_index','cloud'];

  function card(d, accent) {
    const rows = SHOW_STATS
      .filter(k => d.avg_stats[k] !== undefined && WEATHER_META[k])
      .map(k => {
        const m = WEATHER_META[k];
        return `<div class="compare-stat-row">
          <span class="compare-stat-key">${m.icon} ${m.label}</span>
          <span class="compare-stat-val">${d.avg_stats[k]}${m.unit}</span>
        </div>`;
      }).join('');

    return `<div class="compare-card" style="border-top:3px solid ${accent}">
      <div class="compare-card-name">${d.country}</div>
      <div class="compare-card-meta">Avg AQI: <strong>${d.avg_aqi}</strong> ·
        <span class="${CAT_CSS[d.dominant_category]||''}">${d.dominant_category}</span></div>
      ${rows}
    </div>`;
  }

  document.getElementById('compareCards').innerHTML =
    card(d1, '#4f6ef7') + card(d2, '#16a34a');

  // Grouped bar chart
  destroyChart('compare');
  const keys   = SHOW_STATS.filter(k => WEATHER_META[k] && (d1.avg_stats[k]!==undefined || d2.avg_stats[k]!==undefined));
  const labels = keys.map(k => WEATHER_META[k].label);
  const ctx    = document.getElementById('compareChart').getContext('2d');
  S.charts.compare = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        { label: d1.country, data: keys.map(k => d1.avg_stats[k] ?? 0),
          backgroundColor: 'rgba(79,110,247,0.72)', borderColor: '#4f6ef7',
          borderWidth: 1.5, borderRadius: 5 },
        { label: d2.country, data: keys.map(k => d2.avg_stats[k] ?? 0),
          backgroundColor: 'rgba(22,163,74,0.72)',  borderColor: '#16a34a',
          borderWidth: 1.5, borderRadius: 5 },
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      animation: { duration: 700 },
      plugins: {
        legend: { labels: { color: CHART.textMuted, font: { size: 12, weight: '500' } } }
      },
      scales: {
        x: { grid: { color: CHART.grid }, ticks: { color: CHART.textMuted }, border: { color: CHART.grid } },
        y: { grid: { color: CHART.grid }, ticks: { color: CHART.textMuted }, border: { color: CHART.grid } }
      }
    }
  });

  section.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ══════════════════════════════════════════════════════════════
// SEARCH HISTORY  (localStorage)
// ══════════════════════════════════════════════════════════════
function addToHistory(country) {
  let h = getHistory();
  h = [country, ...h.filter(c => c !== country)].slice(0, 6);
  localStorage.setItem(S.HISTORY_KEY, JSON.stringify(h));
  renderHistoryChips();
}

function getHistory() {
  try { return JSON.parse(localStorage.getItem(S.HISTORY_KEY) || '[]'); }
  catch { return []; }
}

function renderHistoryChips() {
  const h   = getHistory();
  const row = document.getElementById('historyRow');
  if (!h.length) { row.innerHTML = ''; return; }
  row.innerHTML =
    `<span class="history-label">Recent:</span>` +
    h.map(c =>
      `<button type="button" class="history-chip"
               onclick="selectCountry('${c.replace(/'/g, "\\'")}')">${c}</button>`
    ).join('');
}

// ══════════════════════════════════════════════════════════════
// UTILITIES
// ══════════════════════════════════════════════════════════════
function destroyChart(key) {
  if (S.charts[key]) { S.charts[key].destroy(); delete S.charts[key]; }
}

let _toastTimer;
function toast(msg, ms = 3000) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => el.classList.remove('show'), ms);
}

// ══════════════════════════════════════════════════════════════
// DATA EXPLORER
// ══════════════════════════════════════════════════════════════
const DE = {
  page:      1,
  per_page:  25,
  sort:      '',
  order:     'asc',
  country:   '',
  category:  '',
  total:     0,
  pages:     1,
  aqi_col:   '',
  columns:   [],
  debounce:  null,
  catsLoaded: false,
};

const COL_LABELS = {
  country:             'Country',
  Category:            'Category',
  temperature_celsius: 'Temp °C',
  humidity:            'Humidity %',
  wind_kph:            'Wind kph',
  precip_mm:           'Precip mm',
  uv_index:            'UV',
  cloud:               'Cloud %',
  pressure_mb:         'Pressure mb',
};

function initDataExplorer() {
  const countryInput = document.getElementById('deCountryFilter');
  const catSelect    = document.getElementById('deCategoryFilter');
  const perPageSel   = document.getElementById('dePerPage');

  countryInput.addEventListener('input', () => {
    clearTimeout(DE.debounce);
    DE.debounce = setTimeout(() => {
      DE.country = countryInput.value.trim();
      DE.page = 1;
      loadDataPage();
    }, 350);
  });

  catSelect.addEventListener('change', () => {
    DE.category = catSelect.value;
    DE.page = 1;
    loadDataPage();
  });

  perPageSel.addEventListener('change', () => {
    DE.per_page = parseInt(perPageSel.value, 10);
    DE.page = 1;
    loadDataPage();
  });

  loadDataPage();
}

async function loadDataPage() {
  const params = new URLSearchParams({
    page:     DE.page,
    per_page: DE.per_page,
    sort:     DE.sort,
    order:    DE.order,
    country:  DE.country,
    category: DE.category,
  });

  const tbody = document.getElementById('explorerTbody');
  tbody.innerHTML = `<tr><td colspan="10" class="explorer-loading">⏳ Loading…</td></tr>`;

  try {
    const data = await apiFetch(`/api/data?${params}`);

    DE.total  = data.total;
    DE.pages  = data.pages;
    if (!DE.sort)      DE.sort    = data.aqi_col;
    if (!DE.aqi_col)   DE.aqi_col = data.aqi_col;
    if (!DE.columns.length) DE.columns = data.columns;

    // Set AQI column label dynamically
    COL_LABELS[data.aqi_col] = 'AQI';

    // Populate category dropdown once
    if (!DE.catsLoaded && data.categories?.length) {
      const sel = document.getElementById('deCategoryFilter');
      data.categories.forEach(c => {
        const o = document.createElement('option');
        o.value = c; o.textContent = c;
        sel.appendChild(o);
      });
      DE.catsLoaded = true;
    }

    renderExplorerHeader(data.columns, data.aqi_col);
    renderExplorerRows(data.rows, data.columns);
    renderPagination(data.page, data.pages);
    if (_explorerChartOpen) loadExplorerChart();   // refresh chart when filter changes

    const countEl = document.getElementById('explorerCount');
    if (countEl) countEl.textContent = `${data.total.toLocaleString()} records`;

  } catch {
    tbody.innerHTML = `<tr><td colspan="10" class="explorer-loading">❌ Failed to load data</td></tr>`;
  }
}

function renderExplorerHeader(columns) {
  const thead = document.getElementById('explorerThead');
  thead.innerHTML = `<tr>${columns.map(c => {
    const isSorted = DE.sort === c;
    const arrow    = isSorted ? (DE.order === 'asc' ? '↑' : '↓') : '↕';
    return `<th class="${isSorted ? 'sorted' : ''}" onclick="sortExplorer('${c}')">
      ${COL_LABELS[c] || c}<span class="sort-arrow">${arrow}</span>
    </th>`;
  }).join('')}</tr>`;
}

function renderExplorerRows(rows, columns) {
  const tbody = document.getElementById('explorerTbody');
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="${columns.length}" class="explorer-loading">No records match your filters.</td></tr>`;
    return;
  }
  tbody.innerHTML = rows.map(row => {
    const cells = columns.map(c => {
      const v = row[c];
      if (c === 'Category') {
        const cls = CAT_CSS[v] || '';
        return `<td><span class="explorer-cat-badge ${cls}">${v ?? '—'}</span></td>`;
      }
      if (c === 'country') return `<td class="col-country">${v ?? '—'}</td>`;
      if (v === null || v === undefined) return `<td class="col-null">—</td>`;
      return `<td class="col-num">${typeof v === 'number' ? v.toLocaleString() : v}</td>`;
    }).join('');
    return `<tr>${cells}</tr>`;
  }).join('');
}

function sortExplorer(col) {
  if (DE.sort === col) {
    DE.order = DE.order === 'asc' ? 'desc' : 'asc';
  } else {
    DE.sort  = col;
    DE.order = 'asc';
  }
  DE.page = 1;
  loadDataPage();
}

function renderPagination(current, total) {
  const pag = document.getElementById('explorerPagination');
  if (total <= 1) { pag.innerHTML = ''; return; }

  const parts = [];

  parts.push(`<button class="page-btn" ${current === 1 ? 'disabled' : ''}
    onclick="gotoPage(${current - 1})">← Prev</button>`);

  // Build page range with ellipsis
  const pages = [];
  if (total <= 7) {
    for (let i = 1; i <= total; i++) pages.push(i);
  } else {
    pages.push(1);
    if (current > 3) pages.push('…');
    for (let i = Math.max(2, current - 1); i <= Math.min(total - 1, current + 1); i++) pages.push(i);
    if (current < total - 2) pages.push('…');
    pages.push(total);
  }

  pages.forEach(p => {
    if (p === '…') {
      parts.push(`<span class="page-ellipsis">…</span>`);
    } else {
      parts.push(`<button class="page-btn ${p === current ? 'active' : ''}"
        onclick="gotoPage(${p})">${p}</button>`);
    }
  });

  parts.push(`<button class="page-btn" ${current === total ? 'disabled' : ''}
    onclick="gotoPage(${current + 1})">Next →</button>`);

  pag.innerHTML = parts.join('');
}

function gotoPage(p) {
  DE.page = p;
  loadDataPage();
  document.getElementById('explorerSection')
    .scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ── Export CSV ────────────────────────────────────────────────
function exportCSV() {
  const params = new URLSearchParams({
    country:  DE.country,
    category: DE.category,
    sort:     DE.sort,
    order:    DE.order,
  });
  const btn = document.getElementById('deExportBtn');
  if (btn) { btn.textContent = '⏳ Preparing…'; btn.disabled = true; }
  const a = document.createElement('a');
  a.href = `/api/export?${params}`;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => {
    if (btn) { btn.textContent = '⬇ Export CSV'; btn.disabled = false; }
    toast(`✅ Downloaded ${DE.total.toLocaleString()} rows`, 2500);
  }, 1200);
}

// ── Explorer Distribution Chart ───────────────────────────────
let _explorerChartOpen = false;

function toggleExplorerChart() {
  _explorerChartOpen = !_explorerChartOpen;
  const wrap = document.getElementById('explorerChartWrap');
  const btn  = document.getElementById('deChartToggle');
  wrap.classList.toggle('hidden', !_explorerChartOpen);
  btn.classList.toggle('active', _explorerChartOpen);
  btn.textContent = _explorerChartOpen ? '📊 Hide Chart' : '📊 Chart';
  if (_explorerChartOpen) loadExplorerChart();
}

async function loadExplorerChart() {
  const params = new URLSearchParams({ country: DE.country, category: DE.category });
  try {
    const data = await apiFetch(`/api/distribution?${params}`);
    renderExplorerChart(data.distribution, data.total);
  } catch {
    /* silently ignore */
  }
}

function renderExplorerChart(distribution, total) {
  destroyChart('explorerDist');
  const labels = Object.keys(distribution);
  const values = Object.values(distribution);
  const ctx    = document.getElementById('explorerDistChart').getContext('2d');
  S.charts.explorerDist = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        data:            values,
        backgroundColor: labels.map(l => CAT_BG[l]    || 'rgba(100,116,139,0.15)'),
        borderColor:     labels.map(l => CAT_COLOR[l] || '#64748b'),
        borderWidth: 2, borderRadius: 6,
      }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      animation: { duration: 600 },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: {
          label: ctx => ` ${ctx.parsed.y.toLocaleString()} records (${((ctx.parsed.y/total)*100).toFixed(1)}%)`,
        }},
      },
      scales: {
        x: { grid: { color: CHART.grid }, ticks: { color: CHART.textDark, font: { weight: '600' } }, border: { color: CHART.grid } },
        y: { grid: { color: CHART.grid }, ticks: { color: CHART.textMuted }, border: { color: CHART.grid } },
      },
    },
  });
}

// ══════════════════════════════════════════════════════════════
// WORLD AQI MAP  (Leaflet + CartoDB tiles)
// ══════════════════════════════════════════════════════════════
const GEOJSON_URL = '/api/geojson';   // served & cached by Flask — no browser CORS issues

// AQI colour from category name
function aqiCategoryColor(cat) {
  return CAT_COLOR[cat] || '#94a3b8';
}

// Interpolate hex colour for unknown-category fallback
function aqiValueColor(val, min, max) {
  const t = Math.max(0, Math.min(1, (val - min) / Math.max(max - min, 1)));
  // green → yellow → orange → red → purple → dark red
  const stops = [
    [22,163,74],   // green
    [202,138,4],   // yellow
    [234,88,12],   // orange
    [220,38,38],   // red
    [124,58,237],  // purple
    [153,27,27],   // dark red
  ];
  const seg  = t * (stops.length - 1);
  const i    = Math.min(Math.floor(seg), stops.length - 2);
  const frac = seg - i;
  const [r1,g1,b1] = stops[i];
  const [r2,g2,b2] = stops[i + 1];
  const r = Math.round(r1 + (r2-r1)*frac);
  const g = Math.round(g1 + (g2-g1)*frac);
  const b = Math.round(b1 + (b2-b1)*frac);
  return `rgb(${r},${g},${b})`;
}

async function initWorldMap() {
  const mapEl    = document.getElementById('worldMap');
  const loading  = document.getElementById('mapLoading');
  const legendEl = document.getElementById('mapLegend');
  if (!mapEl || typeof L === 'undefined') return;

  try {
    const [mapData, geoData] = await Promise.all([
      apiFetch('/api/map'),
      fetch(GEOJSON_URL).then(r => { if (!r.ok) throw new Error('GeoJSON fetch failed'); return r.json(); }),
    ]);

    // GeoJSON ADMIN name → our normalized dataset name
    const GEO_ALIAS = {
      'united states of america':               'united states',
      'russian federation':                     'russia',
      'viet nam':                               'vietnam',
      'lao pdr':                                'laos',
      'democratic republic of the congo':       'democratic republic of congo',
      'republic of congo':                      'congo',
      'united republic of tanzania':            'tanzania',
      'tanzania, united republic of':           'tanzania',
      'syrian arab republic':                   'syria',
      'iran (islamic republic of)':             'iran',
      'korea, republic of':                     'south korea',
      "democratic people's republic of korea":  'north korea',
      'republic of korea':                      'south korea',
      "côte d'ivoire":                          'ivory coast',
      "cote d'ivoire":                          'ivory coast',
      'czechia':                                'czech republic',
      'bolivia (plurinational state of)':       'bolivia',
      'venezuela (bolivarian republic of)':     'venezuela',
      'taiwan, province of china':              'taiwan',
      'taiwan':                                 'taiwan',
      'north macedonia':                        'macedonia',
      'republic of serbia':                     'serbia',
      'timor-leste':                            'east timor',
      'eswatini':                               'swaziland',
      'cabo verde':                             'cape verde',
      'sao tome and principe':                  'são tomé and príncipe',
      'guinea-bissau':                          'guinea-bissau',
      'brunei darussalam':                      'brunei',
      'moldova, republic of':                   'moldova',
      'republic of moldova':                    'moldova',
      'palestina':                              'palestine',
      'state of palestine':                     'palestine',
      'west bank':                              'palestine',
      'hong kong s.a.r.':                       'hong kong',
      'macao s.a.r':                            'macao',
      'falkland islands':                       'falkland islands (malvinas)',
      'republic of south africa':               'south africa',
      'central african republic':               'central african republic',
    };

    // Build lookup: lowercase name → data
    const lookup = {};
    for (const [name, aqi] of Object.entries(mapData.countries)) {
      lookup[name.toLowerCase()] = { aqi, cat: mapData.categories[name] };
    }

    // Smart resolve: tries exact → alias → substring
    function resolveName(geoName) {
      const low = geoName.toLowerCase();
      if (lookup[low]) return lookup[low];
      const alias = GEO_ALIAS[low];
      if (alias && lookup[alias]) return lookup[alias];
      // substring: if our data name appears inside GeoJSON name or vice versa
      for (const key of Object.keys(lookup)) {
        if (low.includes(key) || key.includes(low)) return lookup[key];
      }
      return null;
    }

    // Init Leaflet
    const map = L.map('worldMap', {
      center: [20, 10], zoom: 2, minZoom: 1, maxZoom: 6,
      zoomControl: true, attributionControl: false,
    });

    // Light basemap (no labels so our choropleth is readable)
    L.tileLayer('https://{s}.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}{r}.png', {
      maxZoom: 6,
    }).addTo(map);

    // Choropleth layer
    function style(feature) {
      const entry = resolveName(feature.properties.ADMIN || '');
      if (!entry) return { fillColor: '#dde6f2', weight: 0.6, color: '#c8d6ea', fillOpacity: 0.55 };
      return {
        fillColor:   aqiCategoryColor(entry.cat),
        weight:      0.6,
        color:       '#fff',
        fillOpacity: 0.78,
      };
    }

    function onEach(feature, layer) {
      const name  = (feature.properties.ADMIN || '');
      const entry = resolveName(name);
      const tip   = entry
        ? `<strong>${name}</strong><br>Avg AQI: <b>${entry.aqi}</b><br>
           <span style="color:${aqiCategoryColor(entry.cat)};font-weight:700">${entry.cat}</span>`
        : `<strong>${name}</strong><br><span style="color:#94a3b8">No data</span>`;
      layer.bindTooltip(tip, { sticky: true, opacity: 0.97 });

      layer.on({
        mouseover(e) { e.target.setStyle({ weight: 2, color: '#4f6ef7', fillOpacity: 0.9 }); },
        mouseout(e)  { geo.resetStyle(e.target); },
        click(e) {
          const n = feature.properties.ADMIN;
          if (n) selectCountry(n);
        },
      });
    }

    const geo = L.geoJSON(geoData, { style, onEachFeature: onEach }).addTo(map);

    // Legend
    const CAT_ORDER = ['Good','Low','Moderate','Unhealthy for Sensitive Groups',
                       'High','Unhealthy','Very Unhealthy','Very High','Hazardous'];
    const presentCats = [...new Set(Object.values(mapData.categories))];
    const legendItems = CAT_ORDER
      .filter(c => presentCats.includes(c))
      .map(c => `<span class="map-legend-item">
        <span class="map-legend-swatch" style="background:${aqiCategoryColor(c)}"></span>
        <span class="map-legend-label">${c}</span>
      </span>`)
      .join('');
    legendEl.innerHTML =
      `<strong style="color:var(--text);margin-right:6px">AQI:</strong>${legendItems}
       <span class="map-legend-item" style="margin-left:8px">
         <span class="map-legend-swatch" style="background:#dde6f2;border-color:#c8d6ea"></span>
         <span class="map-legend-label">No data</span>
       </span>`;

    loading.classList.add('hidden');

  } catch (err) {
    loading.textContent = '⚠️ Map failed to load — see browser console for details';
    console.error('World map error:', err);
  }
}
