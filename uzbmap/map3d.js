/* ---------- 3D xarita: MapLibre GL — relyef (tog'lar), 3D binolar, sun'iy yo'ldosh rasmlari. Kalitsiz manbalar. ---------- */
(function () {
  const U = window.UZ, $ = U.$, LS = U.LS, toast = U.toast, svg = U.svg, FILEPATH = U.FILEPATH, openSite = U.openSite;
  const ML_JS = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js';
  const ML_CSS = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css';
  const ESRI_SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  const ESRI_REF = 'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';
  const ESRI_STREET = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}';
  const DEM = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
  const VEC = 'https://tiles.openfreemap.org/planet';
  const W = {
    uz: ['Sun\'iy yo\'ldosh', 'Xarita', '2D', 'Aylantirish', '3D yuklanmoqda…', '3D ochilmadi — internetni tekshiring'],
    ru: ['Спутник', 'Карта', '2D', 'Вращать', 'Загрузка 3D…', '3D не открылся — проверьте интернет'],
    en: ['Satellite', 'Map', '2D', 'Rotate', 'Loading 3D…', '3D failed — check your connection'],
  };
  const w = i => (W[U.S.lang] || W.en)[i];
  let m3, mode = LS.get('m3mode', 'sat'), spin = 0, loading;

  function load() {
    if (window.maplibregl) return Promise.resolve();
    if (loading) return loading;
    const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = ML_CSS; document.head.appendChild(css);
    return loading = new Promise((res, rej) => { const s = document.createElement('script'); s.src = ML_JS; s.onload = res; s.onerror = () => { loading = null; rej(); }; document.head.appendChild(s); });
  }

  function style() {
    return {
      version: 8,
      glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
      sources: {
        sat: { type: 'raster', tiles: [ESRI_SAT], tileSize: 256, maxzoom: 18 },
        ref: { type: 'raster', tiles: [ESRI_REF], tileSize: 256, maxzoom: 19 },
        street: { type: 'raster', tiles: [ESRI_STREET], tileSize: 256, maxzoom: 19 },
        dem: { type: 'raster-dem', tiles: [DEM], tileSize: 256, encoding: 'terrarium', maxzoom: 15 },
        omt: { type: 'vector', url: VEC },
      },
      layers: [
        { id: 'sat', type: 'raster', source: 'sat', layout: { visibility: mode === 'sat' ? 'visible' : 'none' } },
        { id: 'street', type: 'raster', source: 'street', layout: { visibility: mode === 'sat' ? 'none' : 'visible' } },
        { id: 'shade', type: 'hillshade', source: 'dem', paint: { 'hillshade-exaggeration': .35, 'hillshade-shadow-color': '#3b2f22' } },
        { id: 'ref', type: 'raster', source: 'ref', layout: { visibility: mode === 'sat' ? 'visible' : 'none' } },
        { id: 'b3d', type: 'fill-extrusion', source: 'omt', 'source-layer': 'building', minzoom: 14,
          paint: {
            'fill-extrusion-color': ['interpolate', ['linear'], ['coalesce', ['get', 'render_height'], 6], 0, '#efe3cf', 20, '#e2c9a3', 60, '#c99c6a'],
            'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 14, 0, 15, ['coalesce', ['get', 'render_height'], 6]],
            'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
            'fill-extrusion-opacity': .88,
          } },
      ],
      terrain: { source: 'dem', exaggeration: 1.4 },
      sky: { 'sky-color': '#9cc9e6', 'horizon-color': '#f3e6cf', 'fog-color': '#f3e6cf', 'sky-horizon-blend': .6, 'horizon-fog-blend': .5, 'fog-ground-blend': .3 },
    };
  }

  function ui() {
    const box = $('#m3ui');
    box.innerHTML = `<button data-m3="mode">${mode === 'sat' ? '🗺️ ' + w(1) : '🛰️ ' + w(0)}</button>
      <button data-m3="spin" class="${spin ? 'on' : ''}">⟳ ${w(3)}</button><button data-m3="exit"><b>${w(2)}</b></button>`;
  }

  function setMode(k) {
    mode = k; LS.set('m3mode', k);
    const v = (id, on) => m3.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
    v('sat', k === 'sat'); v('ref', k === 'sat'); v('street', k !== 'sat'); ui();
  }

  function addSites() {
    U.D.sites.forEach(s => {
      const el = document.createElement('div'); el.className = 'sitepin';
      el.innerHTML = '<img alt=""><span>' + svg('landmark') + '</span>';
      if (s.img) { const im = el.querySelector('img'); im.onload = () => el.classList.add('ph'); im.src = FILEPATH(s.img, 120); }
      el.onclick = e => { e.stopPropagation(); exit(); openSite(s); };
      new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([s.c[1], s.c[0]]).addTo(m3);
    });
    if (U.S.me) {
      const me = document.createElement('div'); me.className = 'me3d';
      new maplibregl.Marker({ element: me }).setLngLat([U.S.me.lon, U.S.me.lat]).addTo(m3);
    }
  }

  function addRoute() {
    const r = U.S.lastRoute; if (!r || !r.geometry) return;
    m3.addSource('route', { type: 'geojson', data: { type: 'Feature', geometry: r.geometry } });
    m3.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#1f6f66', 'line-width': 7 } });
  }

  function rotate() {
    if (!spin || !m3) return;
    m3.easeTo({ bearing: m3.getBearing() + 30, duration: 4000, easing: x => x });
  }

  async function enter() {
    toast('🏔️ ' + w(4));
    try { await load(); } catch { toast(w(5)); return; }
    document.body.classList.add('is3d');
    const c = U.map.getCenter(), z = Math.min(17, Math.max(U.map.getZoom() - 1, 14.5));
    if (!m3) {
      m3 = new maplibregl.Map({ container: 'map3d', style: style(), center: [c.lng, c.lat], zoom: z, pitch: 62, bearing: -20, maxPitch: 80, maxZoom: 18.5, attributionControl: false });
      m3.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');
      m3.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: '© Esri · © OpenStreetMap · OpenFreeMap · Mapzen terrain' }), 'bottom-left');
      m3.on('load', () => { addSites(); addRoute(); });
      m3.on('moveend', () => { if (spin) rotate(); });
      m3.on('error', e => console.warn('3D', e && e.error && e.error.message));
      $('#m3ui').onclick = e => {
        const b = e.target.closest('[data-m3]'); if (!b) return;
        if (b.dataset.m3 === 'mode') setMode(mode === 'sat' ? 'street' : 'sat');
        if (b.dataset.m3 === 'spin') { spin = !spin; ui(); rotate(); }
        if (b.dataset.m3 === 'exit') exit();
      };
    } else {
      m3.resize(); m3.jumpTo({ center: [c.lng, c.lat], zoom: z });
      if (m3.getSource('route')) { m3.removeLayer('route'); m3.removeSource('route'); }
      if (m3.isStyleLoaded()) addRoute();
      m3.easeTo({ pitch: 62, duration: 900 });
    }
    ui();
  }

  function exit() {
    spin = false;
    if (m3) { const c = m3.getCenter(); U.map.setView([c.lat, c.lng], Math.round(m3.getZoom() + 1)); }
    document.body.classList.remove('is3d');
    setTimeout(() => U.map.invalidateSize(), 50);
  }

  window.Map3D = { enter, exit, active: () => document.body.classList.contains('is3d') };
})();
