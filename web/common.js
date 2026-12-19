// Shared by index.html, map.html and drive.html.
// Pages are opened straight from disk (double-click), so data comes from <script> files, not fetch().

window.BW = (function () {
  const list = () => window.BENDWISE_CORRIDORS || [];

  function param(name) { return new URLSearchParams(location.search).get(name); }

  // Load web/data/<corridor>.js, then call cb(data, name).
  function loadCorridor(cb) {
    const items = list();
    const name = param('c') || (items[0] && items[0].name);
    if (!name) return noData();
    const s = document.createElement('script');
    s.src = 'data/' + name + '.js';
    s.onload = () => (window.BENDWISE_DATA && window.BENDWISE_DATA[name]) ? cb(window.BENDWISE_DATA[name], name) : noData();
    s.onerror = noData;
    document.head.appendChild(s);
  }

  function noData() {
    document.body.innerHTML = '<div style="font-family:Segoe UI,sans-serif;padding:40px;max-width:560px">' +
      '<h2>No results yet</h2><p>Run <b>python run.py</b> (or <b>python run.py --all</b>) in the project folder, ' +
      'then open this page again.</p></div>';
  }

  // Fill a <select> with the corridors; switching keeps the current page.
  function corridorPicker(sel, current, extra) {
    list().forEach(c => {
      const o = document.createElement('option');
      o.value = c.name;
      o.textContent = c.label + (c.synthetic ? '' : ` (${c.counts.red} red)`);
      sel.appendChild(o);
    });
    sel.value = current;
    sel.onchange = () => { location.search = '?c=' + sel.value + (extra || ''); };
  }

  // Esri basemaps work from pages opened as files (OpenStreetMap and CARTO tiles refuse them).
  const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
  const ATTR = 'Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors';
  const BASE = {
    street: () => L.tileLayer(ESRI + 'World_Street_Map/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: ATTR }),
    satellite: () => L.tileLayer(ESRI + 'World_Imagery/MapServer/tile/{z}/{y}/{x}',
      { maxZoom: 19, attribution: 'Imagery &copy; Esri, Maxar, Earthstar Geographics' }),
    dark: () => L.tileLayer(ESRI + 'Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
      { maxZoom: 19, maxNativeZoom: 16, attribution: ATTR }),
  };

  // A base-layer switcher: returns a function that cycles through the given styles.
  function baseLayers(map, styles) {
    let i = 0, layer = BASE[styles[0]]().addTo(map);
    return function next() {
      map.removeLayer(layer);
      i = (i + 1) % styles.length;
      layer = BASE[styles[i]]().addTo(map);
      layer.bringToBack();
      return styles[(i + 1) % styles.length];  // name of the style the button will switch to next
    };
  }

  return { param, loadCorridor, corridorPicker, baseLayers, list };
})();
