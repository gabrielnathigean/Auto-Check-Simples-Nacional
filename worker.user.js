// ==UserScript==
// @name         Consulta Optantes - Trabalhador automático
// @namespace    consulta-optantes
// @version      1.0
// @description  Percorre a fila do painel local (localhost:8765), consulta cada CNPJ no portal da Receita pelo fluxo normal da tela e devolve o resultado ao painel. NÃO resolve nem contorna captcha: se aparecer desafio, espera você resolver.
// @match        https://consopt.www8.receita.fazenda.gov.br/consultaoptantes*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      localhost
// @connect      127.0.0.1
// @run-at       document-idle
// ==/UserScript==
//
// Como funciona (um ciclo = 2 páginas):
//   1) Página do formulário  : GET  /api/proximo  -> preenche #Cnpj e clica "Consultar".
//   2) Página do resultado   : clica "Mais informações", lê o texto e POST /api/resultado {cnpj, texto};
//                              depois volta ao formulário depois de uma pausa aleatória (ritmo humano).
// O estado (ligado/desligado, CNPJ atual) fica em GM_setValue, então sobrevive às navegações.
// Regras: nada de paralelismo; pausa de 6–10 s entre CNPJs; se aparecer desafio de captcha o script só espera.

(function () {
  'use strict';
  const TESTE = !!window.CO_TESTE;                  // só para o portal falso dos testes (tests/portal_falso.py)
  const PAINEL = window.CO_PAINEL || 'http://localhost:8765';
  const PAUSA_MIN = TESTE ? 400 : 6000, PAUSA_MAX = TESTE ? 900 : 10000;   // entre uma consulta e a próxima
  const ESPERA_RESULTADO_MS = TESTE ? 6000 : 25000; // antes de avisar que talvez haja captcha
  const ESPERA_MAX_MS = 10 * 60 * 1000;             // desiste do CNPJ (erro) depois de 10 min sem resposta
  const URL_FORM = location.origin + '/consultaoptantes';

  // --- armazenamento e rede (GM_* no Tampermonkey; fallback para testes fora dele) ---
  const store = {
    get: (k, d) => typeof GM_getValue === 'function' ? GM_getValue(k, d) : JSON.parse(localStorage.getItem('co_' + k) ?? 'null') ?? d,
    set: (k, v) => typeof GM_setValue === 'function' ? GM_setValue(k, v) : localStorage.setItem('co_' + k, JSON.stringify(v)),
  };
  function api(metodo, caminho, corpo) {
    return new Promise((ok, falha) => {
      if (typeof GM_xmlhttpRequest === 'function') {
        GM_xmlhttpRequest({
          method: metodo, url: PAINEL + caminho, data: corpo ? JSON.stringify(corpo) : undefined,
          headers: { 'Content-Type': 'application/json' }, timeout: 15000,
          onload: r => { try { ok(JSON.parse(r.responseText || '{}')); } catch (e) { ok({}); } },
          onerror: () => falha(new Error('painel fora do ar')), ontimeout: () => falha(new Error('painel não respondeu')),
        });
      } else {
        fetch(PAINEL + caminho, { method: metodo, headers: { 'Content-Type': 'application/json' }, body: corpo ? JSON.stringify(corpo) : undefined })
          .then(r => r.json()).then(ok, falha);
      }
    });
  }
  const dorme = ms => new Promise(r => setTimeout(r, ms));
  const aleatorio = (a, b) => a + Math.random() * (b - a);

  // --- caixinha de controle ---
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:99999;background:#000;color:#3dff7a;border:1px solid #1f7a3f;' +
    'font:13px Consolas,monospace;padding:10px 12px;max-width:340px;border-radius:4px;box-shadow:0 0 12px #000a';
  const msg = document.createElement('div'); msg.textContent = 'Trabalhador: pronto';
  const btn = document.createElement('button');
  btn.style.cssText = 'margin-top:8px;font:inherit;color:#3dff7a;background:transparent;border:1px solid #1f7a3f;padding:3px 10px;cursor:pointer';
  box.append(msg, btn); document.body.appendChild(box);
  const ligado = () => !!store.get('auto', false);
  const mostra = (t, cor) => { msg.textContent = 'Trabalhador: ' + t; msg.style.color = cor || '#3dff7a'; };
  const rotulo = () => { btn.textContent = ligado() ? 'Parar trabalhador' : 'Iniciar trabalhador'; };
  btn.onclick = () => { store.set('auto', !ligado()); store.set('atual', ''); rotulo(); if (ligado()) location.href = URL_FORM; else mostra('parado'); };
  rotulo();
  if (!ligado()) { mostra('parado (clique em Iniciar)'); return; }

  const campo = document.querySelector('#Cnpj');
  const ehResultado = /Situação Atual/.test(document.body.innerText) || /ConsultarCnpj/i.test(location.pathname);

  async function paginaResultado() {
    const cnpj = store.get('atual', '') || (new URLSearchParams(location.search).get('vc') || '');
    mostra('lendo resultado de ' + cnpj);
    const mais = [...document.querySelectorAll('button')].find(b => /Mais informa/i.test(b.innerText));
    if (mais) { mais.click(); await dorme(1200); }          // abre "Mais informações" (períodos anteriores, eventos futuros)
    const texto = document.body.innerText;
    try {
      const r = await api('POST', '/api/resultado', { cnpj, texto });
      if (r.erro) mostra('painel recusou: ' + r.erro, '#ff6b6b');
    } catch (e) { mostra('painel fora do ar — tentando de novo em 10 s', '#ffd24a'); await dorme(10000); return paginaResultado(); }
    store.set('atual', '');
    const pausa = aleatorio(PAUSA_MIN, PAUSA_MAX);
    mostra('ok. próxima consulta em ' + Math.round(pausa / 1000) + ' s');
    await dorme(pausa);
    if (ligado()) location.href = URL_FORM;
  }

  async function paginaFormulario() {
    // Já enviamos um CNPJ e voltamos ao formulário? (captcha com desafio, ou CNPJ recusado pelo portal)
    const atual = store.get('atual', '');
    if (atual) {
      const t0 = store.get('t0', Date.now());
      if (/Informe um CNPJ v[áa]lido/i.test(document.body.innerText)) {
        await api('POST', '/api/resultado', { cnpj: atual, texto: document.body.innerText }).catch(() => {});
        store.set('atual', ''); await dorme(aleatorio(PAUSA_MIN, PAUSA_MAX)); location.href = URL_FORM; return;
      }
      const decorrido = Date.now() - t0;
      if (decorrido > ESPERA_MAX_MS) {
        await api('POST', '/api/erro', { cnpj: atual, msg: 'sem resposta do portal (captcha não resolvido?)' }).catch(() => {});
        store.set('atual', ''); location.href = URL_FORM; return;
      }
      mostra(decorrido > ESPERA_RESULTADO_MS ? 'RESOLVA O CAPTCHA nesta janela — aguardando…' : 'aguardando o portal…', decorrido > ESPERA_RESULTADO_MS ? '#ffd24a' : undefined);
      await dorme(2000); return paginaFormulario();
    }
    let r;
    try { r = await api('GET', '/api/proximo'); }
    catch (e) { mostra('painel fora do ar — nova tentativa em 10 s', '#ffd24a'); await dorme(10000); return paginaFormulario(); }
    if (r.pausado) { mostra('fila PAUSADA no painel — aguardando…', '#ffd24a'); await dorme(5000); return paginaFormulario(); }
    if (!r.cnpj) { mostra('fila vazia — trabalho concluído', '#3dff7a'); store.set('auto', false); rotulo(); return; }
    store.set('atual', r.cnpj); store.set('t0', Date.now());
    mostra('consultando ' + r.cnpj);
    await dorme(aleatorio(800, 2000));
    campo.value = r.cnpj;
    document.querySelector('button.h-captcha').click();     // fluxo normal da tela; o hCaptcha invisível roda sozinho
    await dorme(ESPERA_RESULTADO_MS);                        // se a página não navegou, o ciclo recomeça e trata o caso
    if (document.querySelector('#Cnpj')) paginaFormulario();
  }

  if (ehResultado) paginaResultado();
  else if (campo) paginaFormulario();
})();
