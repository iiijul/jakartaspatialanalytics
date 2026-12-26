(() => {
  'use strict';

  const CFG = window.__JSA_CONFIG__ || {
    dataBase: 'data/',
    pdfUrl: 'Dokumentasi_Proyek_Jakarta_Spatial_Analytics.pdf',
    geocodeUrl: null,
    backUrl: 'https://iiijul.id/portfolio/',
    version: '1.0.0',
  };

  const CLUSTER_COLORS = {
    'Transit Desert & Rentan Hujan': '#DC2626',
    'Permukiman Padat Minim RTH': '#D97706',
    'Pusat Transit & Aktivitas Padat': '#1D4ED8',
    'Zona Terlayani & Relatif Hijau': '#1B6B46',
  };

  const KOTA_COLORS = {
    'Jakarta Pusat': '#1D4ED8',
    'Jakarta Utara': '#0891B2',
    'Jakarta Barat': '#DC2626',
    'Jakarta Selatan': '#1B6B46',
    'Jakarta Timur': '#D97706',
  };

  const PRESETS = [
    { label: 'Kelapa Gading', query: 'Kelapa Gading, Jakarta Utara', lat: -6.1574, lon: 106.9056, display_name: 'Kelapa Gading, Jakarta Utara, Daerah Khusus Ibukota Jakarta, Indonesia' },
    { label: 'Jl. Jenderal Sudirman', query: 'Jl. Jenderal Sudirman, Jakarta Pusat', lat: -6.2088, lon: 106.8219, display_name: 'Jalan Jenderal Sudirman, Jakarta Pusat, Daerah Khusus Ibukota Jakarta, Indonesia' },
    { label: 'Cengkareng', query: 'Cengkareng, Jakarta Barat', lat: -6.1536, lon: 106.7347, display_name: 'Cengkareng, Jakarta Barat, Daerah Khusus Ibukota Jakarta, Indonesia' },
    { label: 'Kemang', query: 'Kemang, Jakarta Selatan', lat: -6.2607, lon: 106.8133, display_name: 'Kemang, Jakarta Selatan, Daerah Khusus Ibukota Jakarta, Indonesia' },
    { label: 'Cakung', query: 'Cakung, Jakarta Timur', lat: -6.1869, lon: 106.9447, display_name: 'Cakung, Jakarta Timur, Daerah Khusus Ibukota Jakarta, Indonesia' },
  ];

  const BASEMAPS = {
    osm: {
      url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
      attr: '&copy; OpenStreetMap contributors',
    },
    positron: {
      url: 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',
      attr: '&copy; OpenStreetMap contributors &copy; CARTO',
    },
    dark: {
      url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
      attr: '&copy; OpenStreetMap contributors &copy; CARTO',
    },
  };

  const state = {
    summary: null,
    h3: null,
    rail: null,
    h3List: [],
    h3ById: new Map(),
    allKota: [],
    selectedKota: new Set(),
    activeTab: 'addr',
    activeMl: 'flood',
    addrMatches: [],
    addrMap: null,
    addrTileLayer: null,
    addrLayerGroup: null,
    mainMap: null,
    mainTileLayer: null,
    mainOverlayGroup: null,
    mainHexLayers: new Map(),
    simMap: null,
    simTileLayer: null,
    simLayerGroup: null,
    simIdx: 0,
    charts: {},
  };

  // --- Utilities ---
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtInt(n) {
    return Math.round(Number(n) || 0).toLocaleString('id-ID');
  }

  function fmtDec(n, digits = 1) {
    return (Number(n) || 0).toLocaleString('id-ID', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  }

  function fmtSign(n, digits = 0) {
    const v = Number(n) || 0;
    const prefix = v > 0 ? '+' : '';
    return prefix + (digits > 0 ? fmtDec(v, digits) : fmtInt(v));
  }

  function haversineM(lat1, lon1, lat2, lon2) {
    const R = 6371000;
    const toRad = (d) => (d * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1);
    const dLon = toRad(lon2 - lon1);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function pointInRing(lon, lat, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const xi = ring[i][0], yi = ring[i][1];
      const xj = ring[j][0], yj = ring[j][1];
      const intersect = yi > lat !== yj > lat && lon < ((xj - xi) * (lat - yi)) / (yj - yi + 1e-12) + xi;
      if (intersect) inside = !inside;
    }
    return inside;
  }

  function findH3ForPoint(lat, lon) {
    let nearest = null;
    let nearestDist = Infinity;
    for (const feat of state.h3.features) {
      const geom = feat.geometry;
      const rings = geom.type === 'Polygon' ? [geom.coordinates[0]] : geom.coordinates.map((p) => p[0]);
      for (const ring of rings) {
        if (pointInRing(lon, lat, ring)) {
          return { feature: feat, dist: 0 };
        }
      }
      const p = feat.properties;
      const d = haversineM(lat, lon, p.lat, p.lon);
      if (d < nearestDist) {
        nearestDist = d;
        nearest = feat;
      }
    }
    if (nearest && nearestDist <= 1200) {
      return { feature: nearest, dist: nearestDist };
    }
    return { feature: null, dist: nearestDist };
  }

  function findNearestRail(lat, lon) {
    let bestName = 'Stasiun Rel';
    let bestDist = Infinity;
    let bestCoords = null;
    for (const feat of state.rail.features) {
      const [rlon, rlat] = feat.geometry.coordinates;
      const d = haversineM(lat, lon, rlat, rlon);
      if (d < bestDist) {
        bestDist = d;
        bestName = feat.properties?.name || 'Stasiun Rel';
        bestCoords = [rlat, rlon];
      }
    }
    return { name: bestName, dist: bestDist, coords: bestCoords };
  }

  function lerpColor(stops, t) {
    const clamped = Math.max(0, Math.min(1, t));
    const scaled = clamped * (stops.length - 1);
    const idx = Math.min(stops.length - 2, Math.floor(scaled));
    const frac = scaled - idx;
    const c1 = stops[idx];
    const c2 = stops[idx + 1];
    const r = Math.round(c1[0] + (c2[0] - c1[0]) * frac);
    const g = Math.round(c1[1] + (c2[1] - c1[1]) * frac);
    const b = Math.round(c1[2] + (c2[2] - c1[2]) * frac);
    return `rgb(${r},${g},${b})`;
  }

  function hexToRgb(hex) {
    const h = hex.replace('#', '');
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  function getFilteredH3() {
    return state.h3List.filter((p) => state.selectedKota.has(p.kota));
  }

  // --- Theme ---
  function initTheme() {
    const saved = localStorage.getItem('jsa-theme') || 'light';
    applyTheme(saved);
    $('#theme-toggle').addEventListener('click', () => {
      const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      localStorage.setItem('jsa-theme', next);
      applyTheme(next);
      if (state.summary) {
        renderMlCharts();
        renderKotaCharts();
      }
    });
  }

  function applyTheme(mode) {
    document.documentElement.setAttribute('data-theme', mode);
    $('#theme-label').textContent = mode === 'dark' ? 'Mode Terang' : 'Mode Gelap';
    syncMapBasemapsWithTheme(mode);
  }

  function defaultBasemapForTheme() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'osm';
  }

  function setMapTile(map, propName, key) {
    if (!map) return;
    if (state[propName]) map.removeLayer(state[propName]);
    const bm = BASEMAPS[key] || BASEMAPS.osm;
    state[propName] = L.tileLayer(bm.url, { attribution: bm.attr, maxZoom: 19 }).addTo(map);
    state[propName].bringToBack();
  }

  function syncMapBasemapsWithTheme(mode) {
    const target = mode === 'dark' ? 'dark' : 'osm';
    const sel = $('#map-basemap');
    if (sel) sel.value = target;
    if (state.addrMap) setMapTile(state.addrMap, 'addrTileLayer', target);
    if (state.mainMap) setMapTile(state.mainMap, 'mainTileLayer', target);
    if (state.simMap) setMapTile(state.simMap, 'simTileLayer', target);
  }

  function chartColors() {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    return {
      text: dark ? '#CBD5E1' : '#3A3A38',
      muted: dark ? '#94A3B8' : '#6C6C68',
      grid: dark ? 'rgba(148,163,184,0.14)' : 'rgba(17,17,17,0.08)',
      accent: dark ? '#EF4444' : '#D92B2B',
      blue: dark ? '#60A5FA' : '#1D4ED8',
      green: dark ? '#34D399' : '#1B6B46',
      purple: dark ? '#A78BFA' : '#6D28D9',
      neutral: dark ? '#475569' : '#A3A39E',
    };
  }

  // --- Tabs & URL State ---
  function syncFilterBarVisibility() {
    const bar = $('#filter-bar');
    if (!bar) return;
    const show =
      state.activeTab === 'map' ||
      state.activeTab === 'chart' ||
      (state.activeTab === 'ml' && state.activeMl === 'transit');
    bar.hidden = !show;
  }

  function updateUrlState(extra = {}) {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', state.activeTab);
      if (state.activeTab === 'map') {
        url.searchParams.set('layer', $('#map-layer').value);
      } else {
        url.searchParams.delete('layer');
      }
      Object.entries(extra).forEach(([k, v]) => {
        if (v) url.searchParams.set(k, v);
        else url.searchParams.delete(k);
      });
      window.history.replaceState(null, '', url.toString());
    } catch (_) {
      // ignore if history API restricted
    }
  }

  function activateTab(target, skipUrl = false) {
    state.activeTab = target;
    $$('.tab-btn').forEach((b) => {
      const active = b.dataset.tab === target;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', String(active));
    });
    $$('.tab-panel').forEach((p) => {
      const active = p.id === `panel-${target}`;
      p.classList.toggle('active', active);
      p.hidden = !active;
    });
    syncFilterBarVisibility();
    if (!skipUrl) updateUrlState();

    if (target === 'addr' && state.addrMap) {
      setTimeout(() => state.addrMap.invalidateSize(), 60);
    }
    if (target === 'map') {
      ensureMainMap();
      renderMainMap();
      setTimeout(() => state.mainMap && state.mainMap.invalidateSize(), 60);
    }
    if (target === 'sim') {
      ensureSimMap();
      updateSimulator();
      setTimeout(() => state.simMap && state.simMap.invalidateSize(), 60);
    }
    if (target === 'ml') {
      renderMlCharts();
    }
    if (target === 'chart') {
      renderKotaCharts();
    }
  }

  function initTabs() {
    $$('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => activateTab(btn.dataset.tab));
    });

    $$('.finding-card').forEach((card) => {
      card.addEventListener('click', () => {
        const j = card.dataset.jump;
        if (j === 'top10') {
          activateTab('chart');
          setTimeout(() => $('#tbl-top10')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 120);
        } else if (j === 'walkcov') {
          $('#map-layer').value = 'walkcov';
          activateTab('map');
        } else if (j === 'flood') {
          $('#map-layer').value = 'flood';
          $('#chk-flood').checked = true;
          activateTab('map');
        }
      });
    });
  }

  function flyToHexagonOnMainMap(h3Id, preferredLayer) {
    const feat = state.h3ById.get(h3Id);
    if (!feat) return;
    const p = feat.properties;
    if (!state.selectedKota.has(p.kota)) {
      state.selectedKota.add(p.kota);
      $$('#kota-chips .chip').forEach((c) => {
        if (c.textContent === p.kota) c.classList.add('active');
      });
    }
    if (preferredLayer) $('#map-layer').value = preferredLayer;
    activateTab('map');
    setTimeout(() => {
      if (!state.mainMap) return;
      state.mainMap.invalidateSize();
      state.mainMap.setView([p.lat, p.lon], 14, { animate: true });
      const lyr = state.mainHexLayers.get(h3Id);
      if (lyr) lyr.openPopup();
    }, 140);
  }

  // --- Kota Filter ---
  function initKotaFilter() {
    const wrap = $('#kota-chips');
    wrap.innerHTML = '';
    state.allKota.forEach((k) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip active';
      btn.textContent = k;
      btn.addEventListener('click', () => {
        if (state.selectedKota.has(k)) {
          if (state.selectedKota.size === 1) return; // keep at least 1 selected
          state.selectedKota.delete(k);
          btn.classList.remove('active');
        } else {
          state.selectedKota.add(k);
          btn.classList.add('active');
        }
        onFilterChanged();
      });
      wrap.appendChild(btn);
    });
  }

  function onFilterChanged() {
    if (state.activeTab === 'map') renderMainMap();
    if (state.activeTab === 'ml' && state.activeMl === 'transit') renderMlCharts();
    if (state.activeTab === 'chart') renderKotaCharts();
  }

  // --- TAB 1: CEK KONDISI ALAMAT ---
  function initAddressTab() {
    const presetRow = $('#addr-presets');
    PRESETS.forEach((pr, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'preset-btn' + (idx === 0 ? ' active' : '');
      btn.textContent = pr.label;
      btn.addEventListener('click', () => {
        $$('.preset-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        $('#addr-input').value = pr.query;
        renderAddressMatch([pr], pr.query);
      });
      presetRow.appendChild(btn);
    });

    $('#addr-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = $('#addr-input').value.trim();
      if (!q) return;
      $$('.preset-btn').forEach((b) => b.classList.remove('active'));
      const matchedPreset = PRESETS.find((p) => p.query.toLowerCase() === q.toLowerCase());
      if (matchedPreset) {
        renderAddressMatch([matchedPreset], q);
        return;
      }
      await searchAddress(q);
    });

    $('#addr-match-select').addEventListener('change', (e) => {
      const idx = Number(e.target.value) || 0;
      if (state.addrMatches[idx]) {
        showAddressProfile(state.addrMatches[idx], $('#addr-input').value.trim());
      }
    });

    // Initial instant render with preset #0 (Kelapa Gading)
    renderAddressMatch([PRESETS[0]], PRESETS[0].query);
  }

  async function searchAddress(query) {
    const btn = $('#addr-submit');
    const status = $('#addr-status');
    btn.disabled = true;
    status.innerHTML = `<div class="banner info">Mencari koordinat "${esc(query)}" di OpenStreetMap Nominatim...</div>`;
    $('#addr-match-wrap').hidden = true;

    try {
      let results = [];
      if (CFG.geocodeUrl) {
        const res = await fetch(`${CFG.geocodeUrl}?q=${encodeURIComponent(query)}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        results = await res.json();
      } else {
        const fullQ = query.toLowerCase().includes('jakarta') ? query : `${query}, Jakarta, Indonesia`;
        const params = new URLSearchParams({
          q: fullQ,
          format: 'json',
          limit: '5',
          countrycodes: 'id',
          viewbox: '106.68,-6.08,106.98,-6.38',
          bounded: '0',
        });
        const res = await fetch(`https://nominatim.openstreetmap.org/search?${params.toString()}`, {
          headers: { Accept: 'application/json' },
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const raw = await res.json();
        results = raw.map((r) => ({
          display_name: r.display_name,
          lat: parseFloat(r.lat),
          lon: parseFloat(r.lon),
        }));
      }

      status.innerHTML = '';
      if (!results || results.length === 0) {
        $('#addr-result').hidden = true;
        status.innerHTML = `<div class="banner warn">Alamat <strong>"${esc(query)}"</strong> tidak ditemukan. Coba tulis nama jalan, kelurahan, atau kecamatan yang lebih umum (mis. <em>Tebet, Jakarta Selatan</em>).</div>`;
      } else {
        renderAddressMatch(results, query);
      }
    } catch (err) {
      status.innerHTML = `<div class="banner error">Gagal menghubungi layanan geocoding OpenStreetMap Nominatim (${esc(err.message)}). Silakan coba lagi atau pilih salah satu preset kawasan di atas.</div>`;
    } finally {
      btn.disabled = false;
    }
  }

  function renderAddressMatch(results, query) {
    state.addrMatches = results;
    const wrap = $('#addr-match-wrap');
    const sel = $('#addr-match-select');
    if (results.length > 1) {
      sel.innerHTML = results
        .map((r, i) => `<option value="${i}">${esc(r.display_name)}</option>`)
        .join('');
      wrap.hidden = false;
    } else {
      wrap.hidden = true;
    }
    showAddressProfile(results[0], query);
  }

  function showAddressProfile(loc, query) {
    const { feature, dist } = findH3ForPoint(loc.lat, loc.lon);
    if (!feature) {
      $('#addr-result').hidden = true;
      $('#addr-status').innerHTML = `<div class="banner warn">Lokasi <strong>${esc(loc.display_name)}</strong> berada di luar cakupan daratan 5 Kota Administrasi DKI Jakarta (jarak ${fmtDec(dist / 1000, 1)} km dari batas grid). Masukkan alamat di wilayah DKI Jakarta.</div>`;
      return;
    }

    $('#addr-status').innerHTML = '';
    $('#addr-result').hidden = false;

    const p = feature.properties;
    const rail = findNearestRail(loc.lat, loc.lon);

    $('#addr-found-banner').innerHTML = `
      <div class="found-row">
        <div>
          <strong>Lokasi ditemukan:</strong> ${esc(loc.display_name)}<br/>
          <strong>Wilayah:</strong> ${esc(p.kota)} &nbsp;|&nbsp;
          <strong>Klaster GeoAI:</strong> ${esc(p.cluster_label)}
        </div>
        <button id="btn-addr-to-map" type="button" class="btn-secondary">Lihat di Peta DKI →</button>
      </div>
    `;
    $('#btn-addr-to-map').addEventListener('click', () => flyToHexagonOnMainMap(p.h3_id, 'flood'));

    const flProb = Number(p.flood_prob_pct);
    const flTier = flProb >= 60 ? 'high' : flProb >= 40 ? 'warn' : 'low';
    const flTxt = flTier === 'high' ? 'Kerentanan Banjir Tinggi' : flTier === 'warn' ? 'Kerentanan Banjir Sedang' : 'Kerentanan Banjir Rendah';

    const trDist = Number(p.dist_to_transit_m);
    const trTier = trDist <= 350 ? 'low' : trDist <= 600 ? 'warn' : 'high';
    const trTxt = trTier === 'low' ? 'Akses Transit Baik' : trTier === 'warn' ? 'Akses Transit Sedang' : 'Transit Desert (Jauh)';

    const vuScore = Number(p.vulnerability_index);
    const vuTier = vuScore >= 65 ? 'high' : vuScore >= 45 ? 'warn' : 'low';
    const vuTxt = vuTier === 'high' ? 'Kerentanan Tinggi' : vuTier === 'warn' ? 'Kerentanan Sedang' : 'Relatif Tangguh';

    const rocTxt = fmtDec(state.summary.stats.best_flood_roc_auc || 0.66, 2);
    const walkCov = p.walk_500m_coverage_pct != null ? fmtDec(p.walk_500m_coverage_pct, 1) : '—';
    const estWalk = p.est_walk_dist_m != null ? fmtInt(p.est_walk_dist_m) : fmtInt(trDist * 1.3);
    const twiVal = p.twi_mean != null ? fmtDec(p.twi_mean, 2) : '—';

    $('#addr-status-cards').innerHTML = `
      <div class="status-card ${flTier}">
        <div class="status-label">Skor Kerentanan Banjir (ML v2 · ROC-AUC ${rocTxt})</div>
        <div class="status-val ${flTier}">${flTxt} (${fmtDec(flProb, 1)}%)</div>
        <div class="status-hint">Elevasi: <strong>${fmtDec(p.elev_mean_m, 1)} m</strong> (min ${fmtDec(p.elev_min_m, 1)} m) · D8 TWI: <strong>${twiVal}</strong> · Riwayat: <strong>${fmtInt(p.flood_reports_count)} laporan</strong> · Indikator fisik-hidrologis (tanpa drainase mikro).</div>
      </div>
      <div class="status-card ${trTier}">
        <div class="status-label">Akses Mobilitas (Halte Terdeduplikasi 30 m)</div>
        <div class="status-val ${trTier}">${trTxt} (≈${estWalk} m jalan kaki)</div>
        <div class="status-hint">Cakupan jalan kaki 500 m di zona: <strong>${walkCov}%</strong> · Halte unik: <strong>${fmtInt(p.transit_count)}</strong> (ideal ML: ${fmtDec(p.predicted_ideal_transit, 1)}) · Rel terdekat: <strong>${esc(rail.name)}</strong> (${fmtDec(rail.dist / 1000, 2)} km)</div>
      </div>
      <div class="status-card ${vuTier}">
        <div class="status-label">Ketahanan Lingkungan &amp; Kerentanan</div>
        <div class="status-val ${vuTier}">${vuTxt} (${fmtDec(vuScore, 1)}/100)</div>
        <div class="status-hint">Ruang Terbuka Hijau: <strong>${fmtDec(p.green_ratio, 2)}%</strong> · Jarak sungai/kanal: <strong>${fmtInt(p.dist_to_water_m)} m</strong></div>
      </div>
    `;

    const avgPop = state.h3List.reduce((s, r) => s + r.population, 0) / state.h3List.length;
    const avgElev = state.h3List.reduce((s, r) => s + r.elev_mean_m, 0) / state.h3List.length;
    const avgRth = state.h3List.reduce((s, r) => s + r.green_ratio, 0) / state.h3List.length;
    const avgPoi = state.h3List.reduce((s, r) => s + r.poi_count, 0) / state.h3List.length;

    $('#addr-kpis').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Penduduk di Zona (~0,74 km²)</div>
        <div class="kpi-val">${fmtInt(p.population)} jiwa</div>
        <div class="kpi-delta">${fmtSign(p.population - avgPop, 0)} vs rata-rata JKT</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Elevasi &amp; Lereng (DEM 30m)</div>
        <div class="kpi-val">${fmtDec(p.elev_mean_m, 1)} m · ${fmtDec(p.slope_mean_deg, 1)}°</div>
        <div class="kpi-delta">${fmtSign(p.elev_mean_m - avgElev, 1)} m vs rata-rata JKT</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Ruang Terbuka Hijau (RTH)</div>
        <div class="kpi-val">${fmtDec(p.green_ratio, 2)}%</div>
        <div class="kpi-delta">${fmtSign(p.green_ratio - avgRth, 2)}% vs rata-rata JKT</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Fasilitas Harian (POI)</div>
        <div class="kpi-val">${fmtInt(p.poi_count)} titik</div>
        <div class="kpi-delta">${fmtSign(p.poi_count - avgPoi, 1)} vs rata-rata JKT</div>
      </div>
    `;

    const notes = [];
    if (flProb >= 60 || p.elev_mean_m < 8) {
      notes.push(`<strong>Siaga Musim Hujan:</strong> Elevasi tanah relatif rendah (${fmtDec(p.elev_mean_m, 1)} m dpl) dengan probabilitas banjir ML ${fmtDec(flProb, 1)}% dan ${fmtInt(p.flood_reports_count)} riwayat laporan banjir di zona ini. Pantau tinggi muka air dan siapkan rute alternatif saat hujan deras.`);
    } else {
      notes.push(`<strong>Kondisi Topografi Cukup Aman:</strong> Elevasi rata-rata ${fmtDec(p.elev_mean_m, 1)} m dpl dengan probabilitas banjir ML ${fmtDec(flProb, 1)}%.`);
    }
    if (trDist > 500) {
      notes.push(`<strong>Akses Transportasi Publik Terbatas:</strong> Jarak garis lurus ke halte terdekat sekitar ${fmtInt(trDist)} m (≈ ${fmtInt(trDist * 1.3)} m jalan kaki aktual), dengan defisit prediksi ML sebesar ${fmtSign(p.transit_deficit, 1)} halte. Pertimbangkan moda pengumpan (JakLingko/ojol) menuju <strong>${esc(rail.name)}</strong> (${fmtDec(rail.dist / 1000, 2)} km).`);
    } else {
      notes.push(`<strong>Akses Transit Memadai:</strong> Halte terdekat berjarak ±${fmtInt(trDist)} m (${fmtInt(p.transit_count)} titik transit di zona ini), dan stasiun rel terdekat adalah <strong>${esc(rail.name)}</strong> (${fmtDec(rail.dist / 1000, 2)} km).`);
    }
    if (p.green_ratio < 2.0) {
      notes.push(`<strong>Minim Ruang Hijau/Resapan:</strong> Proporsi RTH hanya ${fmtDec(p.green_ratio, 2)}%. Area ini sangat diuntungkan oleh penambahan lubang biopori, sumur resapan, dan taman mikro.`);
    } else {
      notes.push(`<strong>Daya Resapan Relatif Baik:</strong> Proporsi Ruang Terbuka Hijau mencapai ${fmtDec(p.green_ratio, 2)}% (di atas rata-rata banyak zona padat Jakarta).`);
    }
    $('#addr-recs').innerHTML = notes.map((n) => `<li>${n}</li>`).join('');

    // Render focus map
    if (!state.addrMap) {
      state.addrMap = L.map('addr-map', { scrollWheelZoom: false, preferCanvas: true }).setView([loc.lat, loc.lon], 14);
      setMapTile(state.addrMap, 'addrTileLayer', defaultBasemapForTheme());
      state.addrLayerGroup = L.layerGroup().addTo(state.addrMap);
    } else {
      state.addrLayerGroup.clearLayers();
      state.addrMap.setView([loc.lat, loc.lon], 14);
    }

    L.geoJSON(feature, {
      style: {
        fillColor: CLUSTER_COLORS[p.cluster_label] || '#1D4ED8',
        color: '#111111',
        weight: 2,
        fillOpacity: 0.24,
      },
    })
      .bindTooltip(`Zona H3 ${p.h3_id} (${p.kota}) — ${p.cluster_label}`)
      .addTo(state.addrLayerGroup);

    L.circle([loc.lat, loc.lon], {
      radius: 500,
      color: '#1D4ED8',
      weight: 1.5,
      fillColor: '#3B82F6',
      fillOpacity: 0.1,
    })
      .bindTooltip('Radius jalan kaki 500 meter dari alamat')
      .addTo(state.addrLayerGroup);

    L.circleMarker([loc.lat, loc.lon], {
      radius: 8,
      color: '#FFFFFF',
      weight: 2,
      fillColor: '#D92B2B',
      fillOpacity: 1,
    })
      .bindPopup(`<strong>${esc(loc.display_name)}</strong><br/>Elevasi: ${fmtDec(p.elev_mean_m, 1)} m · Prob. Banjir: ${fmtDec(p.flood_prob_pct, 1)}%`)
      .bindTooltip(`Alamat dicari: ${esc(query)}`)
      .addTo(state.addrLayerGroup);

    if (rail.coords) {
      L.circleMarker(rail.coords, {
        radius: 6,
        color: '#FFFFFF',
        weight: 1.5,
        fillColor: '#1D4ED8',
        fillOpacity: 0.95,
      })
        .bindTooltip(`Stasiun Rel Terdekat: ${esc(rail.name)} (${fmtDec(rail.dist / 1000, 2)} km)`)
        .addTo(state.addrLayerGroup);
    }

    setTimeout(() => state.addrMap.invalidateSize(), 60);
  }

  // --- TAB 2: PETA INTERAKTIF DKI ---
  function initMapTabControls() {
    ['#map-layer', '#map-basemap', '#chk-flood', '#chk-rail', '#chk-top10'].forEach((sel) => {
      $(sel).addEventListener('change', () => {
        if (sel === '#map-basemap' && state.mainMap) {
          setMainBasemap($('#map-basemap').value);
        }
        if (sel === '#map-layer') updateUrlState();
        renderMainMap();
      });
    });
  }

  function ensureMainMap() {
    if (state.mainMap) return;
    state.mainMap = L.map('main-map', { scrollWheelZoom: true, preferCanvas: true }).setView([-6.2088, 106.8456], 11);
    const bm = $('#map-basemap').value || defaultBasemapForTheme();
    setMainBasemap(bm);
    state.mainOverlayGroup = L.layerGroup().addTo(state.mainMap);
  }

  function setMainBasemap(key) {
    setMapTile(state.mainMap, 'mainTileLayer', key);
  }

  function renderMainMap() {
    if (!state.mainMap) return;
    const filtered = getFilteredH3();
    const totalPop = filtered.reduce((s, r) => s + r.population, 0);
    const underPop = filtered.reduce((s, r) => s + r.underserved_pop, 0);
    const avgElev = filtered.length ? filtered.reduce((s, r) => s + r.elev_mean_m, 0) / filtered.length : 0;
    const floodRep = filtered.reduce((s, r) => s + r.flood_reports_count, 0);
    const riskStops = filtered.filter((r) => r.flood_prob_pct >= 60).reduce((s, r) => s + r.transit_count, 0);

    $('#map-kpis').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Penduduk Terfilter</div><div class="kpi-val">${fmtInt(totalPop)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Warga &gt;500m Halte</div><div class="kpi-val">${fmtInt(underPop)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Rata-rata Elevasi</div><div class="kpi-val">${fmtDec(avgElev, 1)} m</div></div>
      <div class="kpi-card"><div class="kpi-label">Laporan Banjir (2023–26)</div><div class="kpi-val">${fmtInt(floodRep)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Halte Risiko Banjir ≥60%</div><div class="kpi-val">${fmtInt(riskStops)}</div></div>
    `;

    state.mainOverlayGroup.clearLayers();
    state.mainHexLayers.clear();
    const mode = $('#map-layer').value;
    const filteredFeatures = state.h3.features.filter((f) => state.selectedKota.has(f.properties.kota));

    const palettes = {
      flood: ['#059669', '#FDE047', '#F97316', '#DC2626'].map(hexToRgb),
      walkcov: ['#DC2626', '#F97316', '#FDE047', '#059669'].map(hexToRgb),
      twi: ['#EFF6FF', '#60A5FA', '#2563EB', '#4C1D95'].map(hexToRgb),
      elev: ['#1D4ED8', '#38BDF8', '#FDE68A', '#15803D'].map(hexToRgb),
      deficit: ['#059669', '#F8FAFC', '#FBBF24', '#DC2626'].map(hexToRgb),
      pop: ['#EFF6FF', '#60A5FA', '#2563EB', '#1E3A8A'].map(hexToRgb),
      vuln: ['#059669', '#FBBF24', '#EA580C', '#DC2626'].map(hexToRgb),
    };

    const popSorted = state.h3List.map((r) => r.population).sort((a, b) => a - b);
    const popMax = Math.max(35000, popSorted[Math.floor(popSorted.length * 0.98)] || 35000);

    function getFill(p) {
      if (mode === 'flood') return lerpColor(palettes.flood, (p.flood_prob_pct - 15) / 70);
      if (mode === 'walkcov') return lerpColor(palettes.walkcov, (p.walk_500m_coverage_pct || 0) / 100);
      if (mode === 'twi') return lerpColor(palettes.twi, ((p.twi_mean || 6.5) - 6.0) / 4.0);
      if (mode === 'elev') return lerpColor(palettes.elev, p.elev_mean_m / 50);
      if (mode === 'cluster') return CLUSTER_COLORS[p.cluster_label] || '#64748B';
      if (mode === 'deficit') return lerpColor(palettes.deficit, (p.transit_deficit + 6) / 16);
      if (mode === 'pop') return lerpColor(palettes.pop, p.population / popMax);
      return lerpColor(palettes.vuln, p.vulnerability_index / 100);
    }

    L.geoJSON(
      { type: 'FeatureCollection', features: filteredFeatures },
      {
        style: (feat) => ({
          fillColor: getFill(feat.properties),
          color: '#1E293B',
          weight: 0.4,
          fillOpacity: mode === 'cluster' ? 0.58 : 0.64,
        }),
        onEachFeature: (feat, layer) => {
          const p = feat.properties;
          const infoHtml =
            `<strong>${esc(p.kota)}</strong> · <span class="mono">${esc(p.h3_id)}</span><br/>` +
            `Klaster: ${esc(p.cluster_label)}<br/>` +
            `Penduduk: <strong>${fmtInt(p.population)}</strong> jiwa · Cakupan 500 m jalan kaki: <strong>${fmtDec(p.walk_500m_coverage_pct || 0, 1)}%</strong><br/>` +
            `Elevasi: <strong>${fmtDec(p.elev_mean_m, 1)} m</strong> (min ${fmtDec(p.elev_min_m, 1)} m) · D8 TWI: <strong>${fmtDec(p.twi_mean || 0, 2)}</strong><br/>` +
            `Skor Banjir ML: <strong>${fmtDec(p.flood_prob_pct, 1)}%</strong> (${fmtInt(p.flood_reports_count)} laporan)<br/>` +
            `Halte unik: <strong>${fmtInt(p.transit_count)}</strong> (defisit ${fmtSign(p.transit_deficit, 1)}) · RTH: ${fmtDec(p.green_ratio, 2)}%`;
          layer.bindTooltip(infoHtml);
          layer.bindPopup(infoHtml, { maxWidth: 300 });
          state.mainHexLayers.set(p.h3_id, layer);
        },
      }
    ).addTo(state.mainOverlayGroup);

    if ($('#chk-flood').checked) {
      state.summary.flood_hotspots
        .filter((r) => state.selectedKota.has(r.kota))
        .forEach((r) => {
          const rad = Math.min(10, 3 + Math.pow(r.flood_reports_count, 0.45));
          L.circleMarker([r.lat, r.lon], {
            radius: rad,
            color: '#6D28D9',
            weight: 1,
            fillColor: '#A855F7',
            fillOpacity: 0.72,
          })
            .bindTooltip(`Hotspot Banjir (${esc(r.kota)}): ${fmtInt(r.flood_reports_count)} laporan · Elevasi ${fmtDec(r.elev_mean_m, 1)} m · Prob ${fmtDec(r.flood_prob_pct, 1)}%`)
            .addTo(state.mainOverlayGroup);
        });
    }

    if ($('#chk-rail').checked) {
      state.rail.features.forEach((feat) => {
        const [lon, lat] = feat.geometry.coordinates;
        const name = feat.properties?.name || 'Stasiun Rel';
        L.circleMarker([lat, lon], {
          radius: 4,
          color: '#FFFFFF',
          weight: 1,
          fillColor: '#1D4ED8',
          fillOpacity: 0.92,
        })
          .bindTooltip(`Stasiun: ${esc(name)}`)
          .addTo(state.mainOverlayGroup);
      });
    }

    if ($('#chk-top10').checked) {
      state.summary.top10_priority
        .filter((r) => state.selectedKota.has(r.kota))
        .forEach((r) => {
          L.circleMarker([r.lat, r.lon], {
            radius: 7,
            color: '#FFFFFF',
            weight: 2,
            fillColor: '#D92B2B',
            fillOpacity: 1,
          })
            .bindPopup(
              `<strong>#${r.rank} Prioritas — ${esc(r.area_label || r.kota)} (${esc(r.kota)})</strong><br/>` +
                `Skor Kerentanan: <strong>${fmtDec(r.vulnerability_index, 1)}</strong> / 100<br/>` +
                `Jarak Transit: ${fmtInt(r.dist_to_transit_m)} m · RTH: ${fmtDec(r.green_ratio, 2)}%<br/>` +
                `Rekomendasi: ${esc(r.rekomendasi)}`
            )
            .bindTooltip(`Prioritas #${r.rank}: ${esc(r.area_label || r.kota)} (${esc(r.kota)})`)
            .addTo(state.mainOverlayGroup);
        });
    }

    renderMapLegend(mode, popMax);
  }

  function renderMapLegend(mode, popMax) {
    const leg = $('#map-legend');
    if (mode === 'cluster') {
      leg.innerHTML = `<div class="legend-items">${Object.entries(CLUSTER_COLORS)
        .map(([lbl, clr]) => `<span class="legend-item"><span class="legend-dot" style="background:${clr}"></span>${esc(lbl)}</span>`)
        .join('')}</div>`;
      return;
    }
    const rocLg = fmtDec(state.summary.stats.best_flood_roc_auc || 0.66, 2);
    const meta = {
      flood: { title: `Skor Kerentanan Banjir ML v2 (15% – 85%, ROC-AUC ${rocLg})`, grad: 'linear-gradient(90deg,#059669,#FDE047,#F97316,#DC2626)' },
      walkcov: { title: 'Cakupan Area Jalan Kaki 500 m Halte (0% – 100%)', grad: 'linear-gradient(90deg,#DC2626,#F97316,#FDE047,#059669)' },
      twi: { title: 'Topographic Wetness Index — D8 TWI (6,0 – 10,0 · makin tinggi makin basah)', grad: 'linear-gradient(90deg,#EFF6FF,#60A5FA,#2563EB,#4C1D95)' },
      elev: { title: 'Elevasi Rata-rata DEM 30m (0 m – 50 m dpl)', grad: 'linear-gradient(90deg,#1D4ED8,#38BDF8,#FDE68A,#15803D)' },
      deficit: { title: 'Defisit Transit ML (-6 hingga +10 halte unik)', grad: 'linear-gradient(90deg,#059669,#F8FAFC,#FBBF24,#DC2626)' },
      pop: { title: `Kepadatan Populasi (0 – ${fmtInt(popMax)} jiwa/sel)`, grad: 'linear-gradient(90deg,#EFF6FF,#60A5FA,#2563EB,#1E3A8A)' },
      vuln: { title: 'Indeks Kerentanan Mobilitas & Hujan (0 – 100)', grad: 'linear-gradient(90deg,#059669,#FBBF24,#EA580C,#DC2626)' },
    }[mode];

    leg.innerHTML = `
      <span>${esc(meta.title)}</span>
      <div style="display:flex;align-items:center;gap:10px;">
        <span class="mono" style="font-size:12px;color:var(--muted);">Rendah</span>
        <div class="legend-gradient" style="background:${meta.grad};"></div>
        <span class="mono" style="font-size:12px;color:var(--muted);">Tinggi</span>
      </div>
    `;
  }

  // --- TAB 3: SIMULATOR HALTE BARU ---
  function initSimulatorTab() {
    const sel = $('#sim-select');
    sel.innerHTML = state.summary.top15_sim
      .map(
        (r, i) =>
          `<option value="${i}">#${r.sim_rank} · ${esc(r.area_label ? r.area_label + ', ' : '')}${esc(r.kota)} — ${fmtInt(r.population)} jiwa · Defisit +${fmtDec(r.transit_deficit, 1)} halte · Skor Banjir ${fmtDec(r.flood_prob_pct, 1)}%</option>`
      )
      .join('');

    sel.addEventListener('change', () => {
      state.simIdx = Number(sel.value) || 0;
      updateSimulator();
    });
    $('#sim-stops').addEventListener('input', updateSimulator);
    $('#sim-green').addEventListener('input', updateSimulator);

    renderSimTable();
  }

  function ensureSimMap() {
    if (state.simMap) return;
    const r = state.summary.top15_sim[0];
    state.simMap = L.map('sim-map', { scrollWheelZoom: false, preferCanvas: true }).setView([r.lat, r.lon], 14);
    setMapTile(state.simMap, 'simTileLayer', defaultBasemapForTheme());
    state.simLayerGroup = L.layerGroup().addTo(state.simMap);
  }

  function percentileRank(col, val) {
    let count = 0;
    for (const r of state.h3List) {
      if (r[col] <= val) count++;
    }
    return count / state.h3List.length;
  }

  function updateSimulator() {
    const row = state.summary.top15_sim[state.simIdx];
    const addStops = Number($('#sim-stops').value);
    const addGreen = Number($('#sim-green').value);

    $('#sim-stops-val').textContent = `+${addStops} halte`;
    $('#sim-green-val').textContent = `+${fmtDec(addGreen, 1)}%`;

    const curStops = Number(row.transit_count);
    const newStops = curStops + addStops;
    const popCell = Number(row.population);
    const curLoad = popCell / (curStops + 1);
    const newLoad = popCell / (newStops + 1);
    const coverageGain = Math.min(1.0, 0.55 + 0.15 * addStops);
    const newlyServed = row.underserved_pop > 0 ? Math.round(row.underserved_pop * coverageGain) : Math.round(popCell * 0.25);

    const h3r = state.h3ById.get(row.h3_id)?.properties || row;
    const simDistTransit = Math.max(120, Number(h3r.dist_to_transit_m) / (1 + 0.75 * addStops));
    const simGreen = Math.min(100, Number(h3r.green_ratio) + addGreen);

    const pctTrNew = percentileRank('dist_to_transit_m', simDistTransit);
    const pctRail = percentileRank('dist_to_rail_m', Number(h3r.dist_to_rail_m));
    const pctPoi = percentileRank('poi_count', Number(h3r.poi_count));
    const pctNbrPoi = percentileRank('nbr_poi_avg', Number(h3r.nbr_poi_avg));
    const pctGrNew = percentileRank('green_ratio', simGreen);
    const pctNbrGr = percentileRank('nbr_green_avg', Number(h3r.nbr_green_avg));
    const pctWater = percentileRank('dist_to_water_m', Number(h3r.dist_to_water_m));

    const rawNew =
      0.35 * (0.65 * pctTrNew + 0.35 * pctRail) +
      0.2 * (0.6 * pctPoi + 0.4 * pctNbrPoi) +
      0.25 * (1 - (0.65 * pctGrNew + 0.35 * pctNbrGr)) +
      0.2 * (1 - pctWater);
    const newVuln = Math.round(Math.min(100, Math.max(0, rawNew * 100)) * 10) / 10;
    const deltaVuln = Math.round((newVuln - Number(row.vulnerability_index)) * 10) / 10;

    const tier = newVuln < 45 ? 'low' : newVuln < 65 ? 'warn' : 'high';
    const tierLabel = tier === 'low' ? 'Terlayani Baik' : tier === 'warn' ? 'Risiko Sedang' : 'Masih Prioritas Tinggi';

    $('#sim-status-card').innerHTML = `
      <div class="status-card ${tier}">
        <div class="status-label">Status Zona Pasca-Intervensi</div>
        <div class="status-val ${tier}">${tierLabel} (${fmtDec(newVuln, 1)} / 100)</div>
        <div class="status-hint">Turun ${fmtDec(Math.abs(deltaVuln), 1)} poin dari ${fmtDec(row.vulnerability_index, 1)} · Elevasi ${fmtDec(row.elev_mean_m, 1)} m dpl · Prob. Banjir ${fmtDec(row.flood_prob_pct, 1)}%</div>
      </div>
    `;

    $('#sim-kpis').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Estimasi Warga Terlayani Baru</div>
        <div class="kpi-val">+${fmtInt(newlyServed)}</div>
        <div class="kpi-delta good">dari ${fmtInt(popCell)} jiwa di zona</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Beban Penduduk / Halte</div>
        <div class="kpi-val">${fmtInt(newLoad)}</div>
        <div class="kpi-delta good">${fmtSign(newLoad - curLoad, 0)} vs kondisi awal</div>
      </div>
    `;

    // Highlight selected row in table
    $$('#sim-table tbody tr').forEach((tr, i) => tr.classList.toggle('selected', i === state.simIdx));

    if (state.simMap) {
      state.simLayerGroup.clearLayers();
      state.simMap.setView([row.lat, row.lon], 14);
      const feat = state.h3ById.get(row.h3_id);
      if (feat) {
        L.geoJSON(feat, {
          style: { fillColor: '#DC2626', color: '#991B1B', weight: 2, fillOpacity: 0.3 },
        }).addTo(state.simLayerGroup);
      }
      L.circle([row.lat, row.lon], {
        radius: 500,
        color: '#1B6B46',
        weight: 1.5,
        fillColor: '#10B981',
        fillOpacity: 0.16,
      })
        .bindTooltip('Radius jalan kaki ideal 500 m dari halte baru')
        .addTo(state.simLayerGroup);
      L.circleMarker([row.lat, row.lon], {
        radius: 8,
        color: '#FFFFFF',
        weight: 2,
        fillColor: '#1B6B46',
        fillOpacity: 1,
      })
        .bindTooltip(`Kandidat Halte Baru #${row.sim_rank} (${esc(row.kota)})`)
        .addTo(state.simLayerGroup);
    }
  }

  function renderSimTable() {
    const rows = state.summary.top15_sim;
    $('#sim-table').innerHTML = `
      <thead>
        <tr>
          <th class="num">#</th>
          <th>Kawasan / Kota</th>
          <th class="num">Penduduk</th>
          <th class="num">Halte</th>
          <th class="num">Defisit ML</th>
          <th class="num">Elevasi</th>
          <th class="num">Skor Banjir</th>
          <th class="num">Kerentanan</th>
        </tr>
      </thead>
      <tbody>
        ${rows
          .map(
            (r, i) => `
          <tr class="clickable ${i === 0 ? 'selected' : ''}" data-idx="${i}">
            <td class="num">${r.sim_rank}</td>
            <td><strong>${esc(r.area_label || r.kota)}</strong><span class="area-sub">${esc(r.kota)}</span></td>
            <td class="num">${fmtInt(r.population)}</td>
            <td class="num">${fmtInt(r.transit_count)}</td>
            <td class="num">+${fmtDec(r.transit_deficit, 1)}</td>
            <td class="num">${fmtDec(r.elev_mean_m, 1)} m</td>
            <td class="num">${fmtDec(r.flood_prob_pct, 1)}%</td>
            <td class="num">${fmtDec(r.vulnerability_index, 1)}</td>
          </tr>
        `
          )
          .join('')}
      </tbody>
    `;
    $$('#sim-table tbody tr').forEach((tr) => {
      tr.addEventListener('click', () => {
        state.simIdx = Number(tr.dataset.idx);
        $('#sim-select').value = String(state.simIdx);
        updateSimulator();
      });
    });
  }

  // --- TAB 4: MODEL ML & BENCHMARK ---
  function initMlTab() {
    const s = state.summary.stats;
    const fb = state.summary.flood_benchmark;
    const tb = state.summary.model_benchmark;

    $('#ml-flood-insight').innerHTML = `
      <strong>Klasifikasi Kerentanan Banjir DKI Jakarta — Pipeline v2.0 (${esc(fb.cv_strategy)}):</strong>
      Target <code>is_flood_prone</code> dari <strong>${fmtInt(s.total_flood_reports)}</strong> hari-heksagon banjir unik PetaBencana.id (2023–2026). Penambahan fitur hidrologis DEM 30m (D8 TWI, TPI, <code>low_lying_5m_pct</code>, <code>elev_std_m</code>, <code>water_area_pct</code>) menaikkan ROC-AUC dari <code>0,6162</code> menjadi <strong>${fmtDec(s.best_flood_roc_auc, 4)}</strong> (PR-AUC <strong>${fmtDec(s.best_flood_pr_auc || 0.653, 4)}</strong>, model terbaik: <strong>${esc(fb.best_model)}</strong>). Sisa error mencerminkan faktor non-topografis seperti drainase mikro, pompa air, dan <em>land subsidence</em>.
    `;

    $('#ml-flood-kpis').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Zona Risiko Banjir ≥60%</div><div class="kpi-val">${fmtInt(s.high_flood_cells_60pct)} sel</div></div>
      <div class="kpi-card"><div class="kpi-label">Titik Transit Berisiko</div><div class="kpi-val">${fmtInt(s.transit_stops_flood_risk)}</div></div>
      <div class="kpi-card"><div class="kpi-label">Penduduk Berisiko Tinggi</div><div class="kpi-val">${fmtInt(s.population_flood_risk)} jiwa</div></div>
    `;

    $('#ml-transit-insight').innerHTML = `
      <strong>Regresi Prediksi Defisit Transit — Halte Terdeduplikasi 30 m (${esc(tb.cv_strategy)}):</strong>
      Target <code>transit_count</code> setelah deduplikasi DBSCAN 30 m (<strong>${fmtInt(s.raw_transit_nodes || 4849)} → ${fmtInt(s.dedup_transit_stops || 3787)}</strong> halte unik). Model terbaik: <strong>${esc(tb.best_model)}</strong> — R² meningkat dari <code>0,2286</code> menjadi <strong>${fmtDec(s.best_ml_r2, 4)}</strong> dan RMSE turun dari <code>5,007</code> menjadi <strong>${fmtDec(s.best_ml_rmse || 3.748, 3)}</strong>.
    `;

    $('#tbl-flood-bench').innerHTML = `
      <thead><tr><th>Model Klasifikasi</th><th class="num">ROC-AUC</th><th class="num">PR-AUC</th><th class="num">F1 Score</th><th class="num">Accuracy</th></tr></thead>
      <tbody>${fb.models
        .map(
          (m) => `<tr><td><strong>${esc(m.model)}</strong></td><td class="num">${fmtDec(m.roc_auc, 4)}</td><td class="num">${fmtDec(m.pr_auc, 4)}</td><td class="num">${fmtDec(m.f1, 4)}</td><td class="num">${fmtDec(m.accuracy, 4)}</td></tr>`
        )
        .join('')}</tbody>
    `;

    $('#tbl-transit-bench').innerHTML = `
      <thead><tr><th>Model Regresi</th><th class="num">R²</th><th class="num">MAE</th><th class="num">RMSE</th></tr></thead>
      <tbody>${tb.models
        .map(
          (m) => `<tr><td><strong>${esc(m.model)}</strong></td><td class="num">${fmtDec(m.r2, 4)}</td><td class="num">${fmtDec(m.mae, 3)}</td><td class="num">${fmtDec(m.rmse, 3)}</td></tr>`
        )
        .join('')}</tbody>
    `;

    $$('.seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeMl = btn.dataset.ml;
        $$('.seg-btn').forEach((b) => b.classList.toggle('active', b.dataset.ml === state.activeMl));
        $('#ml-flood-view').hidden = state.activeMl !== 'flood';
        $('#ml-transit-view').hidden = state.activeMl !== 'transit';
        syncFilterBarVisibility();
        renderMlCharts();
      });
    });
  }

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      delete state.charts[key];
    }
  }

  function renderMlCharts() {
    const c = chartColors();
    const commonOpts = {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.muted }, grid: { color: c.grid } },
        y: { ticks: { color: c.muted }, grid: { color: c.grid } },
      },
    };

    if (state.activeMl === 'flood') {
      const fb = state.summary.flood_benchmark.models;
      destroyChart('floodBench');
      state.charts.floodBench = new Chart($('#chart-flood-bench'), {
        type: 'bar',
        data: {
          labels: fb.map((m) => m.model),
          datasets: [{ data: fb.map((m) => m.roc_auc), backgroundColor: fb.map((_, i) => (i === 0 ? c.accent : c.neutral)), borderRadius: 4 }],
        },
        options: {
          ...commonOpts,
          scales: {
            x: { ticks: { color: c.muted }, grid: { display: false } },
            y: { min: 0.4, max: 0.7, ticks: { color: c.muted }, grid: { color: c.grid } },
          },
        },
      });

      const ffi = [...state.summary.flood_feature_importance].sort((a, b) => b.importance - a.importance);
      destroyChart('floodFi');
      state.charts.floodFi = new Chart($('#chart-flood-fi'), {
        type: 'bar',
        data: {
          labels: ffi.map((r) => r.feature),
          datasets: [{ data: ffi.map((r) => r.importance), backgroundColor: c.purple, borderRadius: 4 }],
        },
        options: { ...commonOpts, indexAxis: 'y' },
      });
    } else {
      const tb = state.summary.model_benchmark.models;
      const minRmse = Math.floor((Math.min(...tb.map((m) => m.rmse)) - 0.3) * 10) / 10;
      const maxRmse = Math.ceil((Math.max(...tb.map((m) => m.rmse)) + 0.2) * 10) / 10;
      destroyChart('transitBench');
      state.charts.transitBench = new Chart($('#chart-transit-bench'), {
        type: 'bar',
        data: {
          labels: tb.map((m) => m.model),
          datasets: [{ data: tb.map((m) => m.rmse), backgroundColor: tb.map((_, i) => (i === 0 ? c.blue : c.neutral)), borderRadius: 4 }],
        },
        options: {
          ...commonOpts,
          scales: {
            x: { ticks: { color: c.muted }, grid: { display: false } },
            y: { min: Math.max(0, minRmse), max: maxRmse, ticks: { color: c.muted }, grid: { color: c.grid } },
          },
        },
      });

      const tfi = [...state.summary.feature_importance].sort((a, b) => b.importance - a.importance);
      destroyChart('transitFi');
      state.charts.transitFi = new Chart($('#chart-transit-fi'), {
        type: 'bar',
        data: {
          labels: tfi.map((r) => r.feature),
          datasets: [{ data: tfi.map((r) => r.importance), backgroundColor: c.blue, borderRadius: 4 }],
        },
        options: { ...commonOpts, indexAxis: 'y' },
      });

      const filtered = getFilteredH3();
      const maxVal = Math.max(20, ...filtered.map((r) => Math.max(r.predicted_ideal_transit, r.transit_count)));
      const datasets = state.allKota
        .filter((k) => state.selectedKota.has(k))
        .map((k) => ({
          label: k,
          data: filtered
            .filter((r) => r.kota === k)
            .map((r) => ({ x: r.predicted_ideal_transit, y: r.transit_count, h3: r.h3_id, pop: r.population, def: r.transit_deficit })),
          backgroundColor: KOTA_COLORS[k] || c.blue,
          pointRadius: 4,
          pointHoverRadius: 6,
        }));

      datasets.push({
        label: 'Ideal = Aktual',
        type: 'line',
        data: [{ x: 0, y: 0 }, { x: maxVal, y: maxVal }],
        borderColor: c.muted,
        borderDash: [5, 5],
        borderWidth: 1.5,
        pointRadius: 0,
      });

      destroyChart('transitScatter');
      state.charts.transitScatter = new Chart($('#chart-transit-scatter'), {
        type: 'scatter',
        data: { datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { labels: { color: c.text } },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const pt = ctx.raw;
                  if (!pt.h3) return ctx.dataset.label;
                  return `${ctx.dataset.label} (${pt.h3}): Ideal ${pt.x} · Aktual ${pt.y} · Defisit ${fmtSign(pt.def, 1)}`;
                },
              },
            },
          },
          scales: {
            x: { title: { display: true, text: 'Prediksi Halte Ideal (ML)', color: c.muted }, ticks: { color: c.muted }, grid: { color: c.grid } },
            y: { title: { display: true, text: 'Jumlah Halte Aktual', color: c.muted }, ticks: { color: c.muted }, grid: { color: c.grid } },
          },
        },
      });
    }
  }

  // --- TAB 5: GRAFIK & TOP 10 PRIORITAS ---
  function initChartTab() {
    const rows = state.summary.top10_priority;
    $('#tbl-top10').innerHTML = `
      <thead>
        <tr>
          <th class="num">#</th>
          <th>Kawasan / Kota</th>
          <th class="num">Penduduk</th>
          <th class="num">Elevasi</th>
          <th class="num">Skor Banjir</th>
          <th class="num">Jarak Halte</th>
          <th class="num">Defisit ML</th>
          <th class="num">Skor</th>
          <th>Rekomendasi Intervensi</th>
        </tr>
      </thead>
      <tbody>
        ${rows
          .map(
            (r) => `
          <tr class="clickable" data-h3="${esc(r.h3_id)}" title="Klik untuk melihat zona ini di Peta Interaktif DKI">
            <td class="num">${r.rank}</td>
            <td><strong>${esc(r.area_label || r.kota)}</strong><span class="area-sub">${esc(r.kota)}</span></td>
            <td class="num">${fmtInt(r.population)}</td>
            <td class="num">${fmtDec(r.elev_mean_m, 1)} m</td>
            <td class="num">${fmtDec(r.flood_prob_pct, 1)}%</td>
            <td class="num">${fmtInt(r.dist_to_transit_m)} m</td>
            <td class="num">+${fmtDec(r.transit_deficit, 1)}</td>
            <td class="num"><strong>${fmtDec(r.integrated_priority_score, 1)}</strong></td>
            <td>${esc(r.rekomendasi)}</td>
          </tr>
        `
          )
          .join('')}
      </tbody>
    `;

    $$('#tbl-top10 tbody tr').forEach((tr) => {
      tr.addEventListener('click', () => flyToHexagonOnMainMap(tr.dataset.h3, 'vuln'));
    });

    $('#btn-dl-top10').addEventListener('click', () => {
      const cols = Object.keys(rows[0]);
      const lines = [
        cols.join(','),
        ...rows.map((r) => cols.map((k) => `"${String(r[k] ?? '').replace(/"/g, '""')}"`).join(',')),
      ];
      const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'jakarta_top10_priority.csv';
      a.click();
      URL.revokeObjectURL(url);
    });
  }

  function renderKotaCharts() {
    const c = chartColors();
    const filtered = getFilteredH3();
    const kotas = state.allKota.filter((k) => state.selectedKota.has(k));

    const served = [];
    const underserved = [];
    const elevMin = [];
    const elevMean = [];

    kotas.forEach((k) => {
      const sub = filtered.filter((r) => r.kota === k);
      const tot = sub.reduce((s, r) => s + r.population, 0);
      const und = sub.reduce((s, r) => s + r.underserved_pop, 0);
      served.push(tot - und);
      underserved.push(und);
      const elevs = sub.map((r) => r.elev_mean_m);
      const mins = sub.map((r) => r.elev_min_m);
      elevMin.push(mins.length ? +Math.min(...mins).toFixed(1) : 0);
      elevMean.push(elevs.length ? +(elevs.reduce((a, b) => a + b, 0) / elevs.length).toFixed(1) : 0);
    });

    destroyChart('kotaPop');
    state.charts.kotaPop = new Chart($('#chart-kota-pop'), {
      type: 'bar',
      data: {
        labels: kotas.map((k) => k.replace('Jakarta ', 'Jak')),
        datasets: [
          { label: 'Dalam Radius 500m Halte', data: served, backgroundColor: c.blue, borderRadius: 3 },
          { label: 'Di Luar 500m (Underserved)', data: underserved, backgroundColor: c.accent, borderRadius: 3 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: c.text } } },
        scales: {
          x: { stacked: true, ticks: { color: c.muted }, grid: { display: false } },
          y: { stacked: true, ticks: { color: c.muted }, grid: { color: c.grid } },
        },
      },
    });

    destroyChart('kotaElev');
    state.charts.kotaElev = new Chart($('#chart-kota-elev'), {
      type: 'bar',
      data: {
        labels: kotas.map((k) => k.replace('Jakarta ', 'Jak')),
        datasets: [
          { label: 'Elevasi Minimum (m dpl)', data: elevMin, backgroundColor: c.blue, borderRadius: 4 },
          { label: 'Rata-rata Elevasi (m dpl)', data: elevMean, backgroundColor: c.green, borderRadius: 4 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: c.text } } },
        scales: {
          x: { ticks: { color: c.muted }, grid: { display: false } },
          y: { ticks: { color: c.muted }, grid: { color: c.grid } },
        },
      },
    });
  }

  // --- TAB 6: METODOLOGI ---
  function initMethodTab() {
    const s = state.summary.stats;
    const fb = state.summary.flood_benchmark;
    const tb = state.summary.model_benchmark;
    $('#method-stack').innerHTML = `
      <div class="stack-card">
        <div class="stack-cat">Geocoding &amp; Spatial Lookup</div>
        <div class="stack-name">OpenStreetMap Nominatim + H3</div>
        <div class="stack-desc">Mengubah alamat Jakarta menjadi koordinat lat/lon lalu mencocokkannya secara client-side (point-in-polygon) ke 875 sel H3 Res 8 dan 83 stasiun rel terdekat.</div>
      </div>
      <div class="stack-card">
        <div class="stack-cat">Halte Terdeduplikasi &amp; Cakupan Jalan Kaki</div>
        <div class="stack-name">DBSCAN 30 m + Poligon Fraksional 500 m</div>
        <div class="stack-desc">${fmtInt(s.raw_transit_nodes || 4849)} node OSM dideduplikasi menjadi ${fmtInt(s.dedup_transit_stops || 3787)} halte unik (-21,9%). Cakupan jalan kaki 500 m (radius ekuivalen 385 m pada faktor belok 1,3×) dihitung fraksional per poligon H3: ${fmtDec(s.underserved_pct, 1)}% (${fmtInt(s.underserved_population_500m)} jiwa) di luar jangkauan.</div>
      </div>
      <div class="stack-card">
        <div class="stack-cat">Topografi Hidrologis &amp; Riwayat Banjir</div>
        <div class="stack-name">Copernicus DEM 30m (D8 TWI/TPI) + PetaBencana</div>
        <div class="stack-desc">16 fitur fisik-hidrologis murni (D8 Flow Accumulation, Topographic Wetness Index, TPI, proporsi dataran &lt;5 m, luas badan air, elevasi relatif tetangga) + ${fmtInt(s.total_flood_reports)} hari-heksagon banjir unik.</div>
      </div>
      <div class="stack-card">
        <div class="stack-cat">Dual Spatial ML v2.0 &amp; Validasi</div>
        <div class="stack-name">${esc(fb.best_model)} &amp; ${esc(tb.best_model)}</div>
        <div class="stack-desc">5-Fold Spatial Block CV: klasifikasi banjir ROC-AUC ${fmtDec(s.best_flood_roc_auc, 4)} (naik dari 0,6162); regresi defisit transit R² ${fmtDec(s.best_ml_r2, 4)} &amp; RMSE ${fmtDec(s.best_ml_rmse || 3.748, 3)} (turun dari 5,007).</div>
      </div>
    `;
    $('#btn-dl-pdf').href = CFG.pdfUrl;
  }

  // --- Bootstrap ---
  async function boot() {
    initTheme();
    initTabs();
    $('#back-link').href = CFG.backUrl;
    if ($('#jabo-link') && CFG.jaboUrl) $('#jabo-link').href = CFG.jaboUrl;

    const v = encodeURIComponent(CFG.version || '1.0.0');
    try {
      const [summary, h3, rail] = await Promise.all([
        fetch(`${CFG.dataBase}summary.json?v=${v}`).then((r) => r.json()),
        fetch(`${CFG.dataBase}jakarta_h3_results.geojson?v=${v}`).then((r) => r.json()),
        fetch(`${CFG.dataBase}transit_stations.geojson?v=${v}`).then((r) => r.json()),
      ]);

      state.summary = summary;
      state.h3 = h3;
      state.rail = rail;
      state.h3List = h3.features.map((f) => f.properties);
      h3.features.forEach((f) => state.h3ById.set(f.properties.h3_id, f));

      const kotaOrder = ['Jakarta Pusat', 'Jakarta Utara', 'Jakarta Barat', 'Jakarta Selatan', 'Jakarta Timur'];
      const present = new Set(state.h3List.map((r) => r.kota));
      state.allKota = kotaOrder.filter((k) => present.has(k));
      state.selectedKota = new Set(state.allKota);

      // Hero stats & dynamic 3 Temuan Utama
      const s = summary.stats;
      $('#hs-pop').textContent = `${fmtDec(s.total_population / 1e6, 2)} jt`;
      $('#hs-under').textContent = `${fmtDec(s.underserved_pct, 1)}%`;
      $('#hs-flood').textContent = `${fmtInt(s.high_flood_cells_60pct)} / ${fmtInt(s.total_hexagons)}`;

      const jbCnt = s.top10_jakbar_count ?? summary.top10_priority.filter((r) => r.kota === 'Jakarta Barat').length;
      $('#f-title-1').textContent = `${jbCnt} dari 10 zona prioritas teratas berada di Jakarta Barat`;
      $('#f-title-2').textContent = `${fmtDec(s.underserved_population_500m / 1e6, 2)} juta warga (${fmtDec(s.underserved_pct, 1)}%) di luar 500 m jalan kaki halte`;
      $('#f-title-3').textContent = `${fmtInt(s.transit_stops_flood_risk)} halte unik & ${fmtDec(s.population_flood_risk / 1e6, 2)} juta jiwa di zona skor banjir ≥60%`;

      $('#loading-banner').hidden = true;
      $('#panel-addr').hidden = false;

      initKotaFilter();
      initAddressTab();
      initMapTabControls();
      initSimulatorTab();
      initMlTab();
      initChartTab();
      initMethodTab();

      // Apply URL deep-link params (?tab=..., ?layer=..., ?q=...)
      const sp = new URLSearchParams(window.location.search);
      const qParam = sp.get('q');
      const layerParam = sp.get('layer');
      const tabParam = sp.get('tab');
      if (layerParam && ['flood', 'walkcov', 'twi', 'elev', 'cluster', 'deficit', 'pop', 'vuln'].includes(layerParam)) {
        $('#map-layer').value = layerParam;
      }
      if (tabParam && ['addr', 'map', 'sim', 'ml', 'chart', 'method'].includes(tabParam)) {
        activateTab(tabParam, true);
      } else {
        syncFilterBarVisibility();
      }
      if (qParam && (!tabParam || tabParam === 'addr')) {
        $('#addr-input').value = qParam;
        searchAddress(qParam);
      }

      if (state.addrMap) setTimeout(() => state.addrMap.invalidateSize(), 80);
    } catch (err) {
      $('#loading-banner').innerHTML = `<div class="banner error">Gagal memuat data spasial: ${esc(err.message)}</div>`;
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
