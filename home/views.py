import json
import urllib.request
import urllib.parse
import urllib.error
from django.http import HttpResponse, JsonResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt


# ---------------------------------------------------------------------------
# TIP API proxy — forwards /tip-api/<path> → TIP_API_URL/<path>
# Adds x-api-key so the browser never sees the token.
# ---------------------------------------------------------------------------
@csrf_exempt
def tip_api_proxy(request, path):
    base_url = getattr(settings, 'TIP_API_URL', '').rstrip('/')
    api_key  = getattr(settings, 'TIP_API_TOKEN', '')

    if not base_url:
        return JsonResponse({'status': False, 'message': 'TIP_API_URL not configured.'}, status=503)

    # Build target URL (preserve query string)
    qs = request.META.get('QUERY_STRING', '')
    target = f"{base_url}/{path}"
    if qs:
        target += '?' + qs

    headers = {
        'x-api-key': api_key,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }

    body = None
    if request.method in ('POST', 'PUT', 'PATCH'):
        body = request.body  # already bytes

    req = urllib.request.Request(target, data=body, headers=headers, method=request.method)

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw      = resp.read()
            status   = resp.status
            ct       = resp.headers.get('Content-Type', 'application/json')
    except urllib.error.HTTPError as e:
        raw    = e.read()
        status = e.code
        ct     = e.headers.get('Content-Type', 'application/json')
    except urllib.error.URLError as e:
        return JsonResponse({'status': False, 'message': str(e.reason)}, status=502)

    return HttpResponse(raw, status=status, content_type=ct)


# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------
def index(request):
    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Examiner Analysis — TriangleIP</title>
  <link rel='stylesheet' href='/static/tip_design.css'>
  <style>
    /* ── Search ── */
    .search-wrap {
      position: relative;
      max-width: 520px;
    }
    .search-label {
      display: block;
      font-size: 13px;
      font-weight: 600;
      color: var(--tip-text-secondary, #6b7280);
      margin-bottom: 6px;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .search-wrap input {
      width: 100%;
      padding: 10px 16px;
      font-size: 15px;
      font-family: inherit;
      border: 1.5px solid var(--tip-border, #d1d5db);
      border-radius: 8px;
      outline: none;
      color: var(--tip-text-primary, #111827);
      background: #fff;
      box-sizing: border-box;
      transition: border-color 0.18s, box-shadow 0.18s;
    }
    .search-wrap input:focus {
      border-color: var(--tip-primary);
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--tip-primary) 14%, transparent);
    }

    /* ── Dropdown ── */
    #suggest-dropdown {
      position: absolute;
      top: calc(100% + 5px);
      left: 0;
      right: 0;
      background: #fff;
      border: 1.5px solid var(--tip-border, #d1d5db);
      border-radius: 8px;
      box-shadow: 0 10px 28px rgba(0,0,0,0.11);
      z-index: 999;
      max-height: 270px;
      overflow-y: auto;
      display: none;
    }
    #suggest-dropdown .dd-item {
      padding: 10px 16px;
      font-size: 14px;
      cursor: pointer;
      color: var(--tip-text-primary, #111827);
      border-bottom: 1px solid var(--tip-border, #f3f4f6);
      transition: background 0.12s;
    }
    #suggest-dropdown .dd-item:last-child { border-bottom: none; }
    #suggest-dropdown .dd-item:hover,
    #suggest-dropdown .dd-item.focused {
      background: color-mix(in srgb, var(--tip-primary) 9%, #fff);
    }
    #suggest-dropdown .dd-empty {
      padding: 12px 16px;
      font-size: 14px;
      color: var(--tip-text-secondary, #6b7280);
      font-style: italic;
    }

    /* ── Stats grid ── */
    .stats-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 16px;
    }
    .stat-inner-label {
      font-size: 12px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--tip-text-secondary, #6b7280);
      margin-bottom: 6px;
    }
    .stat-inner-value {
      font-size: 34px;
      font-weight: 800;
      color: var(--tip-primary);
      line-height: 1.1;
      margin-bottom: 4px;
    }
    .stat-inner-sub {
      font-size: 12px;
      color: var(--tip-text-secondary, #6b7280);
    }

    /* ── Chart ── */
    .section-title {
      font-size: 15px;
      font-weight: 700;
      color: var(--tip-text-primary, #111827);
      margin: 0 0 18px 0;
    }
    .chart-legend {
      display: flex;
      gap: 22px;
      margin-bottom: 24px;
      flex-wrap: wrap;
    }
    .legend-item {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      font-weight: 600;
      color: var(--tip-text-primary, #111827);
    }
    .legend-swatch {
      width: 14px;
      height: 14px;
      border-radius: 3px;
      flex-shrink: 0;
    }
    .swatch-allowed  { background: var(--tip-primary); }
    .swatch-rejected { background: #f87171; }

    .bar-chart-wrap { display: flex; flex-direction: column; gap: 22px; }
    .bar-group {
      display: grid;
      grid-template-columns: 190px 1fr;
      align-items: center;
      gap: 16px;
    }
    @media (max-width: 560px) {
      .bar-group { grid-template-columns: 1fr; }
    }
    .bar-group-label {
      font-size: 13px;
      font-weight: 600;
      color: var(--tip-text-primary, #111827);
      text-align: right;
    }
    .bar-pair { display: flex; flex-direction: column; gap: 6px; }
    .bar-row  { display: flex; align-items: center; gap: 8px; }
    .bar-type-label {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      min-width: 60px;
      color: var(--tip-text-secondary, #6b7280);
    }
    .bar-track {
      flex: 1;
      height: 18px;
      background: color-mix(in srgb, var(--tip-primary) 8%, #f3f4f6);
      border-radius: 4px;
      overflow: hidden;
    }
    .bar-fill {
      height: 100%;
      border-radius: 4px;
      min-width: 3px;
      transition: width 0.55s cubic-bezier(0.4,0,0.2,1);
    }
    .bar-fill-allowed  { background: var(--tip-primary); }
    .bar-fill-rejected { background: #f87171; }
    .bar-val {
      font-size: 12px;
      font-weight: 700;
      min-width: 32px;
      color: var(--tip-text-secondary, #6b7280);
      text-align: right;
    }

    /* ── Placeholder ── */
    #placeholder {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 340px;
      gap: 14px;
      color: var(--tip-text-secondary, #9ca3af);
      text-align: center;
    }
    #placeholder svg { opacity: 0.30; }
    #placeholder .ph-title {
      font-size: 16px;
      font-weight: 600;
      margin: 0;
      color: var(--tip-text-secondary, #6b7280);
    }
    #placeholder .ph-sub {
      font-size: 14px;
      margin: 0;
      color: var(--tip-text-secondary, #9ca3af);
    }

    /* ── Loading / error ── */
    #loading-indicator {
      display: none;
      align-items: center;
      gap: 12px;
      color: var(--tip-text-secondary, #6b7280);
      font-size: 14px;
      font-weight: 500;
      padding: 28px 0;
    }
    .spinner {
      width: 22px; height: 22px;
      border: 2.5px solid var(--tip-border, #d1d5db);
      border-top-color: var(--tip-primary);
      border-radius: 50%;
      animation: spin 0.72s linear infinite;
      flex-shrink: 0;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
    #error-msg {
      display: none;
      padding: 13px 18px;
      background: #fef2f2;
      border: 1px solid #fca5a5;
      border-radius: 8px;
      color: #dc2626;
      font-size: 14px;
      font-weight: 500;
      margin-top: 16px;
    }

    /* ── Dashboard ── */
    #dashboard { display: none; }
    .examiner-banner {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 26px;
      padding: 14px 20px;
      background: color-mix(in srgb, var(--tip-primary) 6%, #fff);
      border-left: 4px solid var(--tip-primary);
      border-radius: 0 8px 8px 0;
    }
    .examiner-banner-label {
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--tip-text-secondary, #6b7280);
      font-weight: 700;
      margin-bottom: 3px;
    }
    .examiner-banner-name {
      font-size: 20px;
      font-weight: 800;
      color: var(--tip-primary);
    }
    .section-divider {
      border: none;
      border-top: 1px solid var(--tip-border, #e5e7eb);
      margin: 28px 0;
    }
  </style>
</head>
<body>
<nav class="tip-navbar">
  <a class="tip-navbar-brand" href="/">TriangleIP</a>
</nav>

<div class="tip-page">
  <h1 class="tip-page-title">Examiner Analysis</h1>

  <!-- Search Card -->
  <div class="tip-card" style="max-width:600px; margin-bottom:28px;">
    <label class="search-label" for="examiner-input">Search Examiner</label>
    <div class="search-wrap">
      <input
        id="examiner-input"
        type="text"
        placeholder="Type an examiner name (min. 2 characters)…"
        autocomplete="off"
      />
      <div id="suggest-dropdown"></div>
    </div>
  </div>

  <!-- Loading -->
  <div id="loading-indicator">
    <div class="spinner"></div>
    <span>Fetching examiner data…</span>
  </div>

  <!-- Error -->
  <div id="error-msg"></div>

  <!-- Placeholder -->
  <div id="placeholder">
    <svg width="80" height="80" viewBox="0 0 80 80" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle cx="36" cy="36" r="24" stroke="currentColor" stroke-width="3.5"/>
      <line x1="54" y1="54" x2="70" y2="70" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
      <circle cx="36" cy="30" r="8" stroke="currentColor" stroke-width="2.8"/>
      <path d="M20 52c0-8.837 7.163-16 16-16s16 7.163 16 16" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/>
    </svg>
    <p class="ph-title">No examiner selected</p>
    <p class="ph-sub">Search above and click a name to load the analysis dashboard.</p>
  </div>

  <!-- Dashboard -->
  <div id="dashboard">

    <div class="examiner-banner">
      <div>
        <div class="examiner-banner-label">Viewing Examiner</div>
        <div class="examiner-banner-name" id="banner-name"></div>
      </div>
    </div>

    <!-- Summary Stats -->
    <div class="tip-card" style="margin-bottom:24px;">
      <p class="section-title">Summary Statistics</p>
      <div class="stats-grid">

        <div class="tip-card">
          <div class="stat-inner-label">Total Applications</div>
          <div class="stat-inner-value" id="stat-total">—</div>
          <div class="stat-inner-sub">All filings examined</div>
        </div>

        <div class="tip-card">
          <div class="stat-inner-label">Grant Rate</div>
          <div class="stat-inner-value" id="stat-grantrate">—</div>
          <div class="stat-inner-sub">Allowance rate (%)</div>
        </div>

        <div class="tip-card">
          <div class="stat-inner-label">Average Pendency</div>
          <div class="stat-inner-value" id="stat-pendency">—</div>
          <div class="stat-inner-sub">Avg. prosecution duration</div>
        </div>

        <div class="tip-card">
          <div class="stat-inner-label">Avg. Office Actions</div>
          <div class="stat-inner-value" id="stat-avgoa">—</div>
          <div class="stat-inner-sub">Per application</div>
        </div>

      </div>
    </div>

    <hr class="section-divider" />

    <!-- Allowance Rate Chart -->
    <div class="tip-card">
      <p class="section-title">Allowance Rate by Category</p>
      <div class="chart-legend">
        <div class="legend-item">
          <div class="legend-swatch swatch-allowed"></div>
          Allowed
        </div>
        <div class="legend-item">
          <div class="legend-swatch swatch-rejected"></div>
          Rejected
        </div>
      </div>
      <div class="bar-chart-wrap" id="bar-chart-container">
        <!-- injected by JS -->
      </div>
    </div>

  </div><!-- /#dashboard -->
</div><!-- /.tip-page -->

<script>
(function () {
  'use strict';

  const input      = document.getElementById('examiner-input');
  const dropdown   = document.getElementById('suggest-dropdown');
  const dashboard  = document.getElementById('dashboard');
  const placeholder= document.getElementById('placeholder');
  const loading    = document.getElementById('loading-indicator');
  const errorEl    = document.getElementById('error-msg');

  let debounceTimer = null;

  /* ── Utility ── */
  function showLoading(on) {
    loading.style.display = on ? 'flex' : 'none';
  }
  function showError(msg) {
    errorEl.textContent  = msg || '';
    errorEl.style.display = msg ? 'block' : 'none';
  }
  function showDashboard(on) {
    dashboard.style.display   = on  ? 'block' : 'none';
    placeholder.style.display = on  ? 'none'  : 'flex';
  }
  function closeDd() {
    dropdown.style.display = 'none';
    dropdown.innerHTML = '';
  }
  function escHtml(s) {
    return String(s)
      .replace(/&/g,'&amp;').replace(/</g,'&lt;')
      .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  /* ── Suggest ── */
  input.addEventListener('input', function () {
    const q = this.value.trim();
    clearTimeout(debounceTimer);
    if (q.length < 2) { closeDd(); return; }
    debounceTimer = setTimeout(() => fetchSuggestions(q), 230);
  });

  document.addEventListener('click', function (e) {
    if (!e.target.closest('.search-wrap')) closeDd();
  });

  async function fetchSuggestions(q) {
    try {
      const res  = await fetch('/tip-api/v1/examiner/suggest?q=' + encodeURIComponent(q));
      if (!res.ok) { closeDd(); return; }
      const json = await res.json();
      renderDropdown(Array.isArray(json.data) ? json.data : []);
    } catch (_) { closeDd(); }
  }

  function renderDropdown(items) {
    dropdown.innerHTML = '';
    if (!items.length) {
      dropdown.innerHTML = '<div class="dd-empty">No matching examiners found.</div>';
    } else {
      items.forEach(function (item) {
        const div = document.createElement('div');
        div.className   = 'dd-item';
        div.textContent = item.text;
        div.addEventListener('mousedown', function (e) {
          e.preventDefault(); // prevent input blur firing before click
          input.value = item.text;
          closeDd();
          loadExaminerData(item.text);
        });
        dropdown.appendChild(div);
      });
    }
    dropdown.style.display = 'block';
  }

  /* ── Load Examiner Data ── */
  async function loadExaminerData(name) {
    showDashboard(false);
    showError('');
    showLoading(true);

    try {
      const [ovRes, arRes] = await Promise.all([
        fetch('/tip-api/v1/examiner/overview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ examiner_name: name })
        }),
        fetch('/tip-api/v1/examiner/allowance-rate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ examiner_name: name })
        })
      ]);

      const ovJson = await ovRes.json();
      const arJson = await arRes.json();

      if (!ovJson.status) throw new Error(ovJson.message || 'Overview API returned an error.');
      if (!arJson.status) throw new Error(arJson.message || 'Allowance-rate API returned an error.');

      renderDashboard(name, ovJson.data, arJson.data);

    } catch (err) {
      showError('Unable to load data: ' + err.message);
      placeholder.style.display = 'flex';
    } finally {
      showLoading(false);
    }
  }

  /* ── Render Dashboard ── */
  function renderDashboard(name, ovData, arData) {
    document.getElementById('banner-name').textContent = name;

    // ── Stats ──
    const exRule   = ovData.ex_rule  || {};
    const profile  = exRule.profile  || {};
    const oa       = exRule.oa       || {};
    const pendency = exRule.pendency  || {};

    setText('stat-total',
      profile.total != null ? Number(profile.total).toLocaleString() : '—');

    setText('stat-grantrate',
      profile.grant_rate_text != null ? profile.grant_rate_text + '%' : '—');

    setText('stat-pendency',
      pendency.average || profile.average_pendency || '—');

    setText('stat-avgoa',
      oa.average_oa != null ? oa.average_oa : '—');

    // ── Allowance-rate bar chart ──
    const block      = ((arData.ex_rule || {}).allowance || {});
    const allowedObj  = block.allowance     || {};
    const rejectedObj = block.allowance_rej || {};

    const categories    = allowedObj.categories  || rejectedObj.categories || [];
    const allowedSeries  = allowedObj.series    || [];
    const rejectedSeries = rejectedObj.series   || [];

    renderBarChart(categories, allowedSeries, rejectedSeries);

    showDashboard(true);
  }

  function setText(id, val) {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  }

  /* ── Bar Chart ── */
  function renderBarChart(categories, allowedSeries, rejectedSeries) {
    const container = document.getElementById('bar-chart-container');
    container.innerHTML = '';

    if (!categories.length) {
      container.innerHTML = '<p style="color:var(--tip-text-secondary);font-size:14px;">No chart data available.</p>';
      return;
    }

    const allVals = [...allowedSeries, ...rejectedSeries].filter(Number.isFinite);
    const maxVal  = Math.max(...allVals, 1);

    categories.forEach(function (cat, i) {
      const allowed  = allowedSeries[i]  || 0;
      const rejected = rejectedSeries[i] || 0;
      const aPct     = ((allowed  / maxVal) * 100).toFixed(1);
      const rPct     = ((rejected / maxVal) * 100).toFixed(1);

      const group = document.createElement('div');
      group.className = 'bar-group';
      group.innerHTML =
        '<div class="bar-group-label">' + escHtml(cat) + '</div>' +
        '<div class="bar-pair">' +
          '<div class="bar-row">' +
            '<span class="bar-type-label">Allowed</span>' +
            '<div class="bar-track">' +
              '<div class="bar-fill bar-fill-allowed" style="width:' + aPct + '%"></div>' +
            '</div>' +
            '<span class="bar-val">' + allowed + '</span>' +
          '</div>' +
          '<div class="bar-row">' +
            '<span class="bar-type-label">Rejected</span>' +
            '<div class="bar-track">' +
              '<div class="bar-fill bar-fill-rejected" style="width:' + rPct + '%"></div>' +
            '</div>' +
            '<span class="bar-val">' + rejected + '</span>' +
          '</div>' +
        '</div>';

      container.appendChild(group);
    });
  }

})();
</script>
</body>
</html>"""
    return HttpResponse(html, content_type="text/html")
