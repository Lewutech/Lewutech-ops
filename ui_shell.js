/* ui_shell.js — Khung giao diện dùng chung (nạp từ ui/nav.html):
 *  - Lọc menu + tìm nhanh chứng từ theo mã (Ctrl+K)
 *  - Ngăn "Xem nhanh" (drawer) cho phiếu nhập/xuất, PR, PO, hóa đơn, trả hàng,
 *    báo giá, hợp đồng, WO kinh doanh, WO kỹ thuật, ticket
 *  - Tự gắn nút 👁 cạnh các liên kết tới chứng từ trong bảng
 *  - Trang Mua hàng mở đúng tab theo ?tab=... (menu con có link riêng)
 *  - Menu dạng ngăn kéo trên màn hình nhỏ
 */
(function () {
  'use strict';
  if (window.__lwShell) return;
  window.__lwShell = true;

  function norm(s) {
    return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === 'class') e.className = attrs[k]; else if (k === 'style') e.style.cssText = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    if (text != null) e.textContent = text;
    return e;
  }

  // ── CSS drawer ──
  var css = el('style');
  css.textContent =
    '.lwqv-back{position:fixed;inset:0;background:rgba(10,12,16,.38);z-index:10001;opacity:0;transition:opacity .15s;pointer-events:none}' +
    '.lwqv-back.show{opacity:1;pointer-events:auto}' +
    '.lwqv{position:fixed;top:0;right:0;bottom:0;width:min(560px,100vw);background:var(--surface,#fff);color:var(--text);z-index:10002;' +
    'box-shadow:-12px 0 40px rgba(0,0,0,.18);transform:translateX(100%);transition:transform .2s ease;display:flex;flex-direction:column}' +
    '.lwqv.show{transform:none}' +
    '.lwqv-h{padding:18px 20px 12px;border-bottom:1px solid var(--border);display:flex;gap:10px;align-items:flex-start}' +
    '.lwqv-h .t{flex:1;min-width:0}' +
    '.lwqv-h .k{font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em}' +
    '.lwqv-h .c{font-size:18px;font-weight:800;font-family:ui-monospace,monospace;margin-top:2px;word-break:break-all}' +
    '.lwqv-h .s{font-size:12px;color:var(--text2);margin-top:2px}' +
    '.lwqv-x{background:none;border:1px solid var(--border);border-radius:8px;width:30px;height:30px;cursor:pointer;color:var(--text2);font-size:14px}' +
    '.lwqv-b{flex:1;overflow-y:auto;padding:14px 20px 20px}' +
    '.lwqv-f{display:grid;grid-template-columns:minmax(110px,38%) 1fr;gap:6px 12px;font-size:12.5px;margin-bottom:14px}' +
    '.lwqv-f dt{color:var(--muted)}.lwqv-f dd{margin:0;color:var(--text);white-space:pre-line;word-break:break-word}' +
    '.lwqv-tbl{width:100%;border-collapse:collapse;font-size:12px}' +
    '.lwqv-tbl th{text-align:left;font-size:10px;text-transform:uppercase;color:var(--muted);padding:6px;border-bottom:1px solid var(--border);background:var(--surface2)}' +
    '.lwqv-tbl td{padding:6px;border-bottom:1px solid var(--border);vertical-align:top}' +
    '.lwqv-a{padding:12px 20px;border-top:1px solid var(--border);display:flex;gap:8px;flex-wrap:wrap}' +
    '.lwqv-st{display:inline-block;margin-top:6px;font-size:11px;font-weight:600;padding:2px 8px;border-radius:20px;background:var(--accent-l);color:var(--accent)}' +
    '.lwqv-sec{font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin:6px 0 6px}' +
    '.lwqv-eye{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;margin-left:4px;border:1px solid var(--border);' +
    'border-radius:6px;background:var(--surface);cursor:pointer;font-size:11px;vertical-align:middle;line-height:1;padding:0;color:var(--text2)}' +
    '.lwqv-eye:hover{border-color:var(--accent);color:var(--accent)}' +
    '.lwqv-load{padding:40px;text-align:center;color:var(--muted)}';
  document.head.appendChild(css);

  // ── Drawer xem nhanh ──
  var back, panel, lastFocus;
  function ensurePanel() {
    if (panel) return;
    back = el('div', { class: 'lwqv-back' });
    panel = el('aside', { class: 'lwqv', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Xem nhanh chứng từ' });
    back.addEventListener('click', closeQV);
    document.body.appendChild(back); document.body.appendChild(panel);
  }
  function closeQV() {
    if (!panel) return;
    panel.classList.remove('show'); back.classList.remove('show');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  function renderQV(d) {
    panel.innerHTML = '';
    var h = el('div', { class: 'lwqv-h' });
    var t = el('div', { class: 't' });
    t.appendChild(el('div', { class: 'k' }, d.type_label || ''));
    t.appendChild(el('div', { class: 'c' }, d.title || ''));
    if (d.subtitle && d.subtitle !== d.type_label) t.appendChild(el('div', { class: 's' }, d.subtitle));
    if (d.status_label) t.appendChild(el('span', { class: 'lwqv-st' }, d.status_label));
    h.appendChild(t);
    var x = el('button', { class: 'lwqv-x', type: 'button', 'aria-label': 'Đóng' }, '✕');
    x.addEventListener('click', closeQV); h.appendChild(x);
    panel.appendChild(h);
    var b = el('div', { class: 'lwqv-b' });
    if (d.fields && d.fields.length) {
      var dl = el('dl', { class: 'lwqv-f' });
      d.fields.forEach(function (f) { dl.appendChild(el('dt', null, f[0])); dl.appendChild(el('dd', null, f[1])); });
      b.appendChild(dl);
    }
    if (d.lines && d.lines.rows && d.lines.rows.length) {
      b.appendChild(el('div', { class: 'lwqv-sec' }, 'Chi tiết (' + d.lines.rows.length + ' dòng)'));
      var wrap = el('div', { style: 'overflow-x:auto' });
      var tb = el('table', { class: 'lwqv-tbl' }); var tr = el('tr');
      d.lines.headers.forEach(function (hh) { tr.appendChild(el('th', null, hh)); });
      var thead = el('thead'); thead.appendChild(tr); tb.appendChild(thead);
      var body = el('tbody');
      d.lines.rows.forEach(function (r) { var row = el('tr'); r.forEach(function (v) { row.appendChild(el('td', null, v)); }); body.appendChild(row); });
      tb.appendChild(body); wrap.appendChild(tb); b.appendChild(wrap);
    }
    panel.appendChild(b);
    if (d.links && d.links.length) {
      var a = el('div', { class: 'lwqv-a' });
      d.links.forEach(function (l, i) {
        var lk = el('a', { class: 'btn ' + (i === 0 ? 'btn-primary' : 'btn-ghost'), href: l.href }, l.label);
        if (/print|export/.test(l.href)) lk.target = '_blank';
        a.appendChild(lk);
      });
      panel.appendChild(a);
    }
    x.focus();
  }
  function openQV(type, id) {
    ensurePanel();
    lastFocus = document.activeElement;
    panel.innerHTML = '<div class="lwqv-load">Đang tải…</div>';
    back.classList.add('show'); panel.classList.add('show');
    fetch('/wms/api/quick-view/' + encodeURIComponent(type) + '/' + encodeURIComponent(id), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (!r.ok) { panel.innerHTML = ''; var m = el('div', { class: 'lwqv-load' }, r.error || 'Không tải được'); panel.appendChild(m); return; }
        renderQV(r.data);
      })
      .catch(function () { panel.innerHTML = '<div class="lwqv-load">Lỗi kết nối</div>'; });
  }
  window.lwQuickView = openQV;
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && panel && panel.classList.contains('show')) closeQV();
  });

  // ── Gắn nút 👁 cạnh liên kết tới chứng từ ──
  var PATTERNS = [
    [/^\/crm\/quotations\/(\d+)\/?$/, 'quotation'],
    [/^\/crm\/contracts\/(\d+)\/?$/, 'contract'],
    [/^\/crm\/work-orders\/(\d+)\/?$/, 'crm_wo'],
    [/^\/wms\/workorders\/(\d+)\/?$/, 'wo'],
    [/^\/ticket\/(\d+)\/?$/, 'ticket'],
    [/^\/wms\/movements\/(\d+)\/print$/, 'movement'],
    [/^\/wms\/procurement\/(pr|po)\/(\d+)\/print$/, 'proc']
  ];
  function matchHref(a) {
    var path;
    try { path = new URL(a.getAttribute('href'), location.href).pathname; } catch (e) { return null; }
    for (var i = 0; i < PATTERNS.length; i++) {
      var m = path.match(PATTERNS[i][0]);
      if (m) return PATTERNS[i][1] === 'proc' ? [m[1], m[2]] : [PATTERNS[i][1], m[1]];
    }
    return null;
  }
  function injectEyes(root) {
    var scope = root || document;
    var main = document.querySelector('.main') || document.body;
    (scope.querySelectorAll ? scope : document).querySelectorAll('a[href]').forEach(function (a) {
      if (a.dataset.lwqv || !main.contains(a) || a.closest('.lwqv,.sidebar,.lwd-kpis')) return;
      var m = matchHref(a); if (!m) return;
      // Nút In/PDF dạng button trong hàng đã có nút Xem riêng → không gắn thêm
      if ((m[0] === 'movement' || m[0] === 'pr' || m[0] === 'po') && a.classList.contains('btn')) return;
      // Nút thao tác (vd "→ Hợp đồng" = /crm/quotations/17?create_contract=1) không phải liên kết xem → bỏ qua
      if (a.classList.contains('btn') && new URL(a.href).search) return;
      // Không gắn trên chính trang chi tiết của chứng từ đó
      if (location.pathname.replace(/\/$/, '') === new URL(a.href).pathname.replace(/\/$/, '')) return;
      a.dataset.lwqv = '1';
      var nx = a.nextElementSibling;
      if (nx && nx.classList && nx.classList.contains('lwqv-eye')) return;
      var b = el('button', { class: 'lwqv-eye', type: 'button', title: 'Xem nhanh', 'aria-label': 'Xem nhanh' }, '👁');
      b.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); openQV(m[0], m[1]); });
      a.insertAdjacentElement('afterend', b);
    });
  }


  // ── Ô nhập tiền có phân cách hàng nghìn khi gõ (input[data-money]) ──
  // Hiển thị 1.250.000 (thập phân dùng dấu phẩy) nhưng .value vẫn trả về số
  // thô "1250000" để mọi code cũ (parseFloat, +value, gửi API) chạy nguyên.
  var VAL = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  function moneyRaw(str) {
    str = String(str == null ? '' : str).trim();
    if (!str) return '';
    var neg = str.charAt(0) === '-';
    str = str.replace(/[^\d,]/g, '');
    var parts = str.split(',');
    var r = parts[0].replace(/^0+(?=\d)/, '');
    if (parts.length > 1) r += '.' + parts.slice(1).join('').slice(0, 4);
    if (r === '' || r === '.') return '';
    return (neg ? '-' : '') + r;
  }
  function moneyFmt(r) {
    if (r === '' || r == null) return '';
    var p = String(r).split('.'); var i = p[0], neg = i.charAt(0) === '-';
    i = i.replace('-', '').replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return (neg ? '-' : '') + i + (p.length > 1 && p[1] !== '' ? ',' + p[1] : (p.length > 1 ? ',' : ''));
  }
  function enhanceMoney(inp) {
    if (inp.dataset.moneyDone) return;
    inp.dataset.moneyDone = '1';
    var initial = VAL.get.call(inp);
    try { inp.type = 'text'; } catch (e) {}
    inp.setAttribute('inputmode', 'decimal'); inp.setAttribute('autocomplete', 'off');
    if (!inp.style.textAlign) inp.style.textAlign = 'right';
    Object.defineProperty(inp, 'value', {
      configurable: true,
      get: function () { return moneyRaw(VAL.get.call(this)); },
      set: function (v) {
        var r;
        if (typeof v === 'number') r = isFinite(v) ? String(+v.toFixed(4)) : '';
        else if (/^-?\d+(\.\d+)?$/.test(String(v).trim())) r = String(+String(v).trim());
        else r = moneyRaw(v);
        VAL.set.call(this, moneyFmt(r));
      }
    });
    inp.value = initial;
    inp.addEventListener('input', function () {
      var disp = VAL.get.call(inp), pos = inp.selectionStart == null ? disp.length : inp.selectionStart;
      var before = disp.slice(0, pos).replace(/[^\d,]/g, '').length;
      var out = moneyFmt(moneyRaw(disp));
      if (/,$/.test(disp.replace(/[^\d,]/g, '')) && out.indexOf(',') < 0) out += ',';
      VAL.set.call(inp, out);
      var n = 0, k = 0;
      while (k < out.length && n < before) { if (/[\d,]/.test(out.charAt(k))) n++; k++; }
      try { inp.setSelectionRange(k, k); } catch (e) {}
    });
  }
  function scanMoney(root) { (root || document).querySelectorAll('input[data-money]').forEach(enhanceMoney); }
  window.lwEnhanceMoney = scanMoney;


  // ── Gợi ý khi gõ cho ô nhập tự do có dữ liệu sẵn (input[data-suggest]) ──
  // data-suggest="po|wo|customer|address|district|subscriber|sub_contract|ticket_cat|contact_name"
  // data-suggest-fill='{"phone":"idOSdt","address":"idODiaChi"}' → chọn xong tự điền ô liên quan.
  var sugBox = null, sugFor = null, sugItems = [], sugAct = -1, sugSeq = 0;
  function sugClose() { if (sugBox) { sugBox.remove(); sugBox = null; } sugFor = null; sugItems = []; sugAct = -1; }
  function sugPlace(inp) {
    var r = inp.getBoundingClientRect();
    sugBox.style.left = r.left + 'px'; sugBox.style.width = Math.max(r.width, 240) + 'px';
    var below = window.innerHeight - r.bottom;
    if (below < 220 && r.top > below) { sugBox.style.top = ''; sugBox.style.bottom = (window.innerHeight - r.top + 2) + 'px'; }
    else { sugBox.style.bottom = ''; sugBox.style.top = (r.bottom + 2) + 'px'; }
  }
  function sugPick(inp, it) {
    inp.value = it.value;
    var fill = {};
    try { fill = JSON.parse(inp.getAttribute('data-suggest-fill') || '{}'); } catch (e) {}
    Object.keys(fill).forEach(function (k) {
      var t = document.getElementById(fill[k]);
      if (t && it.extra && it.extra[k] != null && !t.value) { t.value = it.extra[k]; t.dispatchEvent(new Event('input', { bubbles: true })); }
    });
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    sugClose();
  }
  function sugRender(inp, items) {
    if (!sugBox) { sugBox = el('div', { class: 'ss-list lw-sug' }); document.body.appendChild(sugBox); }
    sugFor = inp; sugItems = items; sugAct = -1; sugBox.innerHTML = '';
    if (!items.length) { sugClose(); return; }
    items.forEach(function (it, i) {
      var o = el('div', { class: 'ss-opt' }, it.label);
      o.addEventListener('mousedown', function (e) { e.preventDefault(); sugPick(inp, it); });
      sugBox.appendChild(o);
    });
    sugPlace(inp);
  }
  function setupSuggest(inp) {
    if (inp.dataset.sugDone) return;
    inp.dataset.sugDone = '1';
    inp.setAttribute('autocomplete', 'off');
    var timer = null;
    function run() {
      var q = inp.value.trim(); var my = ++sugSeq;
      fetch('/wms/api/suggest?kind=' + encodeURIComponent(inp.getAttribute('data-suggest')) + '&q=' + encodeURIComponent(q), { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (r) { if (my !== sugSeq || document.activeElement !== inp) return; sugRender(inp, (r.ok && r.data) || []); })
        .catch(function () {});
    }
    inp.addEventListener('input', function (e) { if (!e.isTrusted) return; clearTimeout(timer); timer = setTimeout(run, 200); });
    inp.addEventListener('focus', function () { clearTimeout(timer); timer = setTimeout(run, 50); });
    inp.addEventListener('blur', function () { setTimeout(function () { if (sugFor === inp) sugClose(); }, 150); });
    inp.addEventListener('keydown', function (e) {
      if (sugFor !== inp || !sugBox) return;
      var opts = sugBox.querySelectorAll('.ss-opt');
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault(); if (sugAct >= 0) opts[sugAct].classList.remove('ss-act');
        sugAct = (sugAct + (e.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length;
        opts[sugAct].classList.add('ss-act'); opts[sugAct].scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter' && sugAct >= 0) { e.preventDefault(); sugPick(inp, sugItems[sugAct]); }
      else if (e.key === 'Escape') sugClose();
    });
  }
  function scanSuggest(root) { (root || document).querySelectorAll('input[data-suggest]').forEach(setupSuggest); }
  window.addEventListener('scroll', function (e) { if (sugBox && !sugBox.contains(e.target)) sugClose(); }, true);

  // ── Menu: lọc + tìm nhanh chứng từ ──
  function setupNav() {
    var inp = document.getElementById('lwNavSearch'); var box = document.getElementById('lwFind');
    if (!inp || !box) return;
    var items = Array.prototype.slice.call(document.querySelectorAll('#lwSidebar .nav-item'));
    var secs = Array.prototype.slice.call(document.querySelectorAll('#lwSidebar .nav-section'));
    var timer = null, results = [], act = -1, seq = 0;
    function filterMenu(q) {
      var t = norm(q).trim();
      items.forEach(function (it) {
        var hit = !t || norm(it.textContent).indexOf(t) >= 0;
        it.classList.toggle('nf-hidden', !hit);
        if (t) it.classList.remove('nsec-hidden');
      });
      secs.forEach(function (s) {
        var sib = s.nextElementSibling, any = false;
        while (sib && !sib.classList.contains('nav-section')) { if (sib.classList.contains('nav-item') && !sib.classList.contains('nf-hidden')) any = true; sib = sib.nextElementSibling; }
        s.classList.toggle('nf-hidden', !!t && !any);
      });
      if (!t) {  // khôi phục trạng thái thu gọn nhóm
        secs.forEach(function (s) {
          if (!s.classList.contains('nsec-collapsed')) return;
          var sib = s.nextElementSibling;
          while (sib && !sib.classList.contains('nav-section')) { sib.classList.add('nsec-hidden'); sib = sib.nextElementSibling; }
        });
      }
    }
    function renderFind(list, q) {
      box.innerHTML = ''; results = list; act = list.length ? 0 : -1;
      if (!q) { box.classList.remove('show'); return; }
      box.appendChild(el('div', { class: 'f-h' }, 'Chứng từ · thuê bao'));
      if (!list.length) { box.appendChild(el('div', { class: 'f-e' }, 'Không tìm thấy chứng từ khớp "' + q + '"')); }
      list.forEach(function (r, i) {
        var b = el('button', { type: 'button', role: 'option', class: i === 0 ? 'act' : '' });
        b.appendChild(el('span', { class: 'f-c' }, r.code));
        b.appendChild(document.createTextNode('  ' + r.type_label + (r.status_label ? ' · ' + r.status_label : '')));
        if (r.extra) b.appendChild(el('span', { class: 'f-x' }, r.extra));
        b.addEventListener('mousedown', function (e) { e.preventDefault(); if (r.url) location.href = r.url; else openQV(r.type, r.id); });
        box.appendChild(b);
      });
      box.classList.add('show');
    }
    inp.addEventListener('input', function () {
      var q = inp.value.trim();
      filterMenu(q);
      clearTimeout(timer);
      if (q.length < 2) { renderFind([], ''); return; }
      timer = setTimeout(function () {
        var my = ++seq;
        fetch('/wms/api/quick-find?q=' + encodeURIComponent(q), { credentials: 'same-origin' })
          .then(function (r) { return r.json(); })
          .then(function (r) { if (my === seq) renderFind(r.ok ? r.data : [], q); })
          .catch(function () {});
      }, 250);
    });
    inp.addEventListener('keydown', function (e) {
      var btns = box.querySelectorAll('button');
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!btns.length) return; e.preventDefault();
        if (act >= 0) btns[act].classList.remove('act');
        act = (act + (e.key === 'ArrowDown' ? 1 : -1) + btns.length) % btns.length;
        btns[act].classList.add('act'); btns[act].scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter') {
        if (act >= 0 && results[act]) { e.preventDefault(); if (results[act].url) location.href = results[act].url; else openQV(results[act].type, results[act].id); }
        else { var first = items.filter(function (i) { return !i.classList.contains('nf-hidden'); })[0]; if (first && inp.value.trim()) location.href = first.href; }
      } else if (e.key === 'Escape') { inp.value = ''; filterMenu(''); renderFind([], ''); inp.blur(); }
    });
    inp.addEventListener('blur', function () { setTimeout(function () { box.classList.remove('show'); }, 150); });
    inp.addEventListener('focus', function () { if (results.length || (inp.value.trim().length >= 2)) box.classList.add('show'); });
    document.addEventListener('keydown', function (e) {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
        e.preventDefault();
        if (window.innerWidth <= 900) document.body.classList.add('nav-open');
        inp.focus(); inp.select();
      }
    });
    // Giữ nguyên vị trí cuộn của menu khi chuyển trang (trước đây menu nhảy về đầu / đáy):
    // lưu scrollTop khi bấm mục menu hoặc rời trang, khôi phục khi trang mới mở.
    // Chỉ khi mục đang mở nằm ngoài vùng nhìn thấy mới cuộn tới, đặt mục ở khoảng 1/3 chiều cao menu.
    var sb = document.getElementById('lwSidebar');
    var cur = document.querySelector('#lwSidebar .nav-item.active');
    if (cur) cur.classList.remove('nsec-hidden');
    if (sb) {
      var KEY = 'lwNavScroll';
      try { var sv = sessionStorage.getItem(KEY); if (sv !== null) sb.scrollTop = parseInt(sv, 10) || 0; } catch (e) {}
      if (cur) {
        var r = cur.getBoundingClientRect(), s = sb.getBoundingClientRect();
        if (r.top < s.top + 8 || r.bottom > s.bottom - 8) sb.scrollTop += (r.top - s.top) - Math.round(sb.clientHeight / 3);
      }
      var save = function () { try { sessionStorage.setItem(KEY, String(sb.scrollTop)); } catch (e) {} };
      sb.addEventListener('click', function (e) { if (e.target.closest && e.target.closest('a')) save(); }, true);
      sb.addEventListener('scroll', function () { clearTimeout(sb.__lwSv); sb.__lwSv = setTimeout(save, 150); }, { passive: true });
      window.addEventListener('pagehide', save);
    }
  }

  // ── Trang Mua hàng: tab theo URL ──
  function setupProcTabs() {
    if (location.pathname !== '/wms/procurement' || typeof window.switchProcTab !== 'function') return;
    var orig = window.switchProcTab;
    var valid = ['pr', 'po', 'grn', 'invoice', 'return', 'congno'];
    window.switchProcTab = function (tab) {
      orig(tab);
      try {
        var u = new URL(location.href); u.searchParams.set('tab', tab); history.replaceState(null, '', u);
      } catch (e) {}
      document.querySelectorAll('#lwSidebar .nav-item').forEach(function (a) {
        var h = a.getAttribute('href') || '';
        if (h.indexOf('/wms/procurement?tab=') === 0) a.classList.toggle('active', h === '/wms/procurement?tab=' + tab);
      });
    };
    var t = new URLSearchParams(location.search).get('tab');
    if (t && valid.indexOf(t) >= 0) window.switchProcTab(t);
  }

  // ── Menu trên màn hình nhỏ ──
  function setupMobile() {
    var orig = window.toggleSidebar;
    window.toggleSidebar = function () {
      if (window.innerWidth <= 900) { document.body.classList.toggle('nav-open'); return; }
      if (orig) orig();
    };
    document.querySelectorAll('#lwSidebar .nav-item').forEach(function (a) {
      a.addEventListener('click', function () { document.body.classList.remove('nav-open'); });
    });
  }

  // ── Bấm thẳng vào dòng / mã chứng từ để xem (12/2026) ──
  // 1) Dòng có nút "Xem" / "Chi tiết" hoặc đúng 1 liên kết tới trang chi tiết → bấm vào chỗ trống
  //    của dòng là mở (Ctrl/⌘ hoặc chuột giữa → tab mới). Dòng danh mục chỉ có nút "Sửa" → mở form sửa.
  // 2) Dòng không có liên kết nhưng ô đầu là mã chứng từ (BG-…, WO-…, REC-…, số HĐ, mã KH…) → hỏi
  //    máy chủ /wms/api/resolve-codes, biến mã thành liên kết và cho bấm cả dòng.
  var VIEW_RE = /^\s*(xem|chi tiết|mở)(\s|$|→)/i;
  var EDIT_RE = /^\s*sửa\s*$/i;
  var DETAIL_RE = /^\/(crm\/(quotations|contracts|work-orders|customers)|wms\/(workorders|stocktakes)|ticket)\/\d+\/?$/;
  var CODE_RE = /^(?=.*\d)[0-9A-Za-zÀ-ỹĐđ][0-9A-Za-zÀ-ỹĐđ_\-\/.]{2,59}$/;
  var NAME_RE = /^(?=.*[A-Za-zÀ-ỹ].*\s.*[A-Za-zÀ-ỹ])[^\n]{6,120}$/;   // tên KH: ≥ 2 từ
  var resolved = {}, asked = {}, rlTimer = null;
  css.textContent +=
    'tr.lw-rowlink{cursor:pointer}' +
    'tr.lw-rowlink:hover>td{background:var(--accent-l,rgba(37,99,235,.06))!important}' +
    'tr.lw-rowlink:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}' +
    'a.lw-code-a{color:var(--accent);text-decoration:none;font-weight:600;cursor:pointer}' +
    'a.lw-code-a:hover{text-decoration:underline}';
  function inMainTable(tr) {
    var main = document.querySelector('.main') || document.body;
    return main.contains(tr) && !tr.closest('.modal-overlay,.lwqv,.sidebar,.no-rowlink,thead,tfoot');
  }
  function detailHref(a) {
    var h = a.getAttribute('href') || '';
    if (!h || h.charAt(0) === '#' || /^javascript:/i.test(h)) return null;
    try { var u = new URL(h, location.href); } catch (e) { return null; }
    if (u.origin !== location.origin || u.pathname === location.pathname) return null;
    return DETAIL_RE.test(u.pathname) || VIEW_RE.test(a.textContent) ? u.pathname + u.search : null;
  }
  function rowTarget(tr) {
    if (tr.querySelector('input:not([type=checkbox]):not([type=hidden]),select,textarea')) return null; // dòng đang nhập liệu
    var els = tr.querySelectorAll('a[href],button');
    for (var i = 0; i < els.length; i++) if (VIEW_RE.test(els[i].textContent) && !els[i].disabled) return els[i];
    var dets = {}, first = null, n = 0;
    tr.querySelectorAll('a[href]').forEach(function (a) { var d = detailHref(a); if (d && !dets[d]) { dets[d] = 1; n++; first = first || a; } });
    if (n === 1) return first;
    if (n > 1) return null;            // nhiều liên kết khác nhau → để người dùng chọn đúng liên kết
    for (i = 0; i < els.length; i++) {
      var oc = els[i].getAttribute('onclick') || '';
      if (EDIT_RE.test(els[i].textContent) || /^\s*(showEdit|edit)\w*\(/.test(oc)) return els[i];
    }
    return null;
  }
  function bindRow(tr, go) {
    if (tr.dataset.lwrl) return;
    tr.dataset.lwrl = '1';
    tr.classList.add('lw-rowlink');
    tr.addEventListener('click', function (e) {
      if (e.defaultPrevented || e.button > 1) return;
      var t = e.target;
      if (t.closest && t.closest('a,button,input,select,textarea,label,summary,[onclick],[contenteditable],.lwqv-eye') &&
          tr.contains(t.closest('a,button,input,select,textarea,label,summary,[onclick],[contenteditable],.lwqv-eye'))) return;
      var sel = window.getSelection && String(window.getSelection());
      if (sel && sel.length > 2) return;   // đang bôi đen để sao chép
      go(e);
    });
    tr.addEventListener('auxclick', function (e) { if (e.button === 1 && !e.target.closest('a,button')) go({ ctrlKey: true }); });
  }
  function goEl(el2) {
    return function (e) {
      var h = el2.tagName === 'A' ? el2.getAttribute('href') : null;
      if (h && e && (e.ctrlKey || e.metaKey || e.shiftKey)) { window.open(el2.href, '_blank'); return; }
      el2.click();
    };
  }
  function goResolved(r) {
    return function (e) {
      if (r.url) { if (e && (e.ctrlKey || e.metaKey || e.shiftKey)) window.open(r.url, '_blank'); else location.href = r.url; }
      else openQV(r.type, r.id);
    };
  }
  function codeCell(tr) {
    // ô 1 (hoặc ô 2 nếu ô 1 là ô chọn / số thứ tự) chứa đúng 1 đoạn văn bản, không có liên kết
    for (var i = 0; i < Math.min(2, tr.children.length); i++) {
      var td = tr.children[i];
      if (td.querySelector('a,button,input,select')) continue;
      var tx = (td.textContent || '').trim();
      if (!tx || /^\d{1,3}$/.test(tx) || tx === '▸' || tx === '▾') continue;
      return { td: td, text: tx.split('\n')[0].trim() };
    }
    return null;
  }
  function linkify(tr, cc, r) {
    var go = goResolved(r);
    // bọc phần chữ mã trong ô thành liên kết
    var w = document.createTreeWalker(cc.td, NodeFilter.SHOW_TEXT), node;
    while ((node = w.nextNode())) {
      var i = node.nodeValue.indexOf(cc.text);
      if (i < 0) continue;
      var mid = node.splitText(i); mid.splitText(cc.text.length);
      var a = document.createElement('a');
      a.className = 'lw-code-a'; a.textContent = cc.text; a.href = r.url || '#';
      if (tr.querySelector('.lwqv-eye')) a.dataset.lwqv = '1';   // dòng đã có nút 👁 riêng → không gắn thêm
      a.title = r.url ? 'Mở ' + cc.text : 'Xem nhanh ' + cc.text;
      a.addEventListener('click', function (e) { if (!r.url || !(e.ctrlKey || e.metaKey)) { e.preventDefault(); go(e); } });
      mid.parentNode.replaceChild(a, mid);
      break;
    }
    bindRow(tr, go);
  }
  function rowLinks() {
    var todo = [];
    document.querySelectorAll('table tbody tr').forEach(function (tr) {
      if (tr.dataset.lwrl || tr.dataset.lwrlNo || tr.children.length < 2 || !inMainTable(tr)) return;
      if (tr.getAttribute('onclick') || tr.querySelector('td.empty')) { tr.dataset.lwrlNo = '1'; return; }
      var tg = rowTarget(tr);
      if (tg) {
        // Mã chứng từ ở ô đầu đang là chữ thường → hiện như liên kết, trỏ cùng trang với nút Xem
        var c0 = tg.tagName === 'A' && detailHref(tg) ? codeCell(tr) : null;
        if (c0 && CODE_RE.test(c0.text)) linkify(tr, c0, { url: tg.getAttribute('href') });
        else bindRow(tr, goEl(tg));
        return;
      }
      var cc = codeCell(tr);
      if (!cc || !(CODE_RE.test(cc.text) || NAME_RE.test(cc.text))) { tr.dataset.lwrlNo = '1'; return; }
      if (resolved[cc.text]) { linkify(tr, cc, resolved[cc.text]); return; }
      if (resolved[cc.text] === null) { tr.dataset.lwrlNo = '1'; return; }
      todo.push([tr, cc]);
    });
    var ask = todo.map(function (x) { return x[1].text; }).filter(function (c) { return !asked[c]; });
    if (!todo.length) return;
    if (!ask.length) return;
    ask.forEach(function (c) { asked[c] = 1; });
    fetch('/wms/api/resolve-codes', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ codes: ask.slice(0, 300) }) })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (r) {
        var data = (r && r.ok && r.data) || {};
        ask.forEach(function (c) { resolved[c] = data[c] || null; });
        todo.forEach(function (x) {
          var res = resolved[x[1].text];
          if (res && !x[0].dataset.lwrl && document.contains(x[0])) linkify(x[0], x[1], res);
          else x[0].dataset.lwrlNo = '1';
        });
      }).catch(function () {});
  }
  window.lwRowLinks = rowLinks;

  function start() {
    setupNav();
    setupMobile();
    setupProcTabs();
    injectEyes(document);
    rowLinks();
    scanMoney(document); scanSuggest(document);
    new MutationObserver(function () { scanMoney(document); scanSuggest(document); }).observe(document.body, { childList: true, subtree: true });
    var t = null;
    new MutationObserver(function () { clearTimeout(t); t = setTimeout(function () { injectEyes(document); rowLinks(); }, 120); })
      .observe(document.querySelector('.main') || document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { setTimeout(start, 0); });
  else setTimeout(start, 0);
})();
