/* ui_icons.js — Bộ icon nét mảnh dùng chung (Lucide, giấy phép ISC) + thanh tiêu đề trên cùng.
 *  - Nạp sớm từ ui/nav.html (đồng bộ) → chèn sprite <symbol id="i-..."> một lần.
 *  - window.lwIcon(name, cls) → chuỗi <svg> để dùng trong template / JS.
 *  - Tự thay emoji cũ trong giao diện (nút, tiêu đề, bảng, nội dung JS sinh ra) bằng icon SVG
 *    tương ứng; theo dõi DOM (MutationObserver) để áp cho cả nội dung tải sau.
 *  - Thanh tiêu đề (.lw-topbar): đường dẫn Nhóm menu / Trang hiện tại, chừa chỗ chuông + giao diện.
 *  File này được SINH TỰ ĐỘNG từ tools/build_icons.py — sửa danh sách icon ở đó.
 */
(function () {
  'use strict';
  if (window.__lwIcons) return;
  window.__lwIcons = true;

  var P = /*PATHS*/;
  var EMOJI = /*EMOJI*/;
  var NS = 'http://www.w3.org/2000/svg';

  function injectSprite() {
    if (document.getElementById('lw-sprite')) return;
    var s = '<svg xmlns="' + NS + '" id="lw-sprite" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true">';
    for (var k in P) s += '<symbol id="i-' + k + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + P[k] + '</symbol>';
    s += '</svg>';
    var host = document.body || document.documentElement;
    host.insertAdjacentHTML('afterbegin', s);
  }

  window.lwIcon = function (name, cls) {
    if (!P[name]) return '';
    return '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#i-' + name + '"/></svg>';
  };
  function iconEl(name) {
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'ic ic-auto');
    svg.setAttribute('aria-hidden', 'true');
    var u = document.createElementNS(NS, 'use');
    u.setAttribute('href', '#i-' + name);
    svg.appendChild(u);
    return svg;
  }

  // ── Thay emoji → icon ──
  var keys = Object.keys(EMOJI).sort(function (a, b) { return b.length - a.length; });
  var RE = new RegExp('(' + keys.map(function (k) { return k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')️?', 'g');
  var TEST = new RegExp(RE.source);
  var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, INPUT: 1, NOSCRIPT: 1, CODE: 1, PRE: 1 };

  function inSkip(node) {
    for (var p = node.parentNode; p && p.nodeType === 1; p = p.parentNode) {
      if (SKIP[p.nodeName] || p.namespaceURI === NS || p.isContentEditable || (p.classList && p.classList.contains('no-ic'))) return true;
    }
    return false;
  }
  function fixText(tn) {
    var txt = tn.nodeValue;
    if (!txt || !TEST.test(txt)) return;
    var par = tn.parentNode;
    if (!par || inSkip(tn)) return;
    if (par.nodeName === 'OPTION' || par.nodeName === 'TITLE' || par.nodeName === 'OPTGROUP') {
      tn.nodeValue = txt.replace(RE, '').replace(/^\s+/, '');
      return;
    }
    // Gói icon + chữ trong 1 <span> để không tách thành nhiều phần tử con của khung flex
    var frag = document.createElement('span'), last = 0, m;
    frag.className = 'ic-t';
    RE.lastIndex = 0;
    while ((m = RE.exec(txt))) {
      if (m.index > last) frag.appendChild(document.createTextNode(txt.slice(last, m.index)));
      frag.appendChild(iconEl(EMOJI[m[1]]));
      last = m.index + m[0].length;
    }
    if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));
    par.replaceChild(frag, tn);
  }
  // Nhãn chỉ chứa số (đếm) → không hiện chấm trạng thái
  var NUM = /^\s*[\d.,+%-]+\s*$/;
  function badges(root) {
    if (!root.querySelectorAll) return;
    var bs = root.classList && root.classList.contains('badge') ? [root] : root.querySelectorAll('.badge');
    for (var i = 0; i < bs.length; i++) bs[i].classList.toggle('badge-num', NUM.test(bs[i].textContent));
  }
  function scan(root) {
    if (!root) return;
    if (root.nodeType === 1) badges(root);
    if (root.nodeType === 3) { fixText(root); return; }
    if (root.nodeType !== 1 || SKIP[root.nodeName] || root.namespaceURI === NS) return;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null), list = [], n;
    while ((n = w.nextNode())) if (TEST.test(n.nodeValue)) list.push(n);
    for (var i = 0; i < list.length; i++) fixText(list[i]);
    // Tiêu đề / placeholder chứa emoji → bỏ emoji
    var attrs = root.querySelectorAll ? root.querySelectorAll('[placeholder],[title]') : [];
    for (var j = 0; j < attrs.length; j++) {
      ['placeholder', 'title'].forEach(function (a) {
        var v = attrs[j].getAttribute(a);
        if (v && TEST.test(v)) attrs[j].setAttribute(a, v.replace(RE, '').replace(/^\s+/, ''));
      });
    }
  }

  var pending = [], scheduled = false;
  function flush() {
    scheduled = false;
    var nodes = pending; pending = [];
    for (var i = 0; i < nodes.length; i++) if (nodes[i].isConnected) scan(nodes[i]);
  }
  function queue(n) {
    pending.push(n);
    if (!scheduled) { scheduled = true; (window.requestAnimationFrame || setTimeout)(flush); }
  }

  // ── Thanh tiêu đề ──
  function topbar() {
    if (document.querySelector('.lw-topbar') || !document.querySelector('.sidebar')) return;
    var act = document.querySelector('.sidebar .nav-item.active');
    var sec = '', page = '';
    if (act) {
      page = (act.querySelector('.nav-vi') || act).textContent.trim();
      for (var p = act.previousElementSibling; p; p = p.previousElementSibling) {
        if (p.classList.contains('nav-section')) { sec = p.textContent.replace(/[▾▸]/g, '').trim(); break; }
      }
    }
    if (!page) {
      var t = document.querySelector('.page-title');
      page = t ? (t.childNodes[0] && t.childNodes[0].nodeType === 3 ? t.childNodes[0].nodeValue : t.textContent).trim() : document.title;
    }
    var bar = document.createElement('header');
    bar.className = 'lw-topbar no-print';
    var home = document.body.classList.contains('lw-home');
    var bt = backTarget(act), detail = '';
    if (bt.detail) {
      var pt = document.querySelector('.page-title');
      if (pt) detail = (pt.childNodes[0] && pt.childNodes[0].nodeType === 3 ? pt.childNodes[0].nodeValue : pt.textContent).trim();
    }
    var sbLogo = document.querySelector('.sidebar-brand .brand-logo'), sbName = document.querySelector('.sidebar-brand .brand-name'),
        sbSub = document.querySelector('.sidebar-brand .brand-sub');
    var logoHtml = sbLogo ? sbLogo.innerHTML : 'LW',
        logoCls = sbLogo && sbLogo.classList.contains('has-img') ? ' has-img' + (sbLogo.classList.contains('plate') ? ' plate' : '') : '';
    bar.innerHTML = (home ? '<a class="lw-tb-brand" href="/home"><span class="brand-logo' + logoCls + '">' + logoHtml + '</span><span><b>' +
      esc(sbName ? sbName.textContent : 'LEWUTECH') + '</b><small>' + esc(sbSub ? sbSub.textContent : 'Ops Platform') + '</small></span></a>' : '') +
      '<button type="button" class="lw-tb-menu" aria-label="Menu" title="Ẩn / hiện menu">' + window.lwIcon('panel-left') + '</button>' +
      (home ? '' : '<button type="button" class="lw-tb-back" title="Quay lại: ' + esc(bt.label) + ' (Alt + ←)">' + window.lwIcon('arrow-left') + '<span>Quay lại</span></button>') +
      '<nav class="lw-crumb" aria-label="Vị trí"><a href="/home" class="lw-crumb-a" title="Trang chủ">' + window.lwIcon('house', 'lw-crumb-home') + '</a>' +
      (sec ? '<span class="lw-crumb-sep">/</span><span>' + esc(sec) + '</span>' : '') +
      '<span class="lw-crumb-sep">/</span>' + (detail ? '<a class="lw-crumb-a" href="' + esc(bt.href) + '">' + esc(page) + '</a><span class="lw-crumb-sep">/</span><b>' + esc(detail) + '</b>' : '<b>' + esc(page) + '</b>') + '</nav>';
    if (home) bar.querySelector('.lw-crumb').style.display = 'none';
    var bb = bar.querySelector('.lw-tb-back');
    if (bb) bb.onclick = function () { goBack(bt); };
    // Trang chi tiết: thêm nút ← ngay cạnh tiêu đề trang để về danh sách
    if (bt.detail) {
      var t2 = document.querySelector('.page-header .page-title');
      var addPg = function () {
        if (!t2 || t2.querySelector('.lw-pg-back')) return;
        var b2 = document.createElement('button');
        b2.type = 'button'; b2.className = 'lw-pg-back no-print'; b2.title = 'Quay lại: ' + bt.label;
        b2.innerHTML = window.lwIcon('arrow-left');
        b2.onclick = function () { goBack(bt); };
        t2.insertBefore(b2, t2.firstChild);
      };
      addPg();
      // Một số trang (vd phiếu kiểm kê) ghi lại tiêu đề bằng JS → gắn lại nút
      if (t2 && window.MutationObserver) new MutationObserver(addPg).observe(t2, { childList: true });
    }
    bar.querySelector('.lw-tb-menu').onclick = function () {
      if (window.matchMedia('(max-width: 900px)').matches) document.body.classList.toggle('nav-open');
      else if (typeof window.toggleSidebar === 'function') window.toggleSidebar();
      else document.body.classList.toggle('nav-collapsed');
    };
    document.body.insertBefore(bar, document.body.firstChild);
    document.body.classList.add('has-topbar');
  }
  // ── Quay lại nhanh ──
  // Trang chi tiết (vd /crm/quotations/18): đích là trang danh sách đang sáng trên menu.
  // Trang danh sách: đích là Trang chủ. Nếu người dùng đi tới từ một trang khác trong hệ thống
  // thì quay lại đúng trang đó (giữ nguyên bộ lọc, trang số…).
  function backTarget(act) {
    var href = act && act.getAttribute('href');
    var label = act ? (act.querySelector('.nav-vi') || act).textContent.trim() : '';
    if (href && href.split('?')[0] !== location.pathname) return { href: href, label: label, detail: true };
    if (!href && /\/\d+(\/|$)/.test(location.pathname)) {
      return { href: location.pathname.replace(/\/\d+(\/.*)?$/, '') || '/home', label: 'danh sách', detail: true };
    }
    return { href: '/home', label: 'Trang chủ', detail: false };
  }
  function goBack(bt) {
    try {
      var r = document.referrer ? new URL(document.referrer) : null;
      if (r && r.origin === location.origin && r.pathname + r.search !== location.pathname + location.search &&
          !/\/(login|logout)/.test(r.pathname) && r.pathname.indexOf(location.pathname.replace(/\/$/, '') + '/') !== 0 &&
          window.history.length > 1) { window.history.back(); return; }   // không quay "xuống" trang con (tránh vòng lặp danh sách ↔ chi tiết)
    } catch (e) {}
    location.href = bt.href;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function start() {
    injectSprite();
    scan(document.body);
    topbar();
    idleWatch();
    if (window.MutationObserver) {
      new MutationObserver(function (muts) {
        for (var i = 0; i < muts.length; i++) {
          var m = muts[i];
          if (m.type === 'characterData') { if (TEST.test(m.target.nodeValue || '')) queue(m.target); continue; }
          for (var j = 0; j < m.addedNodes.length; j++) {
            var a = m.addedNodes[j];
            if (a.nodeType === 3 ? TEST.test(a.nodeValue) : a.nodeType === 1 && a.namespaceURI !== NS) queue(a);
          }
        }
      }).observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  }
  // ── Tự đăng xuất khi không thao tác (khớp WMS_IDLE_TIMEOUT phía máy chủ, mặc định 5 phút) ──
  function idleWatch() {
    if (!document.querySelector('.sidebar')) return;           // chỉ các trang đã đăng nhập
    var LIMIT = (window.LW_IDLE_SECONDS || 300) * 1000, WARN = 60000, KEY = 'lw_last_act';
    var last = Date.now(), dirty = false, lastMark = 0, banner = null;
    function store(v) { try { localStorage.setItem(KEY, String(v)); } catch (e) {} }
    function shared() { try { return +localStorage.getItem(KEY) || 0; } catch (e) { return 0; } }
    function mark() {
      var n = Date.now(); if (n - lastMark < 3000) return;
      lastMark = n; last = n; dirty = true; store(n);
      if (banner) { banner.remove(); banner = null; }
    }
    ['mousedown', 'keydown', 'wheel', 'touchstart', 'scroll'].forEach(function (ev) {
      window.addEventListener(ev, mark, { passive: true, capture: true });
    });
    store(last);
    setInterval(function () {                                   // báo máy chủ là người dùng còn thao tác
      if (!dirty) return; dirty = false;
      fetch('/wms/api/keepalive', { method: 'POST', credentials: 'same-origin' }).catch(function () {});
    }, 60000);
    setInterval(function () {
      var idle = Date.now() - Math.max(last, shared());
      if (idle >= LIMIT) { location.href = '/wms/logout?idle=1'; return; }
      if (idle >= LIMIT - WARN && !banner) {
        banner = document.createElement('div');
        banner.className = 'lw-idle no-print';
        banner.innerHTML = window.lwIcon('clock') + '<span>Bạn sẽ được đăng xuất sau 1 phút do không thao tác.</span><button type="button">Tiếp tục làm việc</button>';
        banner.querySelector('button').onclick = function () { lastMark = 0; mark(); fetch('/wms/api/keepalive', { method: 'POST', credentials: 'same-origin' }); };
        document.body.appendChild(banner);
      }
    }, 10000);
    // API trả 401 do phiên hết hạn → về trang đăng nhập
    if (window.fetch && !window.__lwFetch) {
      window.__lwFetch = true;
      var of = window.fetch;
      window.fetch = function () {
        return of.apply(this, arguments).then(function (r) {
          if (r.status === 401) r.clone().json().then(function (j) { if (j && j.code === 'session_idle') location.href = '/wms/login?expired=1'; }).catch(function () {});
          return r;
        });
      };
    }
  }

  if (document.body) injectSprite();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
