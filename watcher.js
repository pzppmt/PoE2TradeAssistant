// Injetado em cada aba de busca. So observa a pagina e avisa o app.
// Nao clica em itens, nao compra, nao manda whisper.
(function () {
  if (window.__tm2) return;
  var GRACE_MS = window.__TM2_GRACE || 10000; // resultados iniciais nao geram alerta
  var ROW = 'div.row[data-id]';
  var tm = (window.__tm2 = { seen: new Set(), armed: false, alerts: 0, liveClicks: 0 });

  function send(type, data) {
    try {
      var o = data || {};
      o.type = type;
      console.log('TM2:' + JSON.stringify(o));
    } catch (e) {}
  }

  function clean(s) {
    return (s || '').replace(/\s+/g, ' ').trim();
  }

  function pick(el, sels) {
    for (var i = 0; i < sels.length; i++) {
      var e = el.querySelector(sels[i]);
      if (e) {
        var t = e.innerText || e.textContent || '';
        if (clean(t)) return { el: e, text: t };
      }
    }
    return null;
  }

  function priceOf(row) {
    var p = pick(row, ['[data-field="price"]', '.price', '.pricing', '.price-label']);
    if (!p) return '';
    var t = clean(p.text).replace(/~(price|b\/o)/gi, '').replace(/asking price:?/gi, '').trim();
    // moeda so como imagem: pega alt/title
    if (!/[a-z]{3,}/i.test(t.replace(/[0-9.,x×\s]/g, ''))) {
      var img = p.el.querySelector('img[alt], img[title]');
      if (img) t = clean(t + ' ' + (img.getAttribute('alt') || img.getAttribute('title')));
    }
    return t;
  }

  // id da moeda pela classe (currency-mirror) ou pelo nome do icone
  function currencyId(row) {
    var p = pick(row, ['[data-field="price"]', '.price', '.pricing', '.price-label']);
    if (!p) return '';
    var els = [p.el].concat(Array.prototype.slice.call(p.el.querySelectorAll('*')));
    for (var i = 0; i < els.length; i++) {
      var m = (els[i].className && String(els[i].className).match(/currency-(?!text\b)([a-z0-9-]+)/i));
      if (m) return m[1].toLowerCase();
    }
    var img = p.el.querySelector('img[src]');
    if (img) {
      var f = img.getAttribute('src').split('/').pop().split('?')[0].replace(/\.\w+$/, '');
      return 'img:' + f.toLowerCase();
    }
    return '';
  }

  // conta do vendedor (Nome#1234) e link do perfil
  function account(row) {
    var a = row.querySelector('a[href*="view-profile"]') || row.querySelector('.profile-link a');
    if (!a) return { name: '', url: '' };
    var href = a.getAttribute('href') || '';
    var name = clean(a.innerText || '');
    if (!/#\d+$/.test(name)) {
      var seg = decodeURIComponent(href.split('/').pop() || '');
      if (/-\d+$/.test(seg)) name = seg.replace(/-(\d+)$/, '#$1');
      else if (!name) name = seg;
    }
    var url = '';
    try { url = href ? new URL(href, 'https://www.pathofexile.com').href : ''; } catch (e) {}
    return { name: name, url: url };
  }

  function info(row) {
    var head = pick(row, ['.itemHeader', '.itemName']);
    var name = head ? head.text.split('\n').map(clean).filter(Boolean).join(' — ') : '';
    if (!name) name = clean((row.innerText || '').split('\n')[0]);
    var seller = pick(row, ['.character-name', '.profile-link', '.seller', '.account']);
    var acc = account(row);
    return {
      name: name.slice(0, 160),
      price: priceOf(row).slice(0, 80),
      cur: currencyId(row),
      seller: seller ? clean(seller.text).replace(/^Acc(ount)?\s*:\s*/i, '').slice(0, 80) : acc.name,
      account: acc.name,
      accountUrl: acc.url,
    };
  }

  function rowsIn(node) {
    var out = [];
    if (!node || node.nodeType !== 1) return out;
    if (node.matches && node.matches(ROW)) out.push(node);
    if (node.querySelectorAll) node.querySelectorAll(ROW).forEach(function (r) { out.push(r); });
    return out;
  }

  function handle(row) {
    var id = row.getAttribute('data-id');
    if (!id || tm.seen.has(id)) return;
    tm.seen.add(id);
    if (!tm.armed) return;
    // espera o Vue terminar de desenhar a linha
    setTimeout(function () {
      tm.alerts++;
      var d = info(row);
      d.id = id;
      send('alert', d);
      row.style.outline = '2px solid #ffb000';
    }, 400);
  }

  function liveState() {
    var btns = document.querySelectorAll('button, a.btn, .btn');
    for (var i = 0; i < btns.length; i++) {
      var t = clean(btns[i].innerText || '').toLowerCase();
      if (!t || t.indexOf('live') < 0) continue;
      if (t.indexOf('deactivate') >= 0 || t.indexOf('desativar') >= 0) return { state: 'on' };
      if (t.indexOf('activate') >= 0 || t.indexOf('ativar') >= 0) return { state: 'off', btn: btns[i] };
    }
    return { state: '?' };
  }

  function loggedOut() {
    var a = document.querySelectorAll('a[href*="/login"]');
    for (var i = 0; i < a.length; i++) if (a[i].offsetParent !== null) return true;
    return false;
  }

  function tick() {
    var ls = liveState();
    // se o site desligou o live (queda de conexao), religa algumas vezes
    if (ls.state === 'on') tm.liveClicks = 0;
    if (ls.state === 'off' && ls.btn && tm.liveClicks < 5 && Date.now() - tm.t0 > 3000) {
      tm.liveClicks++;
      ls.btn.click();
      // o que aparece ao ligar o live nao conta como item novo
      tm.armed = false;
      clearTimeout(tm.armTimer);
      tm.armTimer = setTimeout(function () { tm.armed = true; tick(); }, GRACE_MS);
    }
    send('status', {
      rows: document.querySelectorAll(ROW).length,
      armed: tm.armed,
      live: ls.state,
      loggedOut: loggedOut(),
      alerts: tm.alerts,
      prices: Array.prototype.slice.call(document.querySelectorAll(ROW), 0, 40).map(function (r) {
        return [priceOf(r).slice(0, 80), currencyId(r)];
      }),
    });
  }

  tm.focus = function (id) {
    var r = document.querySelector('[data-id="' + CSS.escape(id) + '"]');
    if (!r) return false;
    r.scrollIntoView({ block: 'center' });
    r.style.outline = '3px solid #ff3b3b';
    setTimeout(function () { r.style.outline = '2px solid #ffb000'; }, 2500);
    return true;
  };

  // Chamado so quando VOCE aperta o botao/atalho: clica uma vez no
  // "Travel to Hideout" (ou no whisper) daquele item.
  tm.act = function (id) {
    var r = id ? document.querySelector('[data-id="' + CSS.escape(id) + '"]') : null;
    if (!r) return 'notfound';
    var travel = null, whisper = null;
    r.querySelectorAll('button, a.btn, .btn').forEach(function (b) {
      var t = clean(b.innerText || '').toLowerCase();
      if (t.indexOf('hideout') >= 0) travel = travel || b;
      else if (t.indexOf('whisper') >= 0) whisper = whisper || b;
    });
    var b = travel || whisper;
    if (!b) return 'nobutton';
    if (b.disabled || b.classList.contains('disabled')) return 'disabled';
    r.scrollIntoView({ block: 'center' });
    b.click();
    return travel ? 'travel' : 'whisper';
  };

  tm.diag = function () {
    var first = document.querySelector(ROW) || document.querySelector('[data-id]');
    var btns = Array.prototype.map.call(document.querySelectorAll('button'), function (b) {
      return clean(b.innerText);
    }).filter(Boolean).slice(0, 40);
    return JSON.stringify({
      url: location.href,
      rows: document.querySelectorAll(ROW).length,
      anyDataId: document.querySelectorAll('[data-id]').length,
      armed: tm.armed,
      seen: tm.seen.size,
      live: liveState().state,
      loggedOut: loggedOut(),
      buttons: btns,
      firstRow: first ? first.outerHTML.slice(0, 4000) : null,
      firstRowInfo: first ? info(first) : null,
    }, null, 2);
  };

  function start() {
    rowsIn(document.body).forEach(handle);
    new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var added = muts[i].addedNodes;
        for (var j = 0; j < added.length; j++) rowsIn(added[j]).forEach(handle);
      }
    }).observe(document.body, { childList: true, subtree: true });
    tm.t0 = Date.now();
    tm.armTimer = setTimeout(function () { tm.armed = true; tick(); }, GRACE_MS);
    setInterval(tick, 5000);
    tick();
  }

  if (document.body) start();
  else document.addEventListener('DOMContentLoaded', start);
})();