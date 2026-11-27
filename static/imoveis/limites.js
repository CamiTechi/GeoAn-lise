(function () {
  'use strict';
  const raiz = document.getElementById('limites');
  if (!raiz) return;
  const $ = (id) => document.getElementById(id);
  const campoGeo = $('id_geometria');
  const campoArea = $('id_area_ha');
  const info = $('info-desenho');

  // ---------- abas
  function abrir(nome) {
    raiz.querySelectorAll('.abas button').forEach(b => b.classList.toggle('ativa', b.dataset.aba === nome));
    raiz.querySelectorAll('.painel').forEach(p => { p.hidden = p.dataset.painel !== nome; });
    if (nome === 'desenhar') setTimeout(() => map.invalidateSize(), 50);
  }
  raiz.querySelectorAll('.abas button').forEach(b => b.addEventListener('click', () => abrir(b.dataset.aba)));

  // ---------- mapa
  const map = L.map('mapa-limites').setView([-14.5, -55], 4);
  const satelite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: 'Imagens: Esri, Maxar, Earthstar Geographics' }).addTo(map);
  const ruas = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' });
  L.control.layers({ 'Satélite': satelite, 'Mapa de ruas': ruas }, null, { position: 'bottomright' }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);

  let pontos = [];                       // [lat, lon]
  const contorno = L.polygon([], { color: '#000', weight: 3, fillColor: '#ffd400', fillOpacity: 0.3 }).addTo(map);
  const marcas = L.layerGroup().addTo(map);
  let areaAutomatica = !campoArea.value;  // só preenche a área sozinho se estava vazia ou foi preenchida por aqui

  function areaHa(pts) {                 // aproximação plana, igual à do servidor
    if (pts.length < 3) return 0;
    const lat0 = pts.reduce((s, p) => s + p[0], 0) / pts.length;
    const mLat = 111320, mLon = 111320 * Math.cos(lat0 * Math.PI / 180);
    let soma = 0;
    pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; soma += (p[1] * mLon) * (q[0] * mLat) - (q[1] * mLon) * (p[0] * mLat); });
    return Math.abs(soma) / 2 / 10000;
  }

  function atualizar() {
    contorno.setLatLngs(pontos);
    marcas.clearLayers();
    pontos.forEach((p, i) => L.circleMarker(p, { radius: 5, color: '#000', weight: 2, fillColor: i === 0 ? '#e03131' : '#fff', fillOpacity: 1 }).addTo(marcas));
    if (pontos.length >= 3) {
      const anel = pontos.map(p => [Number(p[1].toFixed(7)), Number(p[0].toFixed(7))]);
      anel.push(anel[0]);
      campoGeo.value = JSON.stringify({ type: 'Polygon', coordinates: [anel] });
      const ha = areaHa(pontos);
      info.textContent = 'Desenho com ' + pontos.length + ' pontos · área aproximada: ' + ha.toFixed(2).replace('.', ',') + ' ha.';
      if (areaAutomatica) { campoArea.value = ha.toFixed(4); }
    } else {
      info.textContent = pontos.length ? 'Marque pelo menos 3 pontos.' : '';
      if (pontos.length === 0 && campoGeo.dataset.desenhado) { campoGeo.value = ''; }
    }
    if (pontos.length) campoGeo.dataset.desenhado = '1';
  }
  campoArea.addEventListener('input', () => { areaAutomatica = false; });
  map.on('click', e => { pontos.push([e.latlng.lat, e.latlng.lng]); atualizar(); });
  $('desfazer').addEventListener('click', () => { pontos.pop(); atualizar(); });
  $('limpar').addEventListener('click', () => { pontos = []; campoGeo.value = ''; atualizar(); });

  // ---------- desenho já existente (edição)
  try {
    const g = campoGeo.value.trim() ? JSON.parse(campoGeo.value) : null;
    const geo = g && (g.type === 'Feature' ? g.geometry : g);
    if (geo && geo.type === 'Polygon') {
      pontos = geo.coordinates[0].slice(0, -1).map(c => [c[1], c[0]]);
      atualizar(); campoGeo.dataset.desenhado = '1';
      map.fitBounds(contorno.getBounds().pad(0.4));
    } else if (geo) {   // MultiPolygon etc.: só mostra
      const ver = L.geoJSON(geo, { style: { color: '#000', weight: 3, fillColor: '#ffd400', fillOpacity: 0.3 } }).addTo(map);
      map.fitBounds(ver.getBounds().pad(0.4));
      info.textContent = 'Este imóvel tem limites com mais de uma parte. Para redesenhar, clique em "Limpar" e marque os pontos.';
    }
  } catch (e) { /* GeoJSON inválido: o campo avançado mostra o erro */ }

  // ---------- ir para uma coordenada (aceita decimal, graus-minutos-segundos e UTM)
  async function ir() {
    const q = $('ir-texto').value.trim();
    if (!q) return;
    const sistema = document.getElementById('id_sistema') ? document.getElementById('id_sistema').value : '';
    try {
      const r = await fetch(window.LIMITES_URL_IR + '?q=' + encodeURIComponent(q) + '&sistema=' + encodeURIComponent(sistema), { credentials: 'same-origin' });
      const d = await r.json();
      if (!r.ok) throw new Error(d.erro || 'Coordenada inválida.');
      map.setView([d.lat, d.lon], 16);
      L.marker([d.lat, d.lon]).addTo(map);
      info.textContent = 'Mapa centralizado em ' + d.lat.toFixed(6) + ', ' + d.lon.toFixed(6) + '. Agora clique para marcar o contorno.';
    } catch (e) { info.textContent = e.message; }
  }
  $('ir-botao').addEventListener('click', ir);
  $('ir-texto').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); ir(); } });

  abrir(raiz.dataset.abaInicial || 'desenhar');
})();
