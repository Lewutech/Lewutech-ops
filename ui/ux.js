/* ui/ux.js — Chuẩn hoá thao tác trên mọi trang WMS / CRM / Ticket (12/2026 · đợt UX)
 *
 * 1) Thanh thao tác ở tiêu đề trang (.page-header):
 *    - chỉ 1 nút chính (màu chủ đạo); nút màu khác hiển thị dạng viền (xem theme.css);
 *    - từ 2 nút "+ …" trở lên → gom vào 1 nút "＋ Tạo mới ▾";
 *    - nhiều hơn 3 nút → nút ít dùng và nút Xoá chuyển vào menu "⋯".
 *    Nút được CHUYỂN (không sao chép) nên mọi onclick / ẩn-hiện bằng JS vẫn giữ nguyên.
 *    Trang muốn giữ nguyên thanh nút: thêm data-lw-keep vào khối nút, hoặc class lw-keep cho từng nút.
 * 2) Tiêu đề kiểu "Báo giá / (12)" → "Báo giá (12)" với số đếm dạng nhãn tròn.
 */
(function () {
  'use strict';
  function ic(n, c) { return window.lwIcon ? window.lwIcon(n, c) : ''; }
  function visible(el) { return el.style.display !== 'none' && !el.hidden && getComputedStyle(el).display !== 'none'; }
  function isBtn(el) { return el.nodeType === 1 && el.classList.contains('btn') && !el.classList.contains('lw-keep'); }
  function txt(el) { return (el.textContent || '').replace(/\s+/g, ' ').trim(); }
  function isCreate(el) { return el.hasAttribute('data-lw-create') || /^[+＋]\s*\S/.test(txt(el)); }
  function isDanger(el) {
    return el.classList.contains('btn-danger') || /var\(--red\)/.test(el.getAttribute('style') || '') ||
      /^(\S{0,3}\s*)?(Xóa|Xoá)\b/i.test(txt(el));
  }
  var LOW = /(Excel|Import|^\W*In\b|In tem|Kiểm tra|Hiện cả|Quản lý loại|nghi trùng|Cài đặt|Làm mới)/i;
  function rank(b) {
    if (LOW.test(txt(b))) return 2;
    return b.classList.contains('btn-ghost') ? 1 : 0;
  }
  // Bỏ dấu "+" đầu nhãn khi đã nằm trong menu "Tạo mới"
  function stripPlus(el) {
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3 && /\S/.test(n.nodeValue)) { n.nodeValue = n.nodeValue.replace(/^\s*[+＋]\s*/, ''); return; }
    }
  }

  var openDd = null;
  function closeDd() { if (openDd) { openDd.classList.remove('open'); openDd.querySelector('.btn').setAttribute('aria-expanded', 'false'); openDd = null; } }
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('.lw-dd') : null;
    if (openDd && t !== openDd) closeDd();
    else if (openDd && e.target.closest('.lw-dd-menu')) setTimeout(closeDd, 0);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeDd(); });

  function dropdown(label, cls, title) {
    var w = document.createElement('div');
    w.className = 'lw-dd no-print';
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'btn ' + cls; b.title = title || '';
    b.setAttribute('aria-haspopup', 'menu'); b.setAttribute('aria-expanded', 'false');
    b.innerHTML = label;
    var m = document.createElement('div');
    m.className = 'lw-dd-menu'; m.setAttribute('role', 'menu');
    b.onclick = function (e) {
      e.stopPropagation();
      var was = w.classList.contains('open');
      closeDd();
      if (!was) { w.classList.add('open'); b.setAttribute('aria-expanded', 'true'); openDd = w; }
    };
    w.appendChild(b); w.appendChild(m);
    return { wrap: w, menu: m, btn: b };
  }

  function actionBar(box) {
    if (box.__lwAb || box.hasAttribute('data-lw-keep')) return;
    box.__lwAb = true;
    var all = [].filter.call(box.children, isBtn);
    var vis = all.filter(visible);
    // Chỉ 1 nút chính: nếu chưa có nút màu chủ đạo, nâng nút "+ …" đầu tiên lên làm nút chính
    var prim = vis.filter(function (b) { return b.classList.contains('btn-primary'); });
    if (!prim.length) {
      var p = vis.filter(isCreate)[0] || vis.filter(function (b) {
        return /btn-(success|teal|warning|purple)/.test(b.className) && !isDanger(b);
      })[0];
      if (p) { p.classList.remove('btn-success', 'btn-teal', 'btn-warning', 'btn-purple'); p.classList.add('btn-primary'); prim = [p]; }
    }
    if (vis.length < 4) {
      var anc = vis.length ? vis[vis.length - 1].nextSibling : null;
      prim.forEach(function (el) { if (el.parentNode === box) box.insertBefore(el, anc && anc.parentNode === box ? anc : null); });
      return;
    }

    var creates = vis.filter(isCreate);
    var rest = vis.filter(function (b) { return creates.indexOf(b) < 0; });
    var anchor = vis[vis.length - 1].nextSibling;
    var pieces = [];
    if (creates.length >= 2) {
      var dd = dropdown(ic('plus') + '<span>Tạo mới</span>' + ic('chevron-down', 'lw-caret'), 'btn-primary', 'Tạo mới');
      creates.forEach(function (b) {
        stripPlus(b);
        b.classList.remove('btn-primary', 'btn-success', 'btn-warning', 'btn-teal', 'btn-purple');
        b.setAttribute('role', 'menuitem');
        dd.menu.appendChild(b);
      });
      pieces.push(dd.wrap);
    } else {
      // 1 nút tạo: giữ nguyên, là nút chính
      creates.forEach(function (b) { pieces.push(b); });
    }
    // Nút còn lại: tối đa 2 nút (không phải Xoá) giữ ngoài thanh; phần dư + Xoá vào menu "⋯"
    // Ưu tiên giữ ngoài thanh: nút nghiệp vụ có màu > nút viền > tiện ích (Excel, import, in, cài đặt…)
    var keepN = 2, kept = [], more = [], danger = [];
    var cand = rest.filter(function (b) { if (isDanger(b)) { danger.push(b); return false; } return true; });
    var ranked = cand.slice().sort(function (a, b) { return rank(a) - rank(b) || cand.indexOf(a) - cand.indexOf(b); });
    var keepSet = ranked.slice(0, keepN);
    cand.forEach(function (b) { (keepSet.indexOf(b) >= 0 ? kept : more).push(b); });
    if (more.length + danger.length) {
      var mm = dropdown(ic('ellipsis'), 'btn-ghost lw-more', 'Thao tác khác');
      mm.btn.setAttribute('aria-label', 'Thao tác khác');
      more.forEach(function (b) { b.setAttribute('role', 'menuitem'); mm.menu.appendChild(b); });
      if (more.length && danger.length) { var s = document.createElement('div'); s.className = 'lw-dd-sep'; mm.menu.appendChild(s); }
      danger.forEach(function (b) { b.classList.add('lw-danger'); b.setAttribute('role', 'menuitem'); mm.menu.appendChild(b); });
      // Thứ tự hiển thị: [nút phụ…] [⋯] [Tạo mới / nút chính]
      kept.forEach(function (b) { box.insertBefore(b, anchor && anchor.parentNode === box ? anchor : null); });
      box.insertBefore(mm.wrap, anchor && anchor.parentNode === box ? anchor : null);
    } else {
      kept.forEach(function (b) { box.insertBefore(b, anchor && anchor.parentNode === box ? anchor : null); });
    }
    pieces.forEach(function (el) { box.insertBefore(el, anchor && anchor.parentNode === box ? anchor : null); });
    // Nút chính luôn đứng cuối thanh (vị trí mắt người dùng tìm đến đầu tiên)
    [].filter.call(box.children, function (el) { return el.classList.contains('btn-primary') && visible(el); })
      .forEach(function (el) { box.insertBefore(el, anchor && anchor.parentNode === box ? anchor : null); });
  }

  function titleCount(t) {
    if (t.__lwTc) return; t.__lwTc = true;
    [].forEach.call(t.children, function (s) {
      if (s.tagName !== 'SPAN' || s.className) return;
      var v = txt(s);
      var m = v.match(/^\/\s*\((\d[\d.,]*)\)$/);
      if (m) { s.className = 'lw-count'; s.textContent = m[1]; s.title = 'Số dòng'; return; }
      if (/^\/\s*/.test(v) && s.childNodes.length === 1 && s.firstChild.nodeType === 3) {
        var m2 = v.match(/^\/\s*(.*?)\s*\((\d[\d.,]*)\)$/);
        if (m2) {
          s.textContent = m2[1] ? '· ' + m2[1] : '';
          var c = document.createElement('span'); c.className = 'lw-count'; c.textContent = m2[2];
          t.insertBefore(c, s.nextSibling);
        } else s.textContent = '· ' + v.replace(/^\/\s*/, '');
      }
    });
  }

  function run() {
    [].forEach.call(document.querySelectorAll('.page-header'), function (h) {
      var t = h.querySelector('.page-title'); if (t) titleCount(t);
      var box = h.lastElementChild;
      if (box && !box.classList.contains('page-title') && box.querySelector(':scope > .btn')) actionBar(box);
    });
  }
  // ── Số việc chờ cạnh mục menu (GET /wms/api/worklist, lwt/system/worklist.py) ──
  function navBadges() {
    var sb = document.getElementById('lwSidebar');
    if (!sb || !window.fetch) return;
    fetch('/wms/api/worklist', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.ok) return;
      window.LW_WORKLIST = j.items || [];
      [].forEach.call(sb.querySelectorAll('.nav-badge'), function (b) { b.remove(); });
      var nav = j.nav || {};
      Object.keys(nav).forEach(function (href) {
        var a = sb.querySelector('a.nav-item[href="' + href.replace(/"/g, '') + '"]');
        if (!a || !nav[href]) return;
        var b = document.createElement('span');
        b.className = 'nav-badge'; b.textContent = nav[href] > 99 ? '99+' : nav[href];
        b.title = (j.items || []).filter(function (it) { return it.nav === href && it.count; })
          .map(function (it) { return it.label + ': ' + it.count; }).join('\n');
        a.appendChild(b);
      });
      // Nhóm đang thu gọn: hiện tổng số việc ở tiêu đề nhóm
      [].forEach.call(sb.querySelectorAll('.nav-section'), function (sec) {
        var n = 0;
        for (var el = sec.nextElementSibling; el && !el.classList.contains('nav-section'); el = el.nextElementSibling) {
          var bb = el.querySelector && el.querySelector('.nav-badge');
          if (bb) n += parseInt(bb.textContent, 10) || 0;
        }
        var old = sec.querySelector('.nav-sec-badge'); if (old) old.remove();
        if (n) { var s = document.createElement('span'); s.className = 'nav-sec-badge'; s.textContent = n > 99 ? '99+' : n; sec.insertBefore(s, sec.lastElementChild); }
      });
    }).catch(function () {});
  }
  function startBadges() { navBadges(); setInterval(function () { if (!document.hidden) navBadges(); }, 120000); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startBadges); else startBadges();

  // ── Mở nhanh từ liên kết (vd Trang chủ › Tạo nhanh): ?open=<id hộp thoại> hoặc ?do=show<Tên>() ──
  function quickOpen() {
    try {
      var u = new URL(location.href), op = u.searchParams.get('open'), fn = u.searchParams.get('do'), done = false;
      if (op && /^m[A-Z]\w{1,40}$/.test(op)) {
        var m = document.getElementById(op);
        if (m && m.classList.contains('modal-overlay')) { if (typeof window.showM === 'function') window.showM(op); else m.classList.add('show'); done = true; }
      }
      if (fn && /^show[A-Z]\w{1,40}$/.test(fn) && typeof window[fn] === 'function') { window[fn](); done = true; }
      if (op || fn) { u.searchParams.delete('open'); u.searchParams.delete('do'); history.replaceState(null, '', u.pathname + (u.search || '') + u.hash); }
      return done;
    } catch (e) { return false; }
  }
  // ── Ghi nhớ trang mở gần đây (Trang chủ › Mở gần đây), lưu trên trình duyệt này ──
  function remember() {
    try {
      var a = document.querySelector('#lwSidebar .nav-item.active');
      if (!a || a.getAttribute('href') === '/home') return;
      var lb = (a.querySelector('.nav-vi') || a).textContent.trim();
      var pt = document.querySelector('.page-header .page-title');
      var href = a.getAttribute('href'), det = '';
      if (/\/\d+(\/|$)/.test(location.pathname) && pt) {   // trang chi tiết: ghi cả mã / tên chứng từ
        for (var n = pt.firstChild; n && !det; n = n.nextSibling) if (n.nodeType === 3) det = n.nodeValue.trim();
        det = det || pt.textContent.trim();
        href = location.pathname;
      }
      var ic = (a.querySelector('use') || { getAttribute: function () { return ''; } }).getAttribute('href') || '';
      var it = { h: href, l: det ? lb + ' · ' + det.slice(0, 60) : lb, i: ic.replace('#i-', '') };
      var r = JSON.parse(localStorage.getItem('lwRecent') || '[]').filter(function (x) { return x.h !== it.h; });
      r.unshift(it); localStorage.setItem('lwRecent', JSON.stringify(r.slice(0, 10)));
    } catch (e) {}
  }
  function boot() { remember(); setTimeout(quickOpen, 0); }
  if (document.readyState === 'complete') boot(); else window.addEventListener('load', boot);

  // ── Nút Trao đổi nội bộ trên thanh tiêu đề + số tin chưa đọc (lwt/system/chat.py) ──
  var chatLast = -1, baseTitle = document.title;
  function chatButton() {
    if (document.getElementById('chatBtn') || !document.querySelector('.lw-topbar')) return null;
    var w = document.createElement('div'); w.id = 'chatBtn'; w.className = 'no-print';
    w.innerHTML = '<a href="/chat" title="Trao đổi nội bộ (Ctrl + bấm: mở toàn trang)" aria-label="Trao đổi nội bộ">' + ic('message-circle') + '<span class="cb-n" hidden></span></a>';
    // Bấm: mở / thu nhỏ cửa sổ chat nổi ngay trên trang đang làm; Ctrl / ⌘ + bấm: mở trang chat đầy đủ
    w.querySelector('a').addEventListener('click', function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || !window.LWChat) return;
      e.preventDefault();
      if (window.LWChat.enabled()) window.LWChat.toggle();
      else if (location.pathname === '/chat' && typeof window.chtMinimize === 'function') window.chtMinimize(true);   // trang chat đầy đủ → thu nhỏ
    });
    document.body.appendChild(w);
    return w;
  }
  function chatBadge() {
    if (!window.fetch || !document.getElementById('lwSidebar') && !document.querySelector('.lw-topbar')) return;
    var w = document.getElementById('chatBtn') || chatButton();
    fetch('/chat/api/unread', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.ok) return;
      var n = j.unread || 0, txt = n > 99 ? '99+' : String(n);
      if (w) { var b = w.querySelector('.cb-n'); b.hidden = !n; b.textContent = txt; }
      var a = document.querySelector('#lwSidebar a.nav-item[href="/chat"]');
      if (a) {
        var nb = a.querySelector('.nav-badge');
        if (n) { if (!nb) { nb = document.createElement('span'); nb.className = 'nav-badge'; a.appendChild(nb); } nb.textContent = txt; }
        else if (nb) nb.remove();
      }
      document.title = (n ? '(' + txt + ') ' : '') + baseTitle;
      if (window.LWChat && window.LWChat.onUnread) window.LWChat.onUnread(j);   // cửa sổ chat nổi tự hiện khi có tin mới
      else if (chatLast >= 0 && j.last_id > chatLast && n && location.pathname !== '/chat' && typeof window.toast === 'function')
        window.toast('💬 Bạn có tin nhắn mới (' + txt + ' chưa đọc) — mở Trao đổi nội bộ', 'info');
      chatLast = j.last_id || 0;
    }).catch(function () {});
  }
  window.lwChatBadge = chatBadge;
  function startChat() { chatBadge(); setInterval(function () { if (!document.hidden) chatBadge(); }, 15000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) chatBadge(); }); }
  if (document.readyState === 'complete') setTimeout(startChat, 300); else window.addEventListener('load', function () { setTimeout(startChat, 300); });

  window.lwActionBars = run;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();
