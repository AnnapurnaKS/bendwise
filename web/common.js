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
    s.src = 'data/' + name + '.js?v=' + (window.BENDWISE_BUILD || '');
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

// Spoken warnings. Messages play one after another (never on top of each other), and the chosen voice is remembered.
window.BWVoice = (function () {
  const synth = window.speechSynthesis;
  let voice = null, on = true;
  const KEY = 'bw_voice';
  const english = () => (synth ? synth.getVoices() : []).filter(v => /^en/i.test(v.lang));

  function load() {
    let saved = null;
    try { saved = localStorage.getItem(KEY); } catch (e) {}
    const vs = english();
    voice = vs.find(v => v.name === saved) || vs.find(v => /en[-_]IN/i.test(v.lang)) || null;
  }
  if (synth) { load(); synth.addEventListener && synth.addEventListener('voiceschanged', load); }

  // say(text, {urgent}): normal messages queue behind what is playing (the browser plays them in order);
  // urgent ones are skipped if something is already playing (the banner still shows), so nothing overlaps.
  function say(text, opts) {
    opts = opts || {};
    if (!on || !synth) return false;
    if (opts.urgent && (synth.speaking || synth.pending)) return false;
    const u = new SpeechSynthesisUtterance(text);
    if (voice) { u.voice = voice; u.lang = voice.lang; } else u.lang = 'en-IN';
    u.rate = 1.0;
    synth.speak(u);
    return true;
  }
  function busy() { return !!(synth && (synth.speaking || synth.pending)); }
  function setOn(v) { on = v; if (!v && synth) synth.cancel(); }
  function stop() { if (synth) synth.cancel(); }

  // Fill a <select> with the English voices on this device.
  function picker(sel) {
    const fill = () => {
      const vs = english();
      sel.innerHTML = '';
      const d = document.createElement('option'); d.value = ''; d.textContent = 'Default voice'; sel.appendChild(d);
      vs.forEach(v => { const o = document.createElement('option'); o.value = v.name;
        o.textContent = `${v.name} (${v.lang})`; sel.appendChild(o); });
      sel.value = voice ? voice.name : '';
    };
    fill();
    if (synth && synth.addEventListener) synth.addEventListener('voiceschanged', fill);
    sel.onchange = () => {
      voice = english().find(v => v.name === sel.value) || null;
      try { localStorage.setItem(KEY, sel.value); } catch (e) {}
      stop(); say('Sharp left bend in 200 metres. Slow to 25.');
    };
  }
  return { say, busy, setOn, stop, picker };
})();
