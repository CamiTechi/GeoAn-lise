(function () {
  'use strict';
  const el = document.getElementById('mapa-dossie');
  if (!el) return;
  const info = document.getElementById('feicao-info');
  const map = L.map(el);
  const satelite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: 'Imagens: Esri, Maxar, Earthstar Geographics' }).addTo(map);
  const ruas = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' });
  const sobrepos = {};   // camadas das bases, para o controle de ligar/desligar
  L.control.scale({ imperial: false }).addTo(map);

  function mostrar(titulo, nomeBase, props) {   // textContent: os atributos vêm de arquivos importados
    info.replaceChildren();
    const h = document.createElement('h3'); h.textContent = titulo + ' (' + nomeBase + ')'; info.appendChild(h);
    const dl = document.createElement('dl'); dl.className = 'dados';
    Object.entries(props).filter(([k]) => k.charAt(0) !== '_').forEach(([k, v]) => {
      const dt = document.createElement('dt'); dt.textContent = k; const dd = document.createElement('dd'); dd.textContent = v === null || v === '' ? '-' : String(v);
      dl.appendChild(dt); dl.appendChild(dd); });
    info.appendChild(dl);
  }

  fetch(el.dataset.url, { credentials: 'same-origin' }).then(r => r.json()).then(dados => {
    dados.camadas.forEach(c => {
      if (c.erro) return;
      const camada = L.geoJSON({ type: 'FeatureCollection', features: c.features }, {
        style: f => ({ color: c.cor, weight: f.properties._sobrepoe ? 3 : 1.5, fillColor: c.cor, fillOpacity: f.properties._sobrepoe ? 0.4 : 0.15 }),
        onEachFeature: (f, layer) => {
          if (f.properties.nome) layer.bindTooltip(f.properties.nome, { sticky: true });
          layer.on('click', e => { L.DomEvent.stopPropagation(e); mostrar(f.properties.nome || 'Feição', c.nome, f.properties); });
        } }).addTo(map);
      sobrepos[c.nome] = camada;
    });
    const imovel = L.geoJSON(dados.imovel, { style: { color: '#000', weight: 3, fillColor: '#ffd400', fillOpacity: 0.25 },
      onEachFeature: (f, layer) => layer.on('click', e => { L.DomEvent.stopPropagation(e); mostrar(f.properties.nome, 'imóvel cadastrado', f.properties); }) }).addTo(map);
    map.fitBounds(imovel.getBounds().pad(0.5));
    L.control.layers({ 'Satélite': satelite, 'Mapa de ruas': ruas }, Object.assign({ 'Imóvel': imovel }, sobrepos), { collapsed: false }).addTo(map);
  }).catch(() => { info.textContent = 'Não foi possível carregar o mapa.'; });
})();
