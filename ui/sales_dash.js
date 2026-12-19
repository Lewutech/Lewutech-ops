/* sales_dash.js — Dashboard Kinh doanh (/crm/dashboard), 12/2026.
 * Một thanh chọn kỳ duy nhất (Tháng / Quý / Năm + Sales) cho toàn trang, 5 tab:
 *   Tổng quan · Doanh thu · KPI nhân viên · Báo giá & SLA · Triển khai & khách hàng
 * Số liệu: /crm/api/sales-kpi (theo tháng, theo nhân viên, chỉ tiêu) và /crm/api/analytics (phễu, SLA).
 * Vẽ bằng helper của dashboard_charts.js (LWDash._). Chỉ tiêu đặt ở nút "Thiết lập chỉ tiêu".
 */
(function () {
  'use strict';
  var U = window.LWDash && window.LWDash._;
  if (!U) return;
  var el = U.el, vnd = U.vnd, vndShort = U.vndShort, pct = U.pct;
  var METRICS = [
    { key: 'revenue', label: 'Doanh thu', money: true, unit: 'đ' },
    { key: 'signed', label: 'Giá trị HĐ ký mới', money: true, unit: 'đ' },
    { key: 'new_customers', label: 'Khách hàng mới', money: false, unit: 'KH' }
  ];
  var TABS = [
    ['overview', 'Tổng quan'], ['revenue', 'Doanh thu'], ['kpi', 'KPI nhân viên'],
    ['quotes', 'Báo giá & SLA'], ['ops', 'Triển khai & khách hàng']
  ];

  var css = el('style');
  css.textContent =
    '.sd-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--surface);border:1px solid var(--border);border-radius:var(--r2,12px);padding:10px 12px;box-shadow:var(--sh);margin-bottom:12px}' +
    '.sd-seg{display:inline-flex;border:1px solid var(--border);border-radius:9px;overflow:hidden;background:var(--surface2)}' +
    '.sd-seg button{border:0;background:none;padding:7px 14px;font:inherit;font-size:13px;font-weight:600;color:var(--text2);cursor:pointer}' +
    '.sd-seg button.on{background:var(--accent);color:#fff}' +
    '.sd-bar select{min-width:0;width:auto}' +
    '.sd-bar .sp{flex:1}' +
    '.sd-period{font-size:15px;font-weight:700;color:var(--text);margin-right:4px}' +
    '.sd-tabs{display:flex;gap:2px;border-bottom:1px solid var(--border);margin:0 0 14px;overflow-x:auto}' +
    '.sd-tabs button{border:0;background:none;padding:9px 14px;font:inherit;font-size:13px;font-weight:600;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}' +
    '.sd-tabs button.on{color:var(--accent);border-bottom-color:var(--accent)}' +
    '.sd-hero{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:14px}' +
    '.sd-k{background:var(--surface);border:1px solid var(--border);border-radius:var(--r2,12px);box-shadow:var(--sh);padding:14px 16px;min-width:0}' +
    '.sd-k .l{font-size:12px;color:var(--muted);font-weight:600}' +
    '.sd-k .v{font-size:24px;font-weight:700;margin:6px 0 2px;font-variant-numeric:tabular-nums;color:var(--text)}' +
    '.sd-k .s{font-size:11.5px;color:var(--muted)}' +
    '.sd-k .t{display:flex;justify-content:space-between;font-size:11.5px;margin-top:10px;color:var(--text2)}' +
    '.sd-k .t b{font-weight:700}' +
    '.sd-pb{height:6px;border-radius:4px;background:var(--surface2);overflow:hidden;margin-top:5px}' +
    '.sd-pb i{display:block;height:100%;border-radius:4px}' +
    '.sd-d{font-size:11.5px;font-weight:600;margin-top:6px}' +
    '.sd-tbl{width:100%;border-collapse:collapse;font-size:12.5px}' +
    '.sd-tbl th{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.03em;text-align:right;padding:8px 10px;border-bottom:1px solid var(--border);white-space:nowrap;background:var(--surface2)}' +
    '.sd-tbl th:first-child,.sd-tbl td:first-child{text-align:left}' +
    '.sd-tbl td{padding:7px 10px;border-bottom:1px solid var(--border);text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}' +
    '.sd-tbl tr.q td{font-weight:700;background:var(--surface2)}' +
    '.sd-tbl tr.y td{font-weight:700;background:var(--accent-bg,rgba(42,120,214,.08));border-top:2px solid var(--border)}' +
    '.sd-tbl tr.sel td{background:var(--accent-bg,rgba(42,120,214,.08))}' +
    '.sd-tbl tr.sel td:first-child{color:var(--accent);font-weight:700;box-shadow:inset 3px 0 0 var(--accent)}' +
    '.sd-tbl.kp td:nth-child(2),.sd-tbl.kp th:nth-child(2){text-align:left}' +
    '.sd-tbl.kp thead tr:first-child th{text-align:center;border-left:1px solid var(--border)}' +
    '.sd-tbl.kp thead tr:first-child th:nth-child(-n+2){border-left:0}' +
    '.sd-tbl .mut{color:var(--muted)}' +
    '.sd-pc{display:inline-flex;align-items:center;gap:6px;justify-content:flex-end;min-width:110px}' +
    '.sd-pc .sd-pb{width:56px;margin:0}' +
    '.sd-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--r2,12px);box-shadow:var(--sh);margin-bottom:14px;min-width:0}' +
    '.sd-card>h3{margin:0;padding:12px 16px;font-size:13.5px;font-weight:700;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:10px;flex-wrap:wrap}' +
    '.sd-card>h3 .sub{font-size:11.5px;font-weight:500;color:var(--muted)}' +
    '.sd-card>h3 .r{margin-left:auto;display:flex;gap:6px}' +
    '.sd-card .bd{padding:12px 16px}' +
    '.sd-card .scroll{overflow-x:auto}' +
    '.sd-row{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:14px}' +
    '.sd-att a{display:flex;align-items:center;gap:10px;padding:9px 2px;border-bottom:1px solid var(--border);text-decoration:none;color:var(--text);font-size:13px}' +
    '.sd-att a:last-child{border-bottom:0}.sd-att a:hover{color:var(--accent)}' +
    '.sd-att .n{margin-left:auto;font-weight:700;font-variant-numeric:tabular-nums;min-width:28px;text-align:right}' +
    '.sd-att .dot{width:8px;height:8px;border-radius:50%;flex-shrink:0}' +
    '.sd-note{font-size:11.5px;color:var(--muted);margin:-4px 0 12px}' +
    '.sd-empty{padding:28px;text-align:center;color:var(--muted);font-size:13px}' +
    '.sd-tg-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}' +
    '.sd-tg-q{border:1px solid var(--border);border-radius:10px;padding:8px}' +
    '.sd-tg-q .qh{display:flex;justify-content:space-between;font-size:11.5px;font-weight:700;margin-bottom:6px}' +
    '.sd-tg-q label{display:flex;align-items:center;gap:6px;font-size:11.5px;color:var(--muted);margin-bottom:4px}' +
    '.sd-tg-q label span{width:26px}' +
    '.sd-tg-q input{flex:1;min-width:0;text-align:right}' +
    '.sd-tg-m{margin-bottom:16px}.sd-tg-m h4{margin:0 0 8px;font-size:13px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}' +
    '.sd-tg-m h4 input{width:170px;text-align:right}' +
    '#sdTargets .modal{max-width:860px;width:96vw}' +
    '@media(max-width:1100px){.sd-hero{grid-template-columns:repeat(2,minmax(0,1fr))}.sd-row{grid-template-columns:minmax(0,1fr)}}' +
    '@media(max-width:700px){.sd-hero{grid-template-columns:minmax(0,1fr)}.sd-tg-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}';
  document.head.appendChild(css);

  function sum(a) { var s = 0; for (var i = 0; i < a.length; i++) s += a[i] || 0; return s; }
  function zeros() { return [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]; }
  function addArr(a, b) { for (var i = 0; i < 12; i++) a[i] += (b && b[i]) || 0; return a; }
  function pick(a, idx) { var s = 0; idx.forEach(function (i) { s += a[i] || 0; }); return s; }
  function fmt(v, money) { return money ? vnd(v) : (v || 0).toLocaleString('vi-VN'); }
  function short(v, money) { return money ? vndShort(v) : (v || 0).toLocaleString('vi-VN'); }
  function ratio(a, t) { return t ? 100 * a / t : null; }
  function tone(T, p) { return p == null ? T.neutral : p >= 100 ? T.good : p >= 80 ? T.warning : T.critical; }
  function toneText(T, p) { return p == null ? 'var(--muted)' : p >= 100 ? (T.dark ? '#8FE38F' : '#006300') : p >= 80 ? (T.dark ? '#FFD685' : '#8a5a00') : (T.dark ? '#FF9B9B' : '#b02828'); }
  function parseNum(s) { var n = parseFloat(String(s || '').replace(/[^\d]/g, '')); return isNaN(n) ? 0 : n; }

  function init(rootId, opts) {
    var root = document.getElementById(rootId); if (!root) return;
    opts = opts || {};
    var now = new Date();
    var qs = new URLSearchParams(location.search);
    var st = {
      view: qs.get('view') || 'month', year: +(qs.get('year') || now.getFullYear()),
      month: +(qs.get('m') || now.getMonth() + 1), quarter: +(qs.get('q') || Math.floor(now.getMonth() / 3) + 1),
      sales: qs.get('sales') || '', tab: qs.get('tab') || 'overview'
    };
    var K = null, A = null, hasChart = false;

    // ── Thanh chọn kỳ ──
    var bar = el('div', { class: 'sd-bar' });
    var seg = el('div', { class: 'sd-seg', role: 'tablist', 'aria-label': 'Kiểu kỳ báo cáo' });
    [['month', 'Tháng'], ['quarter', 'Quý'], ['year', 'Năm']].forEach(function (v) {
      var b = el('button', { type: 'button', 'data-v': v[0] }, v[1]);
      b.addEventListener('click', function () { st.view = v[0]; syncBar(); renderTab(); });
      seg.appendChild(b);
    });
    bar.appendChild(seg);
    var selM = el('select', { class: 'fi', 'data-nosearch': '', 'aria-label': 'Tháng' });
    for (var m = 1; m <= 12; m++) selM.appendChild(el('option', { value: m }, 'Tháng ' + m));
    selM.addEventListener('change', function () { st.month = +selM.value; syncBar(); renderTab(); });
    var selQ = el('select', { class: 'fi', 'data-nosearch': '', 'aria-label': 'Quý' });
    for (var q = 1; q <= 4; q++) selQ.appendChild(el('option', { value: q }, 'Quý ' + q));
    selQ.addEventListener('change', function () { st.quarter = +selQ.value; syncBar(); renderTab(); });
    var selY = el('select', { class: 'fi', 'data-nosearch': '', 'aria-label': 'Năm' });
    for (var y = now.getFullYear() + 1; y >= now.getFullYear() - 5; y--) selY.appendChild(el('option', { value: y }, 'Năm ' + y));
    selY.addEventListener('change', function () { st.year = +selY.value; load(); });
    var selS = el('select', { class: 'fi', 'data-nosearch': '', 'aria-label': 'Nhân viên kinh doanh', style: 'display:none' });
    selS.addEventListener('change', function () { st.sales = selS.value; load(); });
    bar.appendChild(selM); bar.appendChild(selQ); bar.appendChild(selY); bar.appendChild(selS);
    bar.appendChild(el('span', { class: 'sp' }));
    var periodLbl = el('span', { class: 'sd-period' }); bar.appendChild(periodLbl);
    var btnT = el('button', { class: 'btn btn-ghost btn-sm', type: 'button', style: 'display:none' }, '🎯 Thiết lập chỉ tiêu');
    btnT.addEventListener('click', function () { openTargets(); });
    bar.appendChild(btnT);
    var btnX = el('button', { class: 'btn btn-ghost btn-sm', type: 'button' }, '⬇ Xuất Excel');
    btnX.addEventListener('click', function () { exportCsv(); });
    bar.appendChild(btnX);
    root.appendChild(bar);

    var tabs = el('div', { class: 'sd-tabs', role: 'tablist' });
    TABS.forEach(function (t) {
      var b = el('button', { type: 'button', role: 'tab', 'data-t': t[0] }, t[1]);
      b.addEventListener('click', function () { st.tab = t[0]; syncBar(); renderTab(); });
      tabs.appendChild(b);
    });
    root.appendChild(tabs);
    var body = el('div'); root.appendChild(body);

    function idxOf() {
      if (st.view === 'month') return [st.month - 1];
      if (st.view === 'quarter') { var s = (st.quarter - 1) * 3; return [s, s + 1, s + 2]; }
      return [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    }
    // Cùng kỳ năm trước: năm hiện tại xem "Năm" → so lũy kế đến tháng hiện tại
    function prevIdx() {
      if (st.view === 'year' && st.year === now.getFullYear()) { var a = []; for (var i = 0; i <= now.getMonth(); i++) a.push(i); return a; }
      return idxOf();
    }
    function periodText() {
      return st.view === 'month' ? 'Tháng ' + st.month + '/' + st.year : st.view === 'quarter' ? 'Quý ' + st.quarter + '/' + st.year : 'Năm ' + st.year;
    }
    function syncBar() {
      seg.querySelectorAll('button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-v') === st.view); });
      tabs.querySelectorAll('button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-t') === st.tab); });
      selM.style.display = st.view === 'month' ? '' : 'none'; selM.value = st.month;
      selQ.style.display = st.view === 'quarter' ? '' : 'none'; selQ.value = st.quarter;
      selY.value = st.year;
      periodLbl.textContent = periodText();
      var p = new URLSearchParams();
      p.set('view', st.view); p.set('year', st.year);
      if (st.view === 'month') p.set('m', st.month);
      if (st.view === 'quarter') p.set('q', st.quarter);
      if (st.sales) p.set('sales', st.sales);
      if (st.tab !== 'overview') p.set('tab', st.tab);
      try { history.replaceState(null, '', location.pathname + '?' + p.toString()); } catch (e) {}
    }

    // ── Số liệu ──
    function series(metric, year, uid) {
      var s = K.series[metric] && K.series[metric][String(year)]; if (!s) return zeros();
      if (uid != null) return (s[String(uid)] || zeros()).slice();
      var out = zeros(); Object.keys(s).forEach(function (u) { addArr(out, s[u]); }); return out;
    }
    function target(metric, uid) {
      var t = K.targets[metric] || {};
      if (uid != null) return (t[String(uid)] || zeros()).slice();
      if (K.only) return (t[String(K.only)] || zeros()).slice();
      if (t['0'] && sum(t['0'])) return t['0'].slice();
      var out = zeros(); Object.keys(t).forEach(function (u) { if (u !== '0') addArr(out, t[u]); }); return out;
    }

    function load() {
      root.classList.add('loading');
      var q = '?year=' + st.year + (st.sales ? '&sales=' + encodeURIComponent(st.sales) : '');
      Promise.all([U.fetchJSON('/crm/api/sales-kpi' + q), U.fetchJSON('/crm/api/analytics' + q), U.loadChart()]).then(function (r) {
        root.classList.remove('loading');
        if (!r[0].ok) { body.innerHTML = ''; body.appendChild(el('div', { class: 'sd-empty' }, r[0].error || 'Không tải được số liệu')); return; }
        K = r[0].data; A = r[1].ok ? r[1].data : null; hasChart = !!r[2];
        if (!K.scope_mine && selS.options.length === 0) {
          selS.appendChild(el('option', { value: '' }, 'Tất cả nhân viên'));
          K.users.forEach(function (u) { selS.appendChild(el('option', { value: u.id }, u.name)); });
          selS.value = st.sales; selS.style.display = '';
        }
        btnT.style.display = K.can_set_targets ? '' : 'none';
        syncBar(); renderTab();
      }).catch(function () { root.classList.remove('loading'); body.innerHTML = ''; body.appendChild(el('div', { class: 'sd-empty' }, 'Không tải được số liệu — thử Làm mới trang')); });
    }

    function renderTab() {
      if (!K) return;
      U.destroyAll(); body.innerHTML = '';
      var opsExtra = opts.opsExtra && document.getElementById(opts.opsExtra);
      if (opsExtra) { opsExtra.style.display = 'none'; document.body.appendChild(opsExtra); }
      if (st.tab === 'overview') overview();
      else if (st.tab === 'revenue') revenueTab();
      else if (st.tab === 'kpi') kpiTab();
      else if (st.tab === 'quotes' || st.tab === 'ops') {
        if (!A) { body.appendChild(el('div', { class: 'sd-empty' }, 'Không tải được số liệu báo giá / triển khai')); return; }
        body.appendChild(el('div', { class: 'sd-note' }, 'Số liệu cả năm ' + st.year + (K.only || K.scope_mine ? ' · khách hàng của nhân viên đang chọn' : '') +
          ' · Mục tiêu SLA: duyệt báo giá ≤' + A.sla.quote_approve_hours + 'h, gửi KH ≤' + A.sla.quote_send_hours + 'h, ký HĐ ≤' + A.sla.contract_sign_days + ' ngày sau khi KH chấp nhận'));
        if (st.tab === 'quotes') window.LWDash.crmQuotes(body, A, hasChart);
        else {
          window.LWDash.crmOps(body, A, hasChart);
          if (opsExtra) { opsExtra.style.display = ''; body.appendChild(opsExtra); }
        }
      }
    }

    // ── Thẻ chỉ số có chỉ tiêu ──
    function heroCard(parent, T, label, actual, tgt, prev, money, sub, href) {
      var c = el(href ? 'a' : 'div', { class: 'sd-k', style: href ? 'text-decoration:none;display:block' : '' });
      if (href) c.href = href;
      c.appendChild(el('div', { class: 'l' }, label));
      c.appendChild(el('div', { class: 'v', title: fmt(actual, money) + (money ? ' đ' : '') }, short(actual, money)));
      if (sub) c.appendChild(el('div', { class: 's' }, sub));
      if (tgt !== undefined) {
        var p = ratio(actual, tgt);
        var t = el('div', { class: 't' });
        t.appendChild(el('span', null, tgt ? 'Chỉ tiêu ' + short(tgt, money) : 'Chưa đặt chỉ tiêu'));
        var b = el('b', null, p == null ? '—' : pct(p)); b.style.color = toneText(T, p); t.appendChild(b);
        c.appendChild(t);
        var pb = el('div', { class: 'sd-pb' }); var i = el('i'); i.style.width = Math.min(100, p || 0) + '%'; i.style.background = tone(T, p);
        pb.appendChild(i); c.appendChild(pb);
      }
      if (prev !== undefined) {
        var d = el('div', { class: 'sd-d' });
        if (prev) {
          var g = 100 * (actual - prev) / prev;
          d.textContent = (g >= 0 ? '▲ +' : '▼ ') + g.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + '% so với cùng kỳ (' + short(prev, money) + ')';
          d.style.color = g >= 0 ? (T.dark ? '#8FE38F' : '#006300') : (T.dark ? '#FF9B9B' : '#b02828');
        } else { d.textContent = 'Cùng kỳ năm trước: chưa có số liệu'; d.style.color = 'var(--muted)'; }
        c.appendChild(d);
      }
      parent.appendChild(c);
    }
    function sdCard(parent, title, sub) {
      var c = el('div', { class: 'sd-card' }); var h = el('h3', null, title);
      if (sub) h.appendChild(el('span', { class: 'sub' }, sub));
      var r = el('span', { class: 'r' }); h.appendChild(r);
      c.appendChild(h); var bd = el('div', { class: 'bd' }); c.appendChild(bd); parent.appendChild(c);
      return { root: c, body: bd, actions: r };
    }

    // ── Tab Tổng quan ──
    function overview() {
      var T = U.theme(), ix = idxOf(), px = prevIdx(), y = st.year;
      var hero = el('div', { class: 'sd-hero' }); body.appendChild(hero);
      var rv = series('revenue', y), rvN = series('revenue_n', y), sg = series('signed', y), sgN = series('signed_n', y);
      var nc = series('new_customers', y), pl = series('pipeline', y), qs = series('quotes_sent', y), qw = series('quotes_won', y);
      heroCard(hero, T, 'Doanh thu', pick(rv, ix), pick(target('revenue'), ix), pick(series('revenue', y - 1), px), true,
        pick(rvN, ix) + ' WO kinh doanh đã duyệt', '/crm/revenue?year=' + y + (st.view === 'month' ? '&month=' + st.month : ''));
      heroCard(hero, T, 'Giá trị HĐ ký mới', pick(sg, ix), pick(target('signed'), ix), pick(series('signed', y - 1), px), true,
        pick(sgN, ix) + ' hợp đồng (đã gồm phụ lục)', '/crm/contracts');
      heroCard(hero, T, 'Khách hàng mới', pick(nc, ix), pick(target('new_customers'), ix), pick(series('new_customers', y - 1), px), false,
        'Tạo trong kỳ', '/crm/customers');
      var won = pick(qw, ix), sent = pick(qs, ix);
      heroCard(hero, T, 'Báo giá đang chào', pick(pl, ix), undefined, undefined, true,
        'Chưa chốt (chờ duyệt / đã gửi KH) · Tỷ lệ chốt ' + (sent ? pct(100 * won / sent) + ' (' + won + '/' + sent + ')' : '—'), '/crm/quotations');

      var row = el('div', { class: 'sd-row' }); body.appendChild(row);
      var left = el('div'), right = el('div'); row.appendChild(left); row.appendChild(right);
      var byQ = st.view === 'quarter';
      var cc = sdCard(left, 'Doanh thu ' + (byQ ? 'theo quý' : 'theo tháng') + ' năm ' + y, 'Thực đạt · Chỉ tiêu · Năm ' + (y - 1));
      var cv = el('div', { style: 'position:relative;height:290px' }); var canvas = el('canvas', { role: 'img', 'aria-label': 'Doanh thu so với chỉ tiêu' });
      cv.appendChild(canvas); cc.body.appendChild(cv);
      var grp = function (a) { if (!byQ) return a; return [0, 1, 2, 3].map(function (q) { return a[q * 3] + a[q * 3 + 1] + a[q * 3 + 2]; }); };
      var labels = byQ ? ['Quý 1', 'Quý 2', 'Quý 3', 'Quý 4'] : ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'];
      var selIdx = byQ ? [st.quarter - 1] : (st.view === 'month' ? [st.month - 1] : null);
      var act = grp(rv), tg = grp(target('revenue')), pv = grp(series('revenue', y - 1));
      var colors = act.map(function (_, i) { return !selIdx || selIdx.indexOf(i) >= 0 ? T.s1 : (T.dark ? '#25466e' : '#bcd4f1'); });
      var ds = [U.barDs('Doanh thu ' + y, act, colors)];
      if (sum(tg)) ds.push(Object.assign(U.lineDs('Chỉ tiêu', tg, T.warning), { type: 'line', borderDash: [6, 4], pointRadius: 3 }));
      ds.push(Object.assign(U.lineDs('Năm ' + (y - 1), pv, T.neutral), { type: 'line', pointRadius: 2, borderWidth: 1.5 }));
      U.draw(canvas, { type: 'bar', data: { labels: labels, datasets: ds },
        options: U.baseOptions(T, { legend: true, tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });
      if (!hasChart) cv.replaceWith(el('div', { class: 'sd-empty' }, 'Không tải được thư viện biểu đồ — xem số liệu ở tab Doanh thu'));

      // Cần chú ý
      var N = opts.now || {};
      var at = sdCard(right, 'Cần xử lý ngay');
      var list = el('div', { class: 'sd-att' }); at.body.appendChild(list);
      function att(label, n, href, color) {
        var a = el('a', { href: href }); var d = el('span', { class: 'dot' }); d.style.background = n ? color : T.neutral;
        a.appendChild(d); a.appendChild(el('span', null, label)); a.appendChild(el('span', { class: 'n' }, String(n || 0))); list.appendChild(a);
      }
      att('Báo giá chờ duyệt', N.pending_quotes, '/crm/quotations?status=pending_approval', T.warning);
      if (A) att('Báo giá chờ duyệt quá ' + A.sla.quote_approve_hours + 'h', A.kpi.pending_overdue, '/crm/quotations?status=pending_approval', T.critical);
      att('WO kinh doanh chờ bắt đầu', N.approved_wo, '/crm/work-orders?status=approved', T.warning);
      if (A) att('WO kinh doanh quá hạn triển khai', A.kpi.crm_wo_overdue, '/crm/work-orders?status=in_progress', T.critical);
      att('Hợp đồng hết hạn trong 60 ngày', N.expiring, '/crm/contracts?expiring=1', T.serious);
      att('Khách hàng tiềm năng đang theo', N.leads, '/crm/customers?status=lead', T.s1);

      if (!K.scope_mine && !K.only) {
        var tp = sdCard(right, 'Xếp hạng doanh thu', periodText());
        var rows = rankRows(ix).sort(function (a, b) { return b.rev - a.rev; }).slice(0, 5);
        if (!rows.length) tp.body.appendChild(el('div', { class: 'sd-empty' }, 'Chưa có doanh thu trong kỳ'));
        rows.forEach(function (r, i) {
          var line = el('div', { style: 'display:flex;align-items:center;gap:8px;padding:6px 0;font-size:12.5px' });
          line.appendChild(el('span', { style: 'width:18px;color:var(--muted);font-weight:700' }, String(i + 1)));
          line.appendChild(el('span', { style: 'flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap' }, r.name));
          line.appendChild(el('b', { style: 'font-variant-numeric:tabular-nums' }, vndShort(r.rev)));
          var p = el('span', { style: 'width:48px;text-align:right;font-weight:600' }, r.pRev == null ? '—' : pct(r.pRev)); p.style.color = toneText(T, r.pRev);
          line.appendChild(p); tp.body.appendChild(line);
        });
        var more = el('a', { href: '#', style: 'font-size:12px;color:var(--accent);display:inline-block;margin-top:6px' }, 'Xem KPI tất cả nhân viên →');
        more.addEventListener('click', function (e) { e.preventDefault(); st.tab = 'kpi'; syncBar(); renderTab(); });
        tp.body.appendChild(more);
      }
    }

    // ── Tab Doanh thu: bảng tháng → quý → năm ──
    function summaryRows() {
      var y = st.year;
      var S = { rv: series('revenue', y), tg: target('revenue'), pv: series('revenue', y - 1), sg: series('signed', y), nc: series('new_customers', y), pl: series('pipeline', y) };
      var out = [];
      function mk(label, idx, cls) {
        return { label: label, cls: cls, idx: idx, rv: pick(S.rv, idx), tg: pick(S.tg, idx), pv: pick(S.pv, idx), sg: pick(S.sg, idx), nc: pick(S.nc, idx), pl: pick(S.pl, idx) };
      }
      for (var q = 0; q < 4; q++) {
        for (var k = 0; k < 3; k++) { var m = q * 3 + k; out.push(mk('Tháng ' + (m + 1), [m], 'm')); }
        out.push(mk('Quý ' + (q + 1), [q * 3, q * 3 + 1, q * 3 + 2], 'q'));
      }
      out.push(mk('Cả năm ' + y, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], 'y'));
      return out;
    }
    function isSel(r) {
      if (st.view === 'month') return r.cls === 'm' && r.idx[0] === st.month - 1;
      if (st.view === 'quarter') return r.cls === 'q' && r.idx[0] === (st.quarter - 1) * 3;
      return r.cls === 'y';
    }
    function pctCell(T, p) {
      var td = el('td'); if (p == null) { td.textContent = '—'; td.className = 'mut'; return td; }
      var w = el('span', { class: 'sd-pc' }); var pb = el('span', { class: 'sd-pb' }); var i = el('i'); i.style.width = Math.min(100, p) + '%'; i.style.background = tone(T, p);
      pb.appendChild(i); w.appendChild(pb); var b = el('b', null, pct(p)); b.style.color = toneText(T, p); w.appendChild(b); td.appendChild(w); return td;
    }
    function revenueTab() {
      var T = U.theme(), y = st.year;
      var c = sdCard(body, 'Báo cáo doanh thu năm ' + y, 'theo tháng · quý · năm, so với chỉ tiêu và cùng kỳ ' + (y - 1));
      var det = el('a', { class: 'btn btn-ghost btn-sm', href: '/crm/revenue?year=' + y + (st.view === 'month' ? '&month=' + st.month : '') }, 'Chi tiết từng WO →');
      c.actions.appendChild(det);
      c.body.className = 'bd scroll';
      var t = el('table', { class: 'sd-tbl' }); var hr = el('tr');
      ['Kỳ', 'Doanh thu', 'Chỉ tiêu', '% đạt', 'Năm ' + (y - 1), 'Tăng trưởng', 'HĐ ký mới', 'KH mới', 'BG đang chào'].forEach(function (h) { hr.appendChild(el('th', null, h)); });
      var th = el('thead'); th.appendChild(hr); t.appendChild(th);
      var tb = el('tbody');
      summaryRows().forEach(function (r) {
        var tr = el('tr', { class: (r.cls === 'm' ? '' : r.cls) + (isSel(r) ? ' sel' : '') });
        tr.appendChild(el('td', null, r.label));
        tr.appendChild(el('td', null, vnd(r.rv)));
        tr.appendChild(el('td', { class: r.tg ? '' : 'mut' }, r.tg ? vnd(r.tg) : '—'));
        tr.appendChild(pctCell(T, ratio(r.rv, r.tg)));
        tr.appendChild(el('td', { class: 'mut' }, vnd(r.pv)));
        var g = r.pv ? 100 * (r.rv - r.pv) / r.pv : null;
        var tdg = el('td', null, g == null ? '—' : (g >= 0 ? '+' : '') + g.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + '%');
        tdg.style.color = g == null ? 'var(--muted)' : g >= 0 ? (T.dark ? '#8FE38F' : '#006300') : (T.dark ? '#FF9B9B' : '#b02828');
        tr.appendChild(tdg);
        tr.appendChild(el('td', null, vnd(r.sg)));
        tr.appendChild(el('td', null, String(r.nc)));
        tr.appendChild(el('td', { class: 'mut' }, vnd(r.pl)));
        tb.appendChild(tr);
      });
      t.appendChild(tb); c.body.appendChild(t);
      c.body.appendChild(el('div', { class: 'sd-note', style: 'margin:10px 0 0' },
        'Doanh thu (chưa VAT) = giá trị từng WO kinh doanh theo ngày tạo: dòng dịch vụ đã chọn trên WO, WO không chọn dòng thì lấy phần giá trị hợp đồng còn lại (chia đều). HĐ ký mới = giá trị hợp đồng gốc đã gồm phụ lục, theo ngày ký. BG đang chào = báo giá tạo trong kỳ chưa chốt.'));

      var g2 = el('div', { class: 'lwd-grid' }); body.appendChild(g2);
      var c2 = U.card(g2, 'Doanh thu lũy kế', 'Năm ' + y + ' so với chỉ tiêu và năm ' + (y - 1) + ' · VNĐ');
      var rv = series('revenue', y), tg = target('revenue'), pv = series('revenue', y - 1);
      var cum = function (a, stop) { var s = 0; return a.map(function (v, i) { s += v; return stop != null && i > stop ? null : s; }); };
      var stop = y === now.getFullYear() ? now.getMonth() : null;
      var cA = cum(rv, stop), cT = cum(tg), cP = cum(pv);
      var ML = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'];
      U.fillTable(c2.table, ['Tháng', 'Lũy kế ' + y, 'Chỉ tiêu lũy kế', 'Lũy kế ' + (y - 1)], ML.map(function (m, i) { return [m, cA[i] == null ? '—' : vnd(cA[i]), vnd(cT[i]), vnd(cP[i])]; }), [1, 2, 3]);
      var ds = [U.lineDs('Năm ' + y, cA, T.s1)];
      if (sum(tg)) ds.push(Object.assign(U.lineDs('Chỉ tiêu', cT, T.warning), { borderDash: [6, 4], pointRadius: 2 }));
      ds.push(Object.assign(U.lineDs('Năm ' + (y - 1), cP, T.neutral), { pointRadius: 2 }));
      U.draw(c2.canvas, { type: 'line', data: { labels: ML, datasets: ds }, options: U.baseOptions(T, { legend: true, tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });
      if (A) {
        var c3 = U.card(g2, 'Doanh thu theo loại dịch vụ', 'Cả năm ' + y + ' · VNĐ');
        U.fillTable(c3.table, ['Loại dịch vụ', 'Doanh thu'], A.by_service.map(function (s) { return [s.name, vnd(s.value)]; }), [1]);
        U.draw(c3.canvas, { type: 'bar', data: { labels: A.by_service.map(function (s) { return s.name; }), datasets: [U.barDs('Doanh thu', A.by_service.map(function (s) { return s.value; }), T.s1, { maxBarThickness: 18 })] },
          options: U.baseOptions(T, { indexAxis: 'y', tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });
      }
      U.hideChartsIfNoLib(body, hasChart);
    }

    // ── Tab KPI nhân viên ──
    function rankRows(ix) {
      var ids = {};
      K.users.forEach(function (u) { ids[u.id] = u.name; });
      ['revenue', 'signed', 'new_customers'].forEach(function (m) {
        var s = (K.series[m] || {})[String(st.year)] || {};
        Object.keys(s).forEach(function (u) { if (!(u in ids)) ids[u] = +u ? 'Nhân viên #' + u : '(Chưa gán Sales)'; });
      });
      Object.keys(K.targets.revenue || {}).forEach(function (u) { if (u !== '0' && !(u in ids)) ids[u] = 'Nhân viên #' + u; });
      if (K.only) { var o = {}; o[K.only] = ids[K.only] || 'Nhân viên #' + K.only; ids = o; }
      return Object.keys(ids).map(function (u) {
        var r = {
          id: u, name: ids[u],
          rev: pick(series('revenue', st.year, u), ix), tRev: pick(target('revenue', u), ix),
          sg: pick(series('signed', st.year, u), ix), tSg: pick(target('signed', u), ix),
          nc: pick(series('new_customers', st.year, u), ix), tNc: pick(target('new_customers', u), ix),
          sent: pick(series('quotes_sent', st.year, u), ix), won: pick(series('quotes_won', st.year, u), ix),
          wo: pick(series('revenue_n', st.year, u), ix)
        };
        r.pRev = ratio(r.rev, r.tRev); r.pSg = ratio(r.sg, r.tSg); r.pNc = ratio(r.nc, r.tNc);
        return r;
      }).filter(function (r) { return r.rev || r.tRev || r.sg || r.tSg || r.nc || r.tNc || r.sent || (r.id !== '0' && K.users.some(function (u) { return String(u.id) === r.id; })); })
        .sort(function (a, b) { return (b.pRev == null ? -1 : b.pRev) - (a.pRev == null ? -1 : a.pRev) || b.rev - a.rev; });
    }
    function kpiTab() {
      var T = U.theme(), ix = idxOf();
      var rows = rankRows(ix);
      var c = sdCard(body, 'KPI nhân viên kinh doanh', periodText() + ' · xếp theo % đạt chỉ tiêu doanh thu');
      if (K.can_set_targets) {
        var b = el('button', { class: 'btn btn-primary btn-sm', type: 'button' }, '🎯 Thiết lập chỉ tiêu');
        b.addEventListener('click', function () { openTargets(); }); c.actions.appendChild(b);
      }
      c.body.className = 'bd scroll';
      if (!rows.length) { c.body.appendChild(el('div', { class: 'sd-empty' }, 'Chưa có số liệu trong kỳ')); return; }
      var t = el('table', { class: 'sd-tbl kp' });
      var h1 = el('tr');
      [['#', 1], ['Nhân viên', 1], ['Doanh thu', 3], ['HĐ ký mới', 3], ['Khách hàng mới', 3], ['Báo giá', 2]].forEach(function (x) {
        var th = el('th', { colspan: x[1] }, x[0]); h1.appendChild(th);
      });
      var h2 = el('tr');
      ['', '', 'Thực đạt', 'Chỉ tiêu', '% đạt', 'Thực đạt', 'Chỉ tiêu', '% đạt', 'Thực đạt', 'Chỉ tiêu', '% đạt', 'Gửi KH', 'Tỷ lệ chốt'].forEach(function (x) { h2.appendChild(el('th', null, x)); });
      var th = el('thead'); th.appendChild(h1); th.appendChild(h2); t.appendChild(th);
      var tb = el('tbody');
      function money(v) { return el('td', null, vndShort(v)); }
      function tgt(v, money_) { return el('td', { class: 'mut' }, v ? (money_ ? vndShort(v) : String(v)) : '—'); }
      rows.forEach(function (r, i) {
        var tr = el('tr');
        tr.appendChild(el('td', { class: 'mut' }, String(i + 1)));
        var tdn = el('td', { style: 'font-weight:600' }, r.name); tdn.title = r.wo + ' WO kinh doanh đã duyệt'; tr.appendChild(tdn);
        tr.appendChild(money(r.rev)); tr.appendChild(tgt(r.tRev, true)); tr.appendChild(pctCell(T, r.pRev));
        tr.appendChild(money(r.sg)); tr.appendChild(tgt(r.tSg, true)); tr.appendChild(pctCell(T, r.pSg));
        tr.appendChild(el('td', null, String(r.nc))); tr.appendChild(tgt(r.tNc)); tr.appendChild(pctCell(T, r.pNc));
        tr.appendChild(el('td', null, String(r.sent))); tr.appendChild(el('td', null, r.sent ? pct(100 * r.won / r.sent) : '—'));
        tb.appendChild(tr);
      });
      if (!K.only && !K.scope_mine) {
        var tot = { rev: pick(series('revenue', st.year), ix), tRev: pick(target('revenue'), ix), sg: pick(series('signed', st.year), ix), tSg: pick(target('signed'), ix),
          nc: pick(series('new_customers', st.year), ix), tNc: pick(target('new_customers'), ix), sent: pick(series('quotes_sent', st.year), ix), won: pick(series('quotes_won', st.year), ix) };
        var tr = el('tr', { class: 'y' });
        tr.appendChild(el('td')); tr.appendChild(el('td', null, 'Toàn công ty'));
        tr.appendChild(money(tot.rev)); tr.appendChild(tgt(tot.tRev, true)); tr.appendChild(pctCell(T, ratio(tot.rev, tot.tRev)));
        tr.appendChild(money(tot.sg)); tr.appendChild(tgt(tot.tSg, true)); tr.appendChild(pctCell(T, ratio(tot.sg, tot.tSg)));
        tr.appendChild(el('td', null, String(tot.nc))); tr.appendChild(tgt(tot.tNc)); tr.appendChild(pctCell(T, ratio(tot.nc, tot.tNc)));
        tr.appendChild(el('td', null, String(tot.sent))); tr.appendChild(el('td', null, tot.sent ? pct(100 * tot.won / tot.sent) : '—'));
        tb.appendChild(tr);
      }
      t.appendChild(tb); c.body.appendChild(t);
      c.body.appendChild(el('div', { class: 'sd-note', style: 'margin:10px 0 0' },
        'Màu % đạt: xanh ≥ 100% · vàng 80–99% · đỏ < 80%. Doanh thu theo Sales của WO; HĐ ký, KH mới, báo giá theo Sales phụ trách khách hàng.' +
        (K.targets && Object.keys(K.targets.revenue || {}).length ? '' : ' Chưa đặt chỉ tiêu năm ' + st.year + (K.can_set_targets ? ' — bấm "Thiết lập chỉ tiêu".' : '.'))));

      var withT = rows.filter(function (r) { return r.tRev; });
      if (withT.length && hasChart) {
        var g = el('div', { class: 'lwd-grid' }); body.appendChild(g);
        var c2 = U.card(g, '% đạt chỉ tiêu doanh thu', periodText(), { wide: true });
        U.fillTable(c2.table, ['Nhân viên', 'Thực đạt', 'Chỉ tiêu', '% đạt'], withT.map(function (r) { return [r.name, vnd(r.rev), vnd(r.tRev), pct(r.pRev)]; }), [1, 2, 3]);
        var o = U.baseOptions(T, { indexAxis: 'y', tick: function (v) { return v + '%'; } });
        o.plugins.tooltip.callbacks.label = function (ctx) { var r = withT[ctx.dataIndex]; return ' ' + pct(r.pRev) + '  ·  ' + vnd(r.rev) + ' / ' + vnd(r.tRev) + ' đ'; };
        o.scales.x.max = Math.max(100, Math.ceil(Math.max.apply(null, withT.map(function (r) { return r.pRev; })) / 10) * 10);
        c2.root.querySelector('.lwd-canvas').style.height = Math.max(160, 36 * withT.length + 40) + 'px';
        U.draw(c2.canvas, { type: 'bar', data: { labels: withT.map(function (r) { return r.name; }),
          datasets: [U.barDs('% đạt', withT.map(function (r) { return Math.round(r.pRev * 10) / 10; }), withT.map(function (r) { return tone(T, r.pRev); }), { maxBarThickness: 20 })] }, options: o });
      }
    }

    // ── Xuất Excel (CSV, mở được bằng Excel) ──
    function exportCsv() {
      if (!K) return;
      var lines = [], y = st.year;
      var q = function (v) { v = v == null ? '' : String(v); return /[",;\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
      lines.push(['Báo cáo doanh thu năm ' + y + (K.only ? ' — ' + ((K.users.filter(function (u) { return u.id == K.only; })[0] || {}).name || '') : '')].map(q).join(','));
      lines.push(['Kỳ', 'Doanh thu', 'Chỉ tiêu', '% đạt', 'Năm ' + (y - 1), 'Tăng trưởng %', 'HĐ ký mới', 'KH mới', 'BG đang chào'].map(q).join(','));
      summaryRows().forEach(function (r) {
        var p = ratio(r.rv, r.tg), g = r.pv ? 100 * (r.rv - r.pv) / r.pv : null;
        lines.push([r.label, r.rv, r.tg || '', p == null ? '' : p.toFixed(1), r.pv, g == null ? '' : g.toFixed(1), r.sg, r.nc, r.pl].map(q).join(','));
      });
      lines.push('');
      lines.push(['KPI nhân viên — ' + periodText()].map(q).join(','));
      lines.push(['Nhân viên', 'Doanh thu', 'Chỉ tiêu DT', '% đạt DT', 'HĐ ký mới', 'Chỉ tiêu HĐ', 'KH mới', 'Chỉ tiêu KH', 'BG gửi KH', 'BG chốt'].map(q).join(','));
      rankRows(idxOf()).forEach(function (r) {
        lines.push([r.name, r.rev, r.tRev || '', r.pRev == null ? '' : r.pRev.toFixed(1), r.sg, r.tSg || '', r.nc, r.tNc || '', r.sent, r.won].map(q).join(','));
      });
      var blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      var a = el('a', { href: URL.createObjectURL(blob), download: 'bao-cao-kinh-doanh-' + y + '.csv' });
      document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    }

    // ── Hộp Thiết lập chỉ tiêu ──
    function openTargets() {
      var old = document.getElementById('sdTargets'); if (old) old.remove();
      var ov = el('div', { class: 'modal-overlay show', id: 'sdTargets' });
      var md = el('div', { class: 'modal' }); ov.appendChild(md);
      md.appendChild(el('div', { class: 'modal-title' }, '🎯 Chỉ tiêu KPI năm ' + st.year));
      var top = el('div', { style: 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px' });
      top.appendChild(el('span', { style: 'font-size:12.5px;color:var(--muted)' }, 'Áp dụng cho'));
      var who = el('select', { class: 'fi', 'data-nosearch': '' });
      who.appendChild(el('option', { value: '0' }, 'Toàn công ty'));
      K.users.forEach(function (u) { who.appendChild(el('option', { value: u.id }, u.name)); });
      who.value = st.sales || '0';
      top.appendChild(who);
      top.appendChild(el('span', { style: 'font-size:11.5px;color:var(--muted)' }, 'Không đặt chỉ tiêu toàn công ty thì hệ thống lấy tổng chỉ tiêu các nhân viên.'));
      md.appendChild(top);
      var box = el('div'); md.appendChild(box);
      var inputs = {};
      function draw_() {
        box.innerHTML = ''; inputs = {};
        var uid = who.value;
        METRICS.forEach(function (M) {
          var cur = ((K.targets[M.key] || {})[uid] || zeros()).slice();
          var wrap = el('div', { class: 'sd-tg-m' });
          var h = el('h4', null, M.label);
          var yIn = el('input', { class: 'fi', inputmode: 'numeric', placeholder: 'Cả năm', title: 'Nhập chỉ tiêu cả năm rồi bấm Chia đều' });
          var split = el('button', { class: 'btn btn-ghost btn-sm', type: 'button' }, 'Chia đều 12 tháng');
          var tot = el('span', { style: 'font-size:12px;color:var(--muted);margin-left:auto' });
          h.appendChild(yIn); h.appendChild(split); h.appendChild(tot); wrap.appendChild(h);
          var grid = el('div', { class: 'sd-tg-grid' }); wrap.appendChild(grid);
          var arr = [], qs = [];
          for (var q = 0; q < 4; q++) {
            var qb = el('div', { class: 'sd-tg-q' }); var qh = el('div', { class: 'qh' }); qh.appendChild(el('span', null, 'Quý ' + (q + 1)));
            var qv = el('span'); qh.appendChild(qv); qs.push(qv); qb.appendChild(qh);
            for (var k = 0; k < 3; k++) {
              var m = q * 3 + k; var lb = el('label'); lb.appendChild(el('span', null, 'T' + (m + 1)));
              var inp = el('input', { class: 'fi', inputmode: 'numeric', value: cur[m] ? fmt(cur[m], true) : '' });
              inp.addEventListener('input', recalc); inp.addEventListener('blur', function () { var v = parseNum(this.value); this.value = v ? fmt(v, true) : ''; });
              lb.appendChild(inp); qb.appendChild(lb); arr.push(inp);
            }
            grid.appendChild(qb);
          }
          function recalc() {
            var vals = arr.map(function (i) { return parseNum(i.value); });
            for (var q2 = 0; q2 < 4; q2++) qs[q2].textContent = short(vals[q2 * 3] + vals[q2 * 3 + 1] + vals[q2 * 3 + 2], M.money);
            tot.textContent = 'Cả năm: ' + fmt(sum(vals), M.money) + ' ' + M.unit;
          }
          split.addEventListener('click', function () {
            var total = parseNum(yIn.value); if (!total) { yIn.focus(); return; }
            var base = M.money ? Math.floor(total / 12 / 1000) * 1000 : Math.floor(total / 12), rest = total - base * 12;
            arr.forEach(function (inp, i) { var v = base + (i === 11 ? rest : 0); inp.value = v ? fmt(v, true) : ''; });
            recalc();
          });
          recalc();
          inputs[M.key] = arr; box.appendChild(wrap);
        });
      }
      who.addEventListener('change', draw_); draw_();
      var act = el('div', { class: 'modal-actions' });
      var cancel = el('button', { class: 'btn btn-ghost', type: 'button' }, 'Đóng');
      cancel.addEventListener('click', function () { ov.remove(); });
      var save = el('button', { class: 'btn btn-primary', type: 'button' }, 'Lưu chỉ tiêu');
      save.addEventListener('click', function () {
        var payload = { year: st.year, user_id: +who.value, targets: {} };
        METRICS.forEach(function (M) { payload.targets[M.key] = inputs[M.key].map(function (i) { return parseNum(i.value); }); });
        save.disabled = true;
        fetch('/crm/api/sales-targets', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
          .then(function (r) { return r.json(); }).then(function (r) {
            save.disabled = false;
            if (!r.ok) { (window.toast || alert)(r.error || 'Lỗi', 'err'); return; }
            (window.toast || function () {})('Đã lưu chỉ tiêu', 'ok');
            ov.remove(); load();
          }).catch(function () { save.disabled = false; (window.toast || alert)('Không lưu được — kiểm tra kết nối', 'err'); });
      });
      act.appendChild(cancel); act.appendChild(save); md.appendChild(act);
      ov.addEventListener('click', function (e) { if (e.target === ov) ov.remove(); });
      document.body.appendChild(ov);
    }

    syncBar();
    load();
  }

  window.LWSalesDash = { init: init };
})();
