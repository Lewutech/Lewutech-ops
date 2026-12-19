/* ui/chat_widget.js — Trao đổi nội bộ: cửa sổ chat nổi ở mọi trang + tag tên (@) dùng chung (12/2026).
 *
 * window.LWChat:
 *   esc / fmtBody(msg, members)   hiển thị nội dung tin: chống chèn mã, link bấm được, tô sáng @tên được tag
 *   attachMention(textarea, getMembers, allowAll) → { ids(), reset() }   gõ @ để chọn người trong cuộc trò chuyện
 *   toggle() / open(roomId) / minimize() / close()                        điều khiển cửa sổ nổi
 *   onUnread(json)                                                        ui/ux.js gọi mỗi lần hỏi số tin chưa đọc
 * Cửa sổ nổi (góc phải dưới): Đóng · Thu nhỏ (thanh nhỏ có số tin chưa đọc) · Mở. Trạng thái + cuộc trò chuyện đang mở
 * lưu ở localStorage nên khi chuyển trang cửa sổ vẫn giữ nguyên. Bản nháp từng cuộc trò chuyện lưu sessionStorage.
 * Trang /chat (toàn màn hình) không hiện cửa sổ nổi.
 */
(function () {
  'use strict';
  var L = window.LWChat = window.LWChat || {};
  var ROLE_VN = { admin: 'Quản trị', director: 'Ban Giám đốc', sales: 'Kinh doanh', sales_manager: 'Quản lý KD', warehouse_central: 'Thủ kho tổng',
    warehouse_branch: 'Thủ kho chi nhánh', coordinator: 'Điều phối', technician: 'Kỹ thuật viên', team_leader: 'Trưởng nhóm KT', noc: 'NOC', rma: 'RMA',
    accountant: 'Kế toán', viewer: 'Chỉ xem' };
  L.ROLE_VN = ROLE_VN;
  var COLORS = ['#1D5FD1', '#12804A', '#B54708', '#0E7090', '#5B3FD1', '#C8322D', '#7A5AF8', '#0086C9', '#C11574', '#4E5BA6'];

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function norm(s) { return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase(); }
  function col(k) { var h = 0; String(k).split('').forEach(function (c) { h = (h * 31 + c.charCodeAt(0)) >>> 0; }); return COLORS[h % COLORS.length]; }
  function initials(n) { var p = String(n || '?').trim().split(/\s+/); return ((p.length > 1 ? p[p.length - 2][0] : '') + (p[p.length - 1][0] || '')).toUpperCase(); }
  function ic(n) { return '<svg class="ic"><use href="#i-' + n + '"/></svg>'; }
  L.esc = esc; L.norm = norm; L.col = col; L.initials = initials;
  L.av = function (name, key, group, sm) {
    return '<span class="cht-av' + (group ? ' g' : '') + (sm ? ' sm' : '') + '" style="background:' + col(key) + '">' + (group ? ic('users') : esc(initials(name))) + '</span>';
  };

  /* Nội dung tin: link + @tên được tag */
  L.fmtBody = function (m, members) {
    var html = esc(m.body || '').replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    var names = [];
    if (m.mentions === 'all') names.push('Tất cả');
    else if (m.mentions && m.mentions.length) (members || []).forEach(function (u) { if (m.mentions.indexOf(u.id) >= 0) names.push(u.name); });
    if (m.mentions === 'all') (members || []).forEach(function (u) { names.push(u.name); });
    names.sort(function (a, b) { return b.length - a.length; }).forEach(function (n) {
      var t = esc('@' + n), re = new RegExp(t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g');
      html = html.replace(re, '<span class="cht-at">' + t + '</span>');
    });
    return html;
  };

  /* ── Cảm xúc (react) + trả lời có trích dẫn: dùng chung trang /chat và cửa sổ nổi ── */
  L.EMOJIS = ['👍', '❤️', '😂', '😮', '😢', '🙏', '✅'];
  L.rxHtml = function (m) {
    if (!m.reactions || !m.reactions.length || m.deleted) return '';
    return '<span class="cht-rxs">' + m.reactions.map(function (r) {
      return '<button type="button" class="cht-rx' + (r.me ? ' me' : '') + '" data-mid="' + m.id + '" data-e="' + esc(r.e) + '" title="' +
        esc(r.names.join(', ')) + (r.me ? ' — bấm để bỏ' : ' — bấm để thả cùng') + '">' + r.e + (r.n > 1 ? '<b>' + r.n + '</b>' : '') + '</button>';
    }).join('') + '</span>';
  };
  L.quoteHtml = function (m) {
    if (!m.reply || m.deleted) return '';
    return '<span class="rp" data-jump="' + m.reply.id + '" title="Bấm để xem tin gốc">' + ic('quote') +
      '<b>' + esc(m.reply.sender) + '</b><span>' + esc(m.reply.body) + '</span></span>';
  };
  /* Bảng chọn emoji nổi cạnh nút */
  var rxPop = null;
  function closeRxPop() { if (rxPop) { rxPop.remove(); rxPop = null; } }
  document.addEventListener('mousedown', function (e) { if (rxPop && !rxPop.contains(e.target)) closeRxPop(); }, true);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeRxPop(); });
  L.pickEmoji = function (anchor, cb) {
    closeRxPop();
    rxPop = document.createElement('div'); rxPop.className = 'cht-rxpop';
    rxPop.innerHTML = L.EMOJIS.map(function (e) { return '<button type="button" data-e="' + e + '" title="Thả ' + e + '">' + e + '</button>'; }).join('');
    document.body.appendChild(rxPop);
    var r = anchor.getBoundingClientRect(), w = rxPop.offsetWidth, h = rxPop.offsetHeight;
    rxPop.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
    rxPop.style.top = (r.top - h - 6 < 8 ? r.bottom + 6 : r.top - h - 6) + 'px';
    [].forEach.call(rxPop.querySelectorAll('button'), function (b) { b.onclick = function () { var e = b.dataset.e; closeRxPop(); cb(e); }; });
  };
  /* Bấm thả / bỏ cảm xúc → cập nhật m.reactions; trả về Promise(rx_ver) */
  L.react = function (m, emoji) {
    return fetch('/chat/api/messages/' + m.id + '/react', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ emoji: emoji }) }).then(function (r) { return r.json(); }).then(function (j) {
      if (!j.ok) { alert(j.error || 'Không thả cảm xúc được'); return null; }
      m.reactions = j.reactions; return j.rx_ver;
    });
  };
  /* Bấm đoạn trích → cuộn tới tin gốc và nháy sáng */
  L.jumpTo = function (box, id) {
    var el = box.querySelector('[data-id="' + id + '"]');
    if (!el) { if (typeof window.toast === 'function') window.toast('Tin gốc nằm ở đoạn cũ hơn — bấm "Xem tin cũ hơn" ở đầu cuộc trò chuyện', 'info'); return; }
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    el.classList.remove('cht-flash'); void el.offsetWidth; el.classList.add('cht-flash');
  };

  /* Gõ @ để tag người trong cuộc trò chuyện */
  L.attachMention = function (ta, getMembers, allowAll) {
    var host = ta.parentNode, box = document.createElement('div');
    box.className = 'cht-mpop'; box.hidden = true; box.setAttribute('role', 'listbox');
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    host.appendChild(box);
    var picked = {}, items = [], act = 0, start = -1;
    function close() { box.hidden = true; items = []; }
    function render() {
      box.innerHTML = '<div class="h">Nhắc đến (Enter để chọn)</div>' + items.map(function (it, i) {
        return '<button type="button" data-i="' + i + '" class="' + (i === act ? 'on' : '') + '">' +
          (it.id === 'all' ? '<span class="cht-av sm g" style="background:var(--accent)">' + ic('users') + '</span>' : L.av(it.name, 'u' + it.id, false, true)) +
          '<span><b>' + esc(it.name) + '</b><small>' + esc(it.sub || '') + '</small></span></button>';
      }).join('');
      box.hidden = false;
      [].forEach.call(box.querySelectorAll('button'), function (b) {
        b.onmousedown = function (e) { e.preventDefault(); choose(+b.dataset.i); };
      });
    }
    function query() {
      var v = ta.value.slice(0, ta.selectionStart), m = v.match(/(?:^|\s)@([^\s@]{0,30})$/);
      if (!m) { close(); return; }
      start = ta.selectionStart - m[1].length - 1;
      var q = norm(m[1]), rq = m[1].toLowerCase(), list = [];
      if (allowAll && allowAll()) list.push({ id: 'all', name: 'Tất cả', sub: 'Nhắc mọi thành viên nhóm' });
      (getMembers() || []).forEach(function (u) { list.push({ id: u.id, name: u.name, sub: ROLE_VN[u.user_role] || u.user_role || '' }); });
      // Xếp hạng: khớp đúng dấu trước (gõ "thủ" ưu tiên "Thủ kho" hơn "Kỹ thuật viên"), đầu tên trước đầu từ
      function score(it) {
        var raw = it.name.toLowerCase(), n = norm(it.name);
        if (!q) return 0;
        if (raw.indexOf(rq) === 0) return 0;
        if (raw.split(/\s+/).some(function (w) { return w.indexOf(rq) === 0; })) return 1;
        if (n.indexOf(q) === 0) return 2;
        if (n.split(/\s+/).some(function (w) { return w.indexOf(q) === 0; })) return 3;
        return 9;
      }
      items = list.map(function (it, i) { return { it: it, s: score(it), i: i }; }).filter(function (x) { return x.s < 9; })
        .sort(function (a, b) { return a.s - b.s || a.i - b.i; }).map(function (x) { return x.it; }).slice(0, 8);
      if (!items.length) { close(); return; }
      act = 0; render();
    }
    function choose(i) {
      var it = items[i]; if (!it) return;
      var before = ta.value.slice(0, start), after = ta.value.slice(ta.selectionStart), ins = '@' + it.name + ' ';
      ta.value = before + ins + after;
      var pos = before.length + ins.length; ta.setSelectionRange(pos, pos);
      picked[it.name] = it.id; close();
      ta.dispatchEvent(new Event('input')); ta.focus();
    }
    ta.addEventListener('input', query);
    ta.addEventListener('click', query);
    ta.addEventListener('blur', function () { setTimeout(close, 150); });
    ta.addEventListener('keydown', function (e) {
      if (box.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { act = (act + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length; render(); }
      else if (e.key === 'Enter' || e.key === 'Tab') choose(act);
      else if (e.key === 'Escape') close();
      else return;
      e.preventDefault(); e.stopImmediatePropagation();
    }, true);
    return {
      ids: function () {
        var out = [];
        Object.keys(picked).forEach(function (n) { if (ta.value.indexOf('@' + n) >= 0) out.push(picked[n]); });
        return out;
      },
      reset: function () { picked = {}; close(); }
    };
  };

  /* ═════════════ Cửa sổ chat nổi ═════════════ */
  var KEY = 'lwcw', W = null, st = { s: 'closed', room: 0 }, ME = null, rooms = [], cur = null, msgs = [], lastId = 0,
    mention = null, pend = null, replyTo = null, rxVer = 0, tRooms = null, tMsgs = null, seenLast = -1, users = null, sending = false, latest = null;
  try { st = Object.assign(st, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) {}
  function save() { try { localStorage.setItem(KEY, JSON.stringify({ s: st.s, room: st.room, seen: seenLast })); } catch (e) {} }
  try { seenLast = JSON.parse(localStorage.getItem(KEY) || '{}').seen; if (seenLast == null) seenLast = -1; } catch (e) {}
  function RO() { return document.body && document.body.dataset.readonly === '1'; }
  function enabled() { return location.pathname !== '/chat' && !!document.getElementById('lwSidebar'); }
  function $(s) { return W && W.querySelector(s); }
  function J(url, body) {
    var o = { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: {} };
    if (body instanceof FormData) o.body = body; else if (body) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
    return fetch(url, o).then(function (r) { return r.json().catch(function () { return { ok: false }; }); }).catch(function () { return { ok: false }; });
  }
  function hm(s) { var d = new Date(String(s).replace(' ', 'T')); return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }); }
  function shortTime(s) {
    if (!s) return ''; var d = new Date(s.replace(' ', 'T')), n = new Date();
    if (d.toDateString() === n.toDateString()) return hm(s);
    return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
  }
  function draftKey() { return 'lwcw_d_' + (cur ? cur.id : 0); }

  function build() {
    W = document.createElement('div'); W.id = 'lwcw'; W.className = 'lwcw no-print';
    W.innerHTML =
      '<button type="button" class="lwcw-bar" title="Mở cửa sổ chat">' + ic('message-circle') +
        '<span class="t"><b>Trao đổi nội bộ</b><small class="pv"></small></span><span class="n" hidden></span>' +
        '<span class="x" title="Đóng" role="button">' + ic('x') + '</span></button>' +
      '<div class="lwcw-panel" role="dialog" aria-label="Trao đổi nội bộ">' +
        '<div class="lwcw-h"><button type="button" class="lwcw-ib bk" title="Danh sách">' + ic('arrow-left') + '</button>' +
          '<span class="av"></span><span class="tt"><b>Trao đổi nội bộ</b><small></small></span>' +
          '<a class="lwcw-ib fs" href="/chat" title="Mở toàn trang (tạo nhóm, thành viên…)">' + ic('external-link') + '</a>' +
          '<button type="button" class="lwcw-ib mn" title="Thu nhỏ">' + ic('chevron-down') + '</button>' +
          '<button type="button" class="lwcw-ib cl" title="Đóng">' + ic('x') + '</button></div>' +
        '<div class="lwcw-list"><div class="lwcw-q"><input type="search" placeholder="Tìm cuộc trò chuyện hoặc người để nhắn…"></div><div class="lwcw-rooms"></div></div>' +
        '<div class="lwcw-conv"><div class="lwcw-msgs"></div>' +
          '<div class="lwcw-reply" hidden>' + ic('reply') + '<span></span><button type="button" title="Bỏ trả lời">' + ic('x') + '</button></div>' +
          '<div class="lwcw-pend" hidden><span></span><button type="button" title="Bỏ tệp">' + ic('x') + '</button></div>' +
          '<div class="lwcw-in"><button type="button" class="lwcw-ib at" title="Đính kèm tệp">' + ic('paperclip') + '</button>' +
          '<input type="file" hidden><textarea rows="1" maxlength="4000" placeholder="Nhập tin… (@ để nhắc tên)"></textarea>' +
          '<button type="button" class="lwcw-send" title="Gửi (Enter)">' + ic('send') + '</button></div></div>' +
      '</div>';
    document.body.appendChild(W);
    $('.lwcw-bar').onclick = function (e) { if (e.target.closest('.x')) { setState('closed'); return; } setState('open'); };
    $('.mn').onclick = function () { setState('min'); };
    $('.cl').onclick = function () { setState('closed'); };
    $('.bk').onclick = function () { cur = null; st.room = 0; save(); showList(); };
    $('.lwcw-q input').oninput = renderRooms;
    var ta = $('textarea');
    mention = L.attachMention(ta, function () { return cur ? cur.members.filter(function (m) { return m.id !== ME; }) : []; },
      function () { return cur && cur.kind === 'group'; });
    ta.addEventListener('input', function () {
      ta.style.height = 'auto'; ta.style.height = Math.min(110, ta.scrollHeight) + 'px';
      try { sessionStorage.setItem(draftKey(), ta.value); } catch (e) {}
    });
    ta.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    ta.addEventListener('paste', function (e) {
      var it = [].slice.call((e.clipboardData || {}).items || []).filter(function (i) { return i.kind === 'file'; })[0];
      if (it) { e.preventDefault(); var f = it.getAsFile(); pick(new File([f], 'anh-' + Date.now() + '.png', { type: f.type })); }
    });
    $('.at').onclick = function () { $('input[type=file]').click(); };
    $('input[type=file]').onchange = function () { pick(this.files[0]); };
    $('.lwcw-pend button').onclick = function () { pick(null); };
    $('.lwcw-send').onclick = send;
    $('.lwcw-reply button').onclick = function () { setReply(null); };
    // Tin nhắn: 😊 thả cảm xúc, ↩ trả lời, bấm chip cảm xúc, bấm đoạn trích → tin gốc; chạm tin (điện thoại) → hiện nút
    $('.lwcw-msgs').addEventListener('click', function (e) {
      var t = e.target.closest('.cht-rx,.rxb,.rpb,.rp[data-jump]');
      if (!t) {
        var b = e.target.closest('.cht-b');
        [].forEach.call(W.querySelectorAll('.cht-b.tap'), function (x) { if (x !== b) x.classList.remove('tap'); });
        if (b && !e.target.closest('a')) b.classList.toggle('tap');
        return;
      }
      if (t.matches('.rp')) { L.jumpTo($('.lwcw-msgs'), +t.dataset.jump); return; }
      var m = msgs.filter(function (x) { return x.id === +t.dataset.mid; })[0]; if (!m) return;
      if (t.matches('.rpb')) { setReply(m); return; }
      var go = function (em) { L.react(m, em).then(function (v) { if (v != null) { rxVer = v; render(); } }); };
      if (t.matches('.cht-rx')) go(t.dataset.e); else L.pickEmoji(t, go);
    });
  }
  function setReply(m) {
    replyTo = m ? m.id : null;
    var b = $('.lwcw-reply'); b.hidden = !m;
    if (m) { b.querySelector('span').textContent = 'Trả lời ' + (m.sender || '') + ': ' + (m.body || m.file_name || ''); $('textarea').focus(); }
  }
  function pick(f) {
    if (f && f.size > 20 * 1024 * 1024) { alert('Tệp tối đa 20 MB'); return; }
    pend = f || null; var p = $('.lwcw-pend'); p.hidden = !pend;
    if (pend) p.querySelector('span').textContent = '📎 ' + pend.name; else $('input[type=file]').value = '';
  }

  function setState(s) {
    if (!enabled()) { if (s === 'open') location.href = '/chat' + (st.room ? '?room=' + st.room : ''); return; }
    if (!W) build();
    st.s = s; save();
    W.className = 'lwcw no-print is-' + s;
    clearInterval(tRooms); clearInterval(tMsgs);
    if (s === 'open') {
      if (st.room) openRoom(st.room); else showList();
      tRooms = setInterval(function () { if (!document.hidden) loadRooms(); }, 8000);
      tMsgs = setInterval(function () { if (!document.hidden && cur) pollMsgs(); }, 3000);
    }
    updateBar();
  }
  L.toggle = function () { setState(st.s === 'open' ? 'min' : 'open'); };
  L.open = function (room) { st.room = room || st.room; setState('open'); };
  L.minimize = function () { setState('min'); };
  L.close = function () { setState('closed'); };
  L.enabled = enabled;
  /* Trang chat đầy đủ → "Thu nhỏ": lưu cuộc trò chuyện đang mở, quay về trang làm việc trước đó,
     chat tiếp tục ở thanh thu nhỏ / cửa sổ nổi. */
  L.minimizeFrom = function (room, open) {
    st.s = open ? 'open' : 'min'; if (room) st.room = room; save();
    try {
      var u = document.referrer ? new URL(document.referrer) : null;
      if (u && u.origin === location.origin && u.pathname !== '/chat' && !/\/(login|logout)/.test(u.pathname)) { location.href = u.pathname + u.search + u.hash; return; }
    } catch (e) {}
    location.href = '/home';
  };
  // Quay lại trang cũ bằng nút Back của trình duyệt (trang lấy từ bộ nhớ đệm) → áp lại trạng thái mới nhất
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted || !enabled()) return;
    try { var s2 = JSON.parse(localStorage.getItem(KEY) || '{}'); st.s = s2.s || 'closed'; st.room = s2.room || 0; } catch (x) {}
    if (!W) build();
    setState(st.s);
  });

  function loadRooms() {
    return J('/chat/api/rooms').then(function (j) {
      if (!j.ok) return; ME = j.me; rooms = j.rooms || []; if (!cur) renderRooms();
    });
  }
  function showList() {
    W.classList.remove('in-conv');
    $('.av').innerHTML = ''; $('.tt b').textContent = 'Trao đổi nội bộ'; $('.tt small').textContent = '';
    $('.fs').href = '/chat';
    loadRooms();
  }
  function renderRooms() {
    var q = norm($('.lwcw-q input').value.trim()), box = $('.lwcw-rooms');
    var list = rooms.filter(function (r) { return !q || norm(r.title + ' ' + r.last).indexOf(q) >= 0; });
    var h = list.map(function (r) {
      return '<button type="button" class="lwcw-room' + (r.unread ? ' unread' : '') + '" data-id="' + r.id + '">' +
        L.av(r.title, r.kind === 'group' ? 'g' + r.id : 'u' + (r.peer_id || r.id), r.kind === 'group') +
        '<span class="m"><span class="r1"><b>' + esc(r.title) + '</b><i>' + shortTime(r.last_at) + '</i></span>' +
        '<span class="r2"><span>' + esc(r.last || (r.kind === 'group' ? r.n_members + ' thành viên' : '')) + '</span>' +
        (r.mention_unread ? '<em class="at" title="Có người nhắc đến bạn">@</em>' : '') +
        (r.unread ? '<em>' + (r.unread > 99 ? '99+' : r.unread) + '</em>' : '') + '</span></span></button>';
    }).join('');
    if (q && q.length >= 2) {   // gợi ý nhắn riêng người chưa có cuộc trò chuyện
      if (!users) { J('/chat/api/users').then(function (j) { users = j.users || []; renderRooms(); }); }
      else {
        var have = {}; rooms.forEach(function (r) { if (r.peer_id) have[r.peer_id] = 1; });
        users.filter(function (u) { return u.id !== ME && !have[u.id] && norm(u.name + ' ' + u.username).indexOf(q) >= 0; }).slice(0, 5).forEach(function (u) {
          h += '<button type="button" class="lwcw-room" data-user="' + u.id + '">' + L.av(u.name, 'u' + u.id) +
            '<span class="m"><span class="r1"><b>' + esc(u.name) + '</b></span><span class="r2"><span>Nhắn riêng · ' + esc(ROLE_VN[u.role] || u.role) + '</span></span></span></button>';
        });
      }
    }
    box.innerHTML = h || '<div class="lwcw-e">' + (rooms.length ? 'Không tìm thấy' : 'Chưa có cuộc trò chuyện. Gõ tên đồng nghiệp để nhắn riêng, hoặc mở toàn trang để tạo nhóm.') + '</div>';
    [].forEach.call(box.querySelectorAll('.lwcw-room'), function (b) {
      b.onclick = function () {
        if (b.dataset.user) J('/chat/api/direct', { user_id: +b.dataset.user }).then(function (j) { if (j.ok) { loadRooms(); openRoom(j.room_id); } });
        else openRoom(+b.dataset.id);
      };
    });
  }
  function openRoom(id) {
    J('/chat/api/rooms/' + id).then(function (j) {
      if (!j.ok) { st.room = 0; save(); showList(); return; }
      cur = j.room; ME = j.me; st.room = id; save(); msgs = []; lastId = 0; pick(null); mention.reset(); setReply(null);
      W.classList.add('in-conv');
      var peer = cur.members.filter(function (m) { return m.id !== ME; })[0] || {};
      $('.av').innerHTML = L.av(cur.title, cur.kind === 'group' ? 'g' + id : 'u' + (peer.id || id), cur.kind === 'group', true);
      $('.tt b').textContent = cur.title;
      $('.tt small').textContent = cur.kind === 'group' ? cur.members.length + ' thành viên' : (ROLE_VN[peer.user_role] || '');
      $('.fs').href = '/chat?room=' + id;
      var ta = $('textarea'); try { ta.value = sessionStorage.getItem(draftKey()) || ''; } catch (e) { ta.value = ''; }
      J('/chat/api/rooms/' + id + '/messages?limit=40').then(function (m) {
        if (!m.ok || !cur || cur.id !== id) return;
        msgs = m.messages; rxVer = m.rx_ver || 0; if (msgs.length) lastId = msgs[msgs.length - 1].id;
        render(true); markRead();
        if (window.innerWidth > 640) ta.focus();
      });
    });
  }
  function render(bottom) {
    var box = $('.lwcw-msgs'), near = box.scrollHeight - box.scrollTop - box.clientHeight < 60, h = '', prev = null, day = '';
    msgs.forEach(function (m) {
      var d = new Date(m.created_at.replace(' ', 'T')), dk = d.toDateString();
      if (dk !== day) { h += '<div class="cht-day"><span>' + d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' }) + '</span></div>'; day = dk; prev = null; }
      if (m.kind === 'system') { h += '<div class="cht-sys">' + esc(m.body) + '</div>'; prev = null; return; }
      var mine = m.user_id === ME, same = prev && prev.user_id === m.user_id;
      var inner = m.deleted ? 'Tin nhắn đã được thu hồi' :
        L.quoteHtml(m) +
        (m.file_url ? (m.is_image ? '<a href="' + m.file_url + '" target="_blank"><img src="' + m.file_url + '" alt="" loading="lazy"></a>'
          : '<a class="cht-file" href="' + m.file_url + '?dl=1">' + ic('file-text') + '<span>' + esc(m.file_name) + '</span></a>') : '') +
        L.fmtBody(m, cur.members);
      var acts = m.deleted || RO() ? '' : '<span class="cht-acts"><button type="button" class="rxb" data-mid="' + m.id + '" title="Thả cảm xúc">' + ic('smile-plus') +
        '</button><button type="button" class="rpb" data-mid="' + m.id + '" title="Trả lời (trích dẫn)">' + ic('reply') + '</button></span>';
      h += '<div class="cht-row' + (mine ? ' me' : '') + '" data-id="' + m.id + '"><div class="cht-b' + (m.deleted ? ' del' : '') + (m.mention_me ? ' ment' : '') + '">' + acts +
        (!mine && !same && cur.kind === 'group' ? '<span class="who">' + esc(m.sender) + '</span>' : '') + inner + L.rxHtml(m) +
        '<span class="tm">' + hm(m.created_at) + '</span></div></div>';
      prev = m;
    });
    box.innerHTML = h || '<div class="cht-sys" style="margin-top:20px">Chưa có tin nhắn</div>';
    if (bottom || near) box.scrollTop = box.scrollHeight;
  }
  function pollMsgs() {
    var id = cur.id;
    var from = msgs.length ? msgs[0].id : lastId;
    J('/chat/api/rooms/' + id + '/messages?after=' + lastId + '&limit=100&rx_ver=' + rxVer + '&rx_from=' + from).then(function (m) {
      if (!m.ok || !cur || cur.id !== id) return;
      var changed = false;
      if (m.reactions) { msgs.forEach(function (x) { if (String(x.id) in m.reactions) x.reactions = m.reactions[x.id]; }); changed = true; }
      if (m.rx_ver != null) rxVer = m.rx_ver;
      if (m.messages.length) {
        m.messages.forEach(function (x) { if (!msgs.some(function (y) { return y.id === x.id; })) msgs.push(x); });
        lastId = msgs[msgs.length - 1].id; changed = true; markRead();
      }
      if (changed) render();
    });
  }
  function markRead() {
    if (!cur || !lastId || document.hidden || st.s !== 'open') return;
    J('/chat/api/rooms/' + cur.id + '/read', { last_id: lastId }).then(function () { if (window.lwChatBadge) window.lwChatBadge(); });
  }
  function send() {
    if (!cur || sending) return;
    var ta = $('textarea'), body = ta.value.trim(); if (!body && !pend) return;
    sending = true; $('.lwcw-send').disabled = true;
    var ids = mention.ids(), req;
    if (pend) { var fd = new FormData(); fd.append('body', body); fd.append('file', pend); if (ids.length) fd.append('mentions', ids.join(','));
      if (replyTo) fd.append('reply_to', replyTo); req = J('/chat/api/rooms/' + cur.id + '/messages', fd); }
    else req = J('/chat/api/rooms/' + cur.id + '/messages', { body: body, mentions: ids, reply_to: replyTo });
    req.then(function (j) {
      if (!j.ok) { alert(j.error || 'Không gửi được'); return; }
      ta.value = ''; ta.style.height = 'auto'; pick(null); mention.reset(); setReply(null);
      try { sessionStorage.removeItem(draftKey()); } catch (e) {}
      if (!msgs.some(function (x) { return x.id === j.message.id; })) msgs.push(j.message);
      lastId = Math.max(lastId, j.message.id); render(true);
    }).then(function () { sending = false; $('.lwcw-send').disabled = false; ta.focus(); });
  }

  function updateBar() {
    if (!W) return;
    var n = W.__n || 0, b = $('.lwcw-bar .n');
    b.hidden = !n; b.textContent = n > 99 ? '99+' : n;
    var pv = $('.lwcw-bar .pv');
    pv.textContent = latest && n ? (latest.mention_me ? '@ ' : '') + latest.sender + (latest.room ? ' · ' + latest.room : '') + ': ' + latest.text : (n ? n + ' tin chưa đọc' : 'Bấm để mở');
    $('.lwcw-bar').classList.toggle('ment', !!(latest && latest.mention_me && n));
  }
  /* ux.js gọi sau mỗi lần hỏi /chat/api/unread */
  L.onUnread = function (j) {
    if (!enabled()) return;
    if (!W) build();
    W.__n = j.unread || 0; latest = j.latest || null;
    // Có tin mới khi cửa sổ đang đóng → hiện thanh thu nhỏ để không bỏ lỡ
    if (seenLast >= 0 && j.last_id > seenLast && j.unread && st.s === 'closed') setState('min');
    if (j.last_id) { seenLast = j.last_id; save(); }
    else if (seenLast < 0) { seenLast = 0; save(); }
    if (st.s === 'open' && cur && j.latest && j.latest.room_id === cur.id) pollMsgs();
    if (st.s === 'open' && !cur) loadRooms();
    updateBar();
  };

  function boot() {
    if (!enabled()) return;
    build();
    setState(st.s === 'open' || st.s === 'min' ? st.s : 'closed');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
