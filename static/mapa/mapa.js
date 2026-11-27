(function () {
  'use strict';
  const cfg = JSON.parse(document.getElementById('mapa-config').textContent);
  const BASE = window.MAPA_BASE;                       // ex.: /mapa/
  const $ = (id) => document.getElementById(id);
  const statusEl = $('status');

  // ---------- utilitários (sempre textContent: os atributos vêm de arquivos importados)
  function el(tag, props, ...filhos) {
    const e = document.createElement(tag);
    Object.entries(props || {}).forEach(([k, v]) => {
      if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else e.setAttribute(k, v);
    });
    filhos.forEach((f) => f && e.appendChild(f));
    return e;
  }
  function dl(pares) {
    const d = el('dl', { class: 'dados' });
    pares.forEach(([k, v]) => { d.appendChild(el('dt', { text: k })); d.appendChild(el('dd', { text: v === null || v === undefined || v === '' ? '-' : String(v) })); });
    return d;
  }
  function botao(texto, href, secundario) {
    return el('a', { class: 'btn mini' + (secundario ? ' sec' : ''), href: href, text: texto });
  }
  async function pegarJSON(url) {
    const r = await fetch(url, { credentials: 'same-origin' });
    let dados = {};
    try { dados = await r.json(); } catch (e) { /* resposta sem JSON */ }
    if (!r.ok) throw new Error(dados.erro || ('Falha ao carregar (' + r.status + ').'));
    return dados;
  }
  function aviso(msg) { statusEl.textContent = msg || ''; }

  // ---------- mapa base
  const map = L.map('mapa').setView([-15.6, -56.1], 5);
  const satelite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    { maxZoom: 19, attribution: 'Imagens: Esri, Maxar, Earthstar Geographics' });
  const ruas = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' });
  satelite.addTo(map);
  L.control.layers({ 'Satélite': satelite, 'Mapa de ruas': ruas }, null, { position: 'bottomright' }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);

  let selecionado = null;   // { layer, estiloOriginal }
  function destacar(layer) {
    if (selecionado) selecionado.layer.setStyle(selecionado.estilo);
    selecionado = { layer: layer, estilo: Object.assign({}, layer.options) };
    layer.setStyle({ weight: 4, fillOpacity: 0.35 });
  }

  // ---------- painel de informações
  const info = $('info');
  function limparInfo(...filhos) { info.replaceChildren(...filhos.filter(Boolean)); }

  async function mostrarImovel(id, layer) {
    if (layer) destacar(layer);
    limparInfo(el('p', { class: 'vazio', text: 'Carregando dados do imóvel...' }));
    let r;
    try { r = await pegarJSON(BASE + 'imovel/' + id + '/resumo/'); }
    catch (e) { limparInfo(el('p', { class: 'erro', text: e.message })); return; }
    const bases = r.bases.map((b) => {
      const caixa = el('div', { class: 'base' },
        el('strong', { text: b.fonte }),
        el('span', { class: 'etiqueta ' + b.situacao, text: b.situacao_label }),
        el('pre', { class: 'detalhe', text: b.detalhe || '' }));
      const chk = document.querySelector('input[data-fonte="' + b.fonte_id + '"]');
      if (chk && !chk.checked) {
        const ver = el('a', { href: '#', class: 'btn mini sec', text: 'Mostrar camada' });
        ver.addEventListener('click', (ev) => { ev.preventDefault(); chk.checked = true; chk.dispatchEvent(new Event('change')); });
        caixa.appendChild(ver);
      }
      return caixa;
    });
    limparInfo(
      el('h1', { text: r.nome }),
      el('p', { class: 'ajuda', text: 'Imóvel cadastrado' }),
      dl([['Cliente', r.cliente], ['Matrícula', r.matricula], ['Município', r.municipio + '/' + r.uf],
          ['Área', r.area_ha + ' ha'], ['CAR', r.car], ['SIGEF', r.sigef]]),
      el('div', { class: 'botoes' },
        botao('PDF da propriedade', BASE + 'imovel/' + id + '/pdf/'),
        botao('Shapefile (.zip)', BASE + 'imovel/' + id + '/shapefile/', true),
        botao('Ficha completa', '/consulta/imovel/' + id + '/', true), botao('Nova análise', '/imoveis/' + id + '/analisar/', true)),
      el('h2', { text: 'Situação em cada base' }),
      ...(bases.length ? bases : [el('p', { class: 'vazio', text: 'Nenhuma base ativa.' })]));
  }

  function mostrarFeicao(fonte, props, layer) {
    destacar(layer);
    const id = props._id;
    const pares = Object.entries(props).filter(([k]) => k.charAt(0) !== '_');
    limparInfo(
      el('h1', { text: props.nome || props.name || 'Feição' }),
      el('p', { class: 'ajuda', text: fonte.nome + ' - ' + fonte.orgao }),
      dl(pares.length ? pares : [['Atributos', 'sem atributos']]),
      el('div', { class: 'botoes' },
        botao('PDF da feição', BASE + 'fonte/' + fonte.id + '/feicao/' + id + '/pdf/'),
        botao('Shapefile (.zip)', BASE + 'fonte/' + fonte.id + '/feicao/' + id + '/shapefile/', true)));
  }

  // ---------- camada dos imóveis cadastrados
  const imoveisPorId = {};
  let camadaImoveis = null;
  const seletor = $('seletor-imovel');

  async function carregarImoveis() {
    try {
      const dados = await pegarJSON(BASE + 'api/imoveis/');
      camadaImoveis = L.geoJSON(dados, {
        style: { color: '#ffd400', weight: 3, fillColor: '#ffd400', fillOpacity: 0.15 },
        onEachFeature: (f, layer) => {
          imoveisPorId[f.properties.id] = layer;
          layer.bindTooltip(f.properties.nome, { sticky: true });
          layer.on('click', (e) => { L.DomEvent.stopPropagation(e); mostrarImovel(f.properties.id, layer); });
        },
      }).addTo(map);
      seletor.replaceChildren(el('option', { value: '', text: dados.features.length ? 'Selecione para localizar...' : 'Nenhum imóvel com limites cadastrados' }));
      dados.features.forEach((f) => seletor.appendChild(el('option', { value: f.properties.id, text: f.properties.nome + ' (mat. ' + f.properties.matricula + ')' })));
      if (dados.features.length) map.fitBounds(camadaImoveis.getBounds().pad(0.4));
      if (cfg.imovelInicial && imoveisPorId[cfg.imovelInicial]) irParaImovel(cfg.imovelInicial);
    } catch (e) { aviso('Imóveis: ' + e.message); }
  }
  function irParaImovel(id) {
    const layer = imoveisPorId[id];
    if (!layer) return;
    map.fitBounds(layer.getBounds().pad(0.6));
    seletor.value = String(id);
    mostrarImovel(id, layer);
  }
  seletor.addEventListener('change', () => seletor.value && irParaImovel(seletor.value));
  $('chk-imoveis').addEventListener('change', (e) => {
    if (!camadaImoveis) return;
    if (e.target.checked) { camadaImoveis.addTo(map); camadaImoveis.bringToFront(); } else { map.removeLayer(camadaImoveis); }
  });

  // ---------- camadas das fontes (CAR, SIGEF, SEMA, cartório, ANM...)
  const camadas = {};
  async function ligar(fonte, ligado) {
    if (!ligado) { if (camadas[fonte.id]) map.removeLayer(camadas[fonte.id]); return; }
    if (!camadas[fonte.id]) {
      aviso('Carregando ' + fonte.nome + '...');
      try {
        const dados = await pegarJSON(BASE + 'api/fonte/' + fonte.id + '/');
        camadas[fonte.id] = L.geoJSON(dados, {
          style: { color: fonte.cor, weight: 2, fillColor: fonte.cor, fillOpacity: 0.25 },
          onEachFeature: (f, layer) => {
            const nome = f.properties.nome || f.properties.name;
            if (nome) layer.bindTooltip(nome, { sticky: true });
            layer.on('click', (e) => { L.DomEvent.stopPropagation(e); mostrarFeicao(fonte, f.properties, layer); });
          },
        });
        aviso('');
      } catch (e) {  // fonte indisponível: informa qual falhou e segue com as demais
        aviso('Fonte indisponível (' + fonte.nome + '): ' + e.message);
        document.querySelector('input[data-fonte="' + fonte.id + '"]').checked = false;
        return;
      }
    }
    camadas[fonte.id].addTo(map);
    if (camadaImoveis && map.hasLayer(camadaImoveis)) camadaImoveis.bringToFront();
  }
  const lista = $('lista-camadas');
  cfg.fontes.forEach((fonte) => {
    const chk = el('input', { type: 'checkbox', 'data-fonte': fonte.id });
    chk.addEventListener('change', () => ligar(fonte, chk.checked));
    lista.appendChild(el('label', { class: 'camada' }, chk,
      el('span', { class: 'amostra', style: 'background:' + fonte.cor }),
      el('span', {}, el('span', { text: fonte.nome }), el('small', { text: fonte.orgao }))));
  });
  if (!cfg.fontes.length) lista.appendChild(el('p', { class: 'vazio', text: 'Nenhuma fonte com camada importada.' }));

  carregarImoveis();
})();
