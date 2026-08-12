const API = '';

const COLORS = {
  accent:   '#1F4E79', 
  positive: '#1F7A54', 
  warning:  '#B54708', 
  negative: '#B42318', 
  slate:    '#6E7B8B', 
  info:     '#3D6C99', 
  brown:    '#7A5C3E', 
  teal:     '#3F6B66', 
};

const PALETTE = [
  COLORS.accent, COLORS.slate, COLORS.warning, COLORS.positive,
  COLORS.brown, COLORS.info, COLORS.negative, COLORS.teal,
  '#5B6B79', '#8C6A3F',
];

Chart.defaults.font.family = 'Inter';
Chart.defaults.color = '#98A2B3';
const charts = {};


const PAGE_META = {
  overview:  { title: 'Dashboard Overview',         sub: 'Top KPIs and summary charts — all 45 Walmart stores (2010–2012)' },
  sales:     { title: 'Sales Analysis',             sub: 'Monthly, quarterly and seasonal breakdown' },
  stores:    { title: 'Store Performance',          sub: 'Regional rankings and per-store metrics' },
  forecast:  { title: 'Demand Forecast',            sub: 'LightGBM 12-week forward predictions with confidence bands' },
  economics: { title: 'Economic Signals',           sub: 'CPI, unemployment and IMF macro indicators' },
  weather:   { title: 'Weather Impact',             sub: 'Temperature and fuel price effect on sales (Open-Meteo API)' },
  schema:    { title: 'Data Warehouse Schema',      sub: 'Star schema — fact_sales + 4 dimension tables' },
  queries:   { title: 'SQL Analytics Queries',      sub: '8 analytical queries over the star schema — run interactively' },
  insights:  { title: 'Insights & Recommendations', sub: 'Data-driven findings and recommended actions' },
};

function showPage(name) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById('page-' + name).classList.add('active');
  document.querySelectorAll('.nav-item').forEach(n => {
    if (n.getAttribute('onclick').includes("'" + name + "'")) n.classList.add('active');
  });

  const meta = PAGE_META[name] || {};
  document.getElementById('pageTitle').textContent = meta.title || name;
  document.getElementById('pageSub').textContent = meta.sub || '';

  if (name === 'overview')  loadOverview();
  if (name === 'sales')     loadSales();
  if (name === 'stores')    loadStores();
  if (name === 'forecast')  loadForecast();
  if (name === 'economics') loadEconomics();
  if (name === 'weather')   loadWeather();
  if (name === 'schema')    loadSchema();
  if (name === 'queries')   loadQueries();
  if (name === 'insights')  loadInsights();
}

async function api(path) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

function fmtM(v) { return '$' + (+v).toFixed(2) + 'M'; }
function fmtK(v) { return '$' + (+v / 1000).toFixed(1) + 'K'; }
function fmtN(v) { return (+v).toLocaleString('en-US', { maximumFractionDigits: 0 }); }


let overviewLoaded = false;
async function loadOverview() {
  if (overviewLoaded) return;
  overviewLoaded = true;

  try {
    const k = await api('/api/kpis');
    document.getElementById('kpi-grid').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Total Revenue</div>
        <div class="kpi-value">${fmtM(k.total_sales_millions)}</div>
        <div class="kpi-sub">Across all 45 stores (2010–2012)</div>
        <span class="kpi-badge info">${k.total_weeks} weeks</span>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Avg Weekly Sales</div>
        <div class="kpi-value">${fmtK(k.avg_weekly_sales)}</div>
        <div class="kpi-sub">Per store per week</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Holiday Lift</div>
        <div class="kpi-value">${(+k.holiday_lift_pct || 0).toFixed(1)}%</div>
        <div class="kpi-sub">vs. regular weeks</div>
        <span class="kpi-badge ${(+k.holiday_lift_pct || 0) > 0 ? 'up' : 'down'}">${(+k.holiday_lift_pct || 0) > 0 ? '+' : '−'} Impact</span>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Peak Weekly Sales</div>
        <div class="kpi-value">${fmtM((+k.peak_weekly_sales || 0) / 1e6)}</div>
        <div class="kpi-sub">Single store, single week</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Total Stores</div>
        <div class="kpi-value">${k.total_stores}</div>
        <div class="kpi-sub">US retail locations</div>
        <span class="kpi-badge info">5 regions</span>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Data Period</div>
        <div class="kpi-value">2.7 yrs</div>
        <div class="kpi-sub">Feb 2010 — Oct 2012</div>
      </div>
    `;
  } catch (e) { console.error(e); }

  try {
    const d = await api('/api/sales/monthly');
    mkChart('monthlyTrendChart', 'line', {
      labels: d.map(r => r.period),
      datasets: [{
        label: 'Total Sales ($M)',
        data: d.map(r => +r.total_sales_m),
        borderColor: COLORS.accent, backgroundColor: 'rgba(31,78,121,.08)',
        fill: true, tension: .4, pointRadius: 3, borderWidth: 2,
      }],
    }, { scales: { y: { ticks: { callback: v => '$' + v + 'M' } } } });
  } catch (e) { console.error(e); }

  try {
    const d = await api('/api/sales/seasonal');
    mkChart('seasonChart', 'bar', {
      labels: d.map(r => r.season),
      datasets: [{ label: 'Avg Weekly Sales', data: d.map(r => +r.avg_weekly_sales),
        backgroundColor: PALETTE, borderRadius: 4 }],
    }, { plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/sales/holiday-impact');
    mkChart('holidayChart', 'doughnut', {
      labels: d.map(r => r.week_type),
      datasets: [{ data: d.map(r => +r.avg_sales),
        backgroundColor: [COLORS.warning, COLORS.accent], borderWidth: 0 }],
    }, { plugins: { legend: { position: 'bottom' } } });
  } catch (e) {}

  try {
    const d = await api('/api/stores/by-tier');
    mkChart('tierChart', 'bar', {
      labels: d.map(r => r.size_tier),
      datasets: [{ label: 'Avg Weekly ($)', data: d.map(r => +r.avg_weekly_sales),
        backgroundColor: [COLORS.accent, COLORS.positive, COLORS.warning], borderRadius: 4 }],
    }, { plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}
}


let salesLoaded = false;
async function loadSales() {
  if (salesLoaded) return;
  salesLoaded = true;

  try {
    const d = await api('/api/sales/quarterly');
    mkChart('quarterlyChart', 'bar', {
      labels: d.map(r => r.period),
      datasets: [{
        label: 'Total Sales ($M)', data: d.map(r => +r.total_sales_m),
        backgroundColor: d.map((_, i) => shade(COLORS.accent, i, d.length)), borderRadius: 4,
      }],
    }, { scales: { y: { ticks: { callback: v => '$' + v + 'M' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/sales/monthly');
    const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    const byMonth = {};
    d.forEach(r => { if (!byMonth[r.month]) byMonth[r.month] = []; byMonth[r.month].push(+r.avg_weekly_sales); });
    const avgs = months.map((_, i) => { const v = byMonth[i + 1]; return v ? v.reduce((a, b) => a + b, 0) / v.length : 0; });
    mkChart('monthHeatChart', 'bar', {
      labels: months,
      datasets: [{ label: 'Avg Weekly Sales', data: avgs,
        backgroundColor: avgs.map(v => `rgba(31,78,121,${0.25 + 0.65 * (v / Math.max(...avgs))})`), borderRadius: 4 }],
    }, { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/sales/seasonal');
    mkChart('salesTierDonut', 'doughnut', {
      labels: d.map(r => r.season),
      datasets: [{ data: d.map(r => +r.total_sales_m), backgroundColor: PALETTE.slice(0, 4), borderWidth: 0 }],
    }, { plugins: { legend: { position: 'bottom' } } });
  } catch (e) {}

  try {
    const d = await api('/api/stores/yoy');
    const years = [...new Set(d.map(r => r.year))].sort();
    const totals = years.map(y => d.filter(r => r.year === y).reduce((s, r) => s + +r.annual_sales_m, 0).toFixed(2));
    mkChart('yoyChart', 'bar', {
      labels: years.map(y => 'Year ' + y),
      datasets: [{ label: 'Total Annual Sales ($M)', data: totals,
        backgroundColor: [COLORS.info, COLORS.accent, COLORS.slate], borderRadius: 6 }],
    }, { scales: { y: { ticks: { callback: v => '$' + v + 'M' } } } });
  } catch (e) {}
}


let storesLoaded = false;
async function loadStores() {
  if (storesLoaded) return;
  storesLoaded = true;

  try {
    const d = await api('/api/stores/by-region');
    mkChart('regionChart', 'bar', {
      labels: d.map(r => r.region.replace('_', ' ')),
      datasets: [{ label: 'Total Sales ($M)', data: d.map(r => +r.total_sales_m),
        backgroundColor: PALETTE, borderRadius: 6 }],
    }, { plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: v => '$' + v + 'M' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/stores/top?limit=10');
    mkChart('topStoresChart', 'bar', {
      labels: d.map(r => 'Store ' + r.store_id),
      datasets: [{ label: 'Total Sales ($M)', data: d.map(r => +r.total_sales_m),
        backgroundColor: d.map((_, i) => PALETTE[i % PALETTE.length]), borderRadius: 4 }],
    }, { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { ticks: { callback: v => '$' + v + 'M' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/stores/top?limit=45');
    const tb = document.getElementById('storeTableBody');
    tb.innerHTML = d.map((r, i) => `
      <tr>
        <td><span class="rank-badge">#${i + 1}</span></td>
        <td><strong>Store ${r.store_id}</strong></td>
        <td>${(r.region || '').replace('_', ' ')}</td>
        <td>${r.size_tier}</td>
        <td>${r.city}</td>
        <td>$${(+r.total_sales_m).toFixed(3)}M</td>
        <td>$${fmtN(r.avg_weekly_sales)}</td>
        <td>${(+r.sales_share_pct || 0).toFixed(2)}%</td>
      </tr>`).join('');
  } catch (e) {}
}


let forecastLoaded = false;
async function loadForecast() {
  if (forecastLoaded) return;
  forecastLoaded = true;

  try {
    const m = await api('/api/forecast/model-metrics');
    document.getElementById('model-metrics-grid').innerHTML = `
      <div class="metric-chip"><div class="label">Test MAE</div><div class="value">$${fmtN(m.mae)}</div></div>
      <div class="metric-chip"><div class="label">Test RMSE</div><div class="value">$${fmtN(m.rmse)}</div></div>
      <div class="metric-chip"><div class="label">Test WAPE</div><div class="value" style="color:${COLORS.positive}">${(+m.wape * 100).toFixed(1)}%</div></div>
      <div class="metric-chip"><div class="label">Baseline WAPE</div><div class="value" style="color:${COLORS.warning}">${(+m.baseline_wape * 100).toFixed(1)}%</div></div>
      <div class="metric-chip"><div class="label">Improvement</div><div class="value" style="color:${COLORS.positive}">+${(+m.improvement_pct).toFixed(1)}%</div></div>
      <div class="metric-chip"><div class="label">Train Rows</div><div class="value">${fmtN(m.train_rows)}</div></div>
      <div class="metric-chip"><div class="label">Test Rows</div><div class="value">${fmtN(m.test_rows)}</div></div>
      <div class="metric-chip"><div class="label">Model</div><div class="value" style="font-size:14px">LightGBM</div></div>
    `;

    if (m.top_features && m.top_features.length) {
      const fi = m.top_features.slice(0, 10);
      mkChart('featureImportanceChart', 'bar', {
        labels: fi.map(r => r.feature || r.index),
        datasets: [{ label: 'Importance', data: fi.map(r => r.importance || r[Object.keys(r)[1]]),
          backgroundColor: PALETTE, borderRadius: 4 }],
      }, { indexAxis: 'y', plugins: { legend: { display: false } } });
    }

    mkChart('modelPerfChart', 'bar', {
      labels: ['LightGBM', 'Baseline Mean'],
      datasets: [{ label: 'WAPE (%)', data: [(+m.wape * 100).toFixed(1), (+m.baseline_wape * 100).toFixed(1)],
        backgroundColor: [COLORS.positive, COLORS.warning], borderRadius: 6 }],
    }, { scales: { y: { title: { display: true, text: 'WAPE (%)' }, max: Math.ceil(+m.baseline_wape * 100 + 10) } } });
  } catch (e) {
    document.getElementById('model-metrics-grid').innerHTML = '<div class="error-text">Model metrics not available. Run setup.py first.</div>';
  }

  try {
    const stores = await api('/api/forecast/stores');
    const sel = document.getElementById('forecastStoreSelect');
    stores.forEach(s => { const o = document.createElement('option'); o.value = s; o.text = 'Store ' + s; sel.appendChild(o); });
  } catch (e) {}

  loadForecastChart();
}

async function loadForecastChart() {
  const sid = document.getElementById('forecastStoreSelect').value;
  const url = sid ? `/api/forecast?store_id=${sid}` : '/api/forecast';
  try {
    let d = await api(url);
    if (!d.length) return;

    let labels, predicted, lower, upper;
    if (!sid) {
      const byDate = {};
      d.forEach(r => {
        if (!byDate[r.forecast_date]) byDate[r.forecast_date] = { vals: [], lb: [], ub: [] };
        byDate[r.forecast_date].vals.push(+r.predicted_sales);
        byDate[r.forecast_date].lb.push(+r.lower_bound);
        byDate[r.forecast_date].ub.push(+r.upper_bound);
      });
      const dates = Object.keys(byDate).sort();
      labels = dates;
      predicted = dates.map(dt => { const v = byDate[dt].vals; return v.reduce((a, b) => a + b, 0) / v.length; });
      lower     = dates.map(dt => { const v = byDate[dt].lb;   return v.reduce((a, b) => a + b, 0) / v.length; });
      upper     = dates.map(dt => { const v = byDate[dt].ub;   return v.reduce((a, b) => a + b, 0) / v.length; });
    } else {
      labels    = d.map(r => r.forecast_date);
      predicted = d.map(r => +r.predicted_sales);
      lower     = d.map(r => +r.lower_bound);
      upper     = d.map(r => +r.upper_bound);
    }

    mkChart('forecastChart', 'line', {
      labels,
      datasets: [
        { label: '95% Upper Bound', data: upper, borderColor: 'transparent',
          backgroundColor: 'rgba(31,78,121,.10)', fill: '+1', pointRadius: 0 },
        { label: 'Predicted Sales', data: predicted,
          borderColor: COLORS.accent, backgroundColor: 'rgba(31,78,121,.05)',
          fill: false, tension: .4, borderWidth: 2.5, pointRadius: 4 },
        { label: '95% Lower Bound', data: lower, borderColor: 'transparent',
          backgroundColor: 'rgba(31,78,121,.10)', fill: '-1', pointRadius: 0 },
      ],
    }, {
      scales: { y: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' }, title: { display: true, text: 'Predicted Weekly Sales ($)' } } },
      plugins: { tooltip: { callbacks: { label: ctx => '$' + (+ctx.parsed.y / 1000).toFixed(1) + 'K' } } },
    });
  } catch (e) { console.error(e); }
}


let econLoaded = false;
async function loadEconomics() {
  if (econLoaded) return;
  econLoaded = true;

  try {
    const d = await api('/api/economics/trend');
    mkChart('cpiChart', 'line', {
      labels: d.map(r => r.date),
      datasets: [{ label: 'CPI', data: d.map(r => +r.cpi),
        borderColor: COLORS.info, backgroundColor: 'rgba(61,108,153,.08)', fill: true, tension: .3, pointRadius: 0 }],
    }, { scales: { y: { title: { display: true, text: 'CPI Value' } } } });

    mkChart('unempChart', 'line', {
      labels: d.map(r => r.date),
      datasets: [{ label: 'Unemployment %', data: d.map(r => +r.unemployment_rate),
        borderColor: COLORS.negative, backgroundColor: 'rgba(180,35,24,.08)', fill: true, tension: .3, pointRadius: 0 }],
    }, { scales: { y: { title: { display: true, text: 'Unemployment Rate (%)' } } } });

    mkChart('cpiSalesChart', 'scatter', {
      datasets: [{ label: 'CPI vs. Sales', data: d.map(r => ({ x: +r.cpi, y: +r.avg_sales })),
        backgroundColor: 'rgba(31,78,121,.5)', pointRadius: 4 }],
    }, { scales: { x: { title: { display: true, text: 'CPI' } }, y: { title: { display: true, text: 'Avg Sales ($)' }, ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });

    mkChart('unempSalesChart', 'scatter', {
      datasets: [{ label: 'Unemployment vs. Sales', data: d.map(r => ({ x: +r.unemployment_rate, y: +r.avg_sales })),
        backgroundColor: 'rgba(180,35,24,.5)', pointRadius: 4 }],
    }, { scales: { x: { title: { display: true, text: 'Unemployment (%)' } }, y: { title: { display: true, text: 'Avg Sales ($)' }, ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}

  try {
    const cats = await api('/api/economics/imf-categories');
    const sel = document.getElementById('imfCategorySelect');
    sel.innerHTML = '';
    cats.forEach(c => { const o = document.createElement('option'); o.value = c; o.text = c; if (c === 'All Items') o.selected = true; sel.appendChild(o); });
  } catch (e) {}
  loadImfChart();
}

async function loadImfChart() {
  const cat = document.getElementById('imfCategorySelect').value;
  try {
    const d = await api(`/api/economics/imf?category=${encodeURIComponent(cat)}`);
    if (!d.length) return;
    if (charts['imfChart']) charts['imfChart'].destroy();
    mkChart('imfChart', 'line', {
      labels: d.map(r => r.period),
      datasets: [{ label: cat + ' CPI (IMF)', data: d.map(r => +r.cpi_value),
        borderColor: COLORS.slate, backgroundColor: 'rgba(110,123,139,.08)', fill: true, tension: .3, pointRadius: 0 }],
    }, { scales: { y: { title: { display: true, text: 'Index Value (2015=100)' } } } });
  } catch (e) {}
}


let weatherLoaded = false;
async function loadWeather() {
  if (weatherLoaded) return;
  weatherLoaded = true;

  try {
    const d = await api('/api/weather/temperature-impact');
    mkChart('tempImpactChart', 'bar', {
      labels: d.map(r => r.temperature_cat + ' (' + r.avg_temp_f + '°F)'),
      datasets: [{ label: 'Avg Weekly Sales', data: d.map(r => +r.avg_sales),
        backgroundColor: [COLORS.info, COLORS.accent, COLORS.positive, COLORS.warning, COLORS.negative], borderRadius: 6 }],
    }, { plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/weather/fuel-impact');
    mkChart('fuelChart', 'bar', {
      labels: d.map(r => r.fuel_category + ' ($' + r.avg_fuel_price + ')'),
      datasets: [{ label: 'Avg Weekly Sales', data: d.map(r => +r.avg_sales),
        backgroundColor: [COLORS.positive, COLORS.warning, COLORS.negative, COLORS.info], borderRadius: 6 }],
    }, { plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } } } });
  } catch (e) {}

  try {
    const d = await api('/api/weather/scatter');
    mkChart('tempScatterChart', 'scatter', {
      datasets: [{ label: 'Temp°F vs. Avg Sales', data: d.filter(r => +r.count > 2).map(r => ({ x: +r.temp_f, y: +r.avg_sales })),
        backgroundColor: 'rgba(63,107,102,.55)', pointRadius: 5 }],
    }, { scales: {
      x: { title: { display: true, text: 'Temperature (°F)' } },
      y: { title: { display: true, text: 'Average Weekly Sales ($)' }, ticks: { callback: v => '$' + (v / 1000).toFixed(0) + 'K' } },
    } });
  } catch (e) {}
}


let schemaLoaded = false;
async function loadSchema() {
  if (schemaLoaded) return;
  schemaLoaded = true;

  try {
    const s = await api('/api/schema');
    const tableTypes = {
      fact_sales: 'fact', dim_date: 'dim', dim_store: 'dim',
      dim_weather: 'dim', dim_economics: 'dim', imf_cpi_monthly: 'supp',
      forecasts: 'supp', etl_log: 'supp',
    };
    const grid = document.getElementById('schemaGrid');
    grid.innerHTML = Object.entries(s).map(([tbl, info]) => {
      const tt = tableTypes[tbl] || 'supp';
      const cols = info.columns.map(c => `
        <div class="schema-col">
          <span class="col-name">${c.name}</span>
          <span class="col-type">${c.type}</span>
          ${c.primary_key ? '<span class="col-pk">PK</span>' : ''}
        </div>`).join('');
      return `
        <div class="schema-table-card">
          <div class="schema-table-name">
            ${tbl}
            <span class="table-type-tag tag-${tt}">${tt === 'fact' ? 'FACT' : tt === 'dim' ? 'DIM' : 'SUPP'}</span>
          </div>
          <div class="schema-row-count">${(+info.row_count).toLocaleString()} rows</div>
          ${cols}
        </div>`;
    }).join('');
  } catch (e) {
    document.getElementById('schemaGrid').innerHTML = '<div class="error-text">Error loading schema.</div>';
  }
}


let queriesLoaded = false;
async function loadQueries() {
  if (queriesLoaded) return;
  queriesLoaded = true;

  try {
    const qs = await api('/api/sql-queries');
    const container = document.getElementById('sqlQueriesContainer');
    const qNames = Object.keys(qs);
    container.innerHTML = qNames.map(name => `
      <div class="sql-card">
        <div class="sql-header" id="sql-header-${name}" onclick="toggleSQL('${name}')">
          <div class="sql-qname">${name.replace(/_/g, ' ').replace(/q\d+/, m => 'Query ' + m.replace('q', ''))}</div>
          <span class="sql-toggle">▾</span>
        </div>
        <div class="sql-body" id="sql-body-${name}">
          <pre>${escHtml(qs[name].trim())}</pre>
          <button class="run-btn" onclick="runQuery('${name}')">Run Query</button>
          <div class="query-result" id="result-${name}"></div>
        </div>
      </div>`).join('');
  } catch (e) {}
}

function escHtml(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

function toggleSQL(name) {
  document.getElementById('sql-body-' + name).classList.toggle('open');
  document.getElementById('sql-header-' + name).classList.toggle('open');
}

async function runQuery(name) {
  const res = document.getElementById('result-' + name);
  res.innerHTML = '<div class="loading"><div class="spinner"></div> Running…</div>';
  try {
    const d = await api('/api/run-query/' + name);
    if (!d.length) { res.innerHTML = '<div style="font-size:13px;color:var(--ink-faint)">No results</div>'; return; }
    const cols = Object.keys(d[0]);
    res.innerHTML = `<table class="data-table">
      <thead><tr>${cols.map(c => `<th>${c}</th>`).join('')}</tr></thead>
      <tbody>${d.slice(0, 20).map(r => `<tr>${cols.map(c => `<td>${r[c] !== null ? r[c] : '—'}</td>`).join('')}</tr>`).join('')}</tbody>
    </table>
    ${d.length > 20 ? `<div style="font-size:12px;color:var(--ink-faint);margin-top:6px">Showing first 20 of ${d.length} rows</div>` : ''}`;
  } catch (e) { res.innerHTML = `<div class="error-text">Error: ${e.message}</div>`; }
}


let insightsLoaded = false;
async function loadInsights() {
  if (insightsLoaded) return;
  insightsLoaded = true;

  try {
    const [kpis, seasonal, top, weather, fuel] = await Promise.all([
      api('/api/kpis'), api('/api/sales/seasonal'),
      api('/api/stores/top?limit=3'), api('/api/weather/temperature-impact'),
      api('/api/weather/fuel-impact'),
    ]);
    const topS = seasonal.sort((a, b) => b.avg_weekly_sales - a.avg_weekly_sales)[0];
    const bottomS = seasonal[seasonal.length - 1];
    const topTemp = weather.sort((a, b) => b.avg_sales - a.avg_sales)[0];

    const insights = [
      { tone: 'positive', title: 'Holiday Sales Lift',
        body: `Holiday weeks generate <strong>${(+kpis.holiday_lift_pct || 0).toFixed(1)}% more revenue</strong> than regular weeks. With ${kpis.total_weeks} weeks observed, prioritizing inventory replenishment before holiday windows protects margin.` },
      { tone: 'accent', title: 'Seasonal Peak — ' + topS.season,
        body: `<strong>${topS.season}</strong> consistently delivers the highest average weekly sales at <strong>$${fmtN(topS.avg_weekly_sales)}</strong> per store. ${bottomS.season} is the weakest season at $${fmtN(bottomS.avg_weekly_sales)}. Seasonal inventory planning should reflect this.` },
      { tone: 'warning', title: 'Store Concentration Risk',
        body: `The top 3 stores (<strong>Stores ${top.map(r => '#' + r.store_id).join(', ')}</strong>) collectively represent <strong>${top.reduce((s, r) => s + (+r.sales_share_pct), 0).toFixed(1)}%</strong> of total revenue. High concentration raises supply-chain risk — diversification is worth planning for.` },
      { tone: 'negative', title: 'Temperature-Sales Correlation',
        body: `<strong>${topTemp?.temperature_cat} conditions</strong> (avg ${topTemp?.avg_temp_f}°F) correlate with the highest sales at $${fmtN(topTemp?.avg_sales)} average. Weather-based demand adjustment improves forecast accuracy for seasonal categories.` },
      { tone: 'positive', title: 'Macroeconomic Sensitivity',
        body: `CPI increased steadily from ~160 to ~225 over 2010–2012 while average sales remained resilient, consistent with <strong>inelastic demand</strong> among Walmart shoppers — a relative strength during inflationary periods.` },
      { tone: 'accent', title: 'Fuel Price Impact',
        body: `Fuel prices ranging $${fuel[0]?.avg_fuel_price}–$${fuel[fuel.length - 1]?.avg_fuel_price}/gal correspond to average weekly sales differences of $${fmtN(Math.abs((+fuel[0]?.avg_sales) - (+fuel[fuel.length - 1]?.avg_sales)))}. Higher fuel costs reduce discretionary spend — worth tracking in demand planning.` },
      { tone: 'warning', title: 'Forecast Methodology',
        body: `The LightGBM model uses <strong>temporal lag features (1–52 weeks), rolling statistics, and external signals</strong> (temperature, CPI, unemployment). Recursive multi-step forecasting produces 12-week forward projections with 95% confidence bands.` },
      { tone: 'negative', title: 'Data Warehouse Recommendation',
        body: `The star schema integrates 4 dimension tables with a single fact table (${(6435).toLocaleString()} rows). Extending with <strong>department-level</strong> data and <strong>promotional events</strong> as new dimensions is the highest-value schema enhancement.` },
    ];

    document.getElementById('insightsGrid').innerHTML = insights.map(i => `
      <div class="insight-card ${i.tone}">
        <div class="insight-title">${i.title}</div>
        <div class="insight-body">${i.body}</div>
      </div>`).join('');
  } catch (e) { console.error(e); }
}


function shade(hex, i, total) {
  
  const l = 30 + (i / Math.max(total - 1, 1)) * 30;
  return `hsl(211, 55%, ${l}%)`;
}

function mkChart(id, type, data, extraOptions = {}) {
  if (charts[id]) charts[id].destroy();
  const ctx = document.getElementById(id);
  if (!ctx) return;
  charts[id] = new Chart(ctx, {
    type,
    data,
    options: {
      responsive: true,
      maintainAspectRatio: true,
      ...extraOptions,
      plugins: {
        legend: { labels: { boxWidth: 12, font: { size: 11 } } },
        ...(extraOptions.plugins || {}),
      },
    },
  });
  return charts[id];
}


document.addEventListener('DOMContentLoaded', () => { loadOverview(); });