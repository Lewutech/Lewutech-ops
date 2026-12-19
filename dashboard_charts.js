/* dashboard_charts.js — Biểu đồ cho Dashboard Kinh doanh (/crm/dashboard) và
 * Dashboard Kỹ thuật (/tech/dashboard). Dữ liệu lấy từ
 *   /crm/api/analytics?year=&sales=
 *   /tech/api/analytics?months=&tech=
 * Vẽ bằng Chart.js (nạp từ cdnjs). Nếu không tải được Chart.js, mỗi thẻ vẫn
 * hiện bảng số liệu nên không mất thông tin.
 */
(function () {
  'use strict';
  var CHART_SRC = 'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js';

  // ── Bảng màu (đã kiểm tra tương phản/mù màu trên nền sáng & tối) ──
  function theme() {
    var dark = document.documentElement.getAttribute('data-theme') === 'dark';
    return dark ? {
      dark: true, s1: '#3987e5', s2: '#d95926', good: '#0ca30c', warning: '#fab219', serious: '#ec835a',
      critical: '#d03b3b', neutral: '#6b6a66', grid: '#2c2f36', axis: '#3a3f4a', text: '#EDEFF2', muted: '#9299A6',
      ramp: ['#86b6ef', '#5598e7', '#3987e5', '#256abf', '#184f95']
    } : {
      dark: false, s1: '#2a78d6', s2: '#eb6834', good: '#0ca30c', warning: '#fab219', serious: '#ec835a',
      critical: '#d03b3b', neutral: '#b4b2ab', grid: '#eceae4', axis: '#c3c2b7', text: '#1C1E21', muted: '#65676B',
      ramp: ['#86b6ef', '#5598e7', '#2a78d6', '#1c5cab', '#104281']
    };
  }

  // ── Định dạng ──
  function vnd(n) { return Math.round(n || 0).toLocaleString('vi-VN'); }
  function vndShort(n) {
    n = n || 0; var a = Math.abs(n);
    if (a >= 1e9) return (n / 1e9).toLocaleString('vi-VN', { maximumFractionDigits: 2 }) + ' tỷ';
    if (a >= 1e6) return (n / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + ' tr';
    if (a >= 1e3) return (n / 1e3).toLocaleString('vi-VN', { maximumFractionDigits: 0 }) + ' k';
    return vnd(n);
  }
  function pct(v) { return v == null ? '—' : v.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + '%'; }
  function num(v, unit) { return v == null ? '—' : v.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + (unit || ''); }
  function monthLabel(k) { var p = k.split('-'); return 'T' + (+p[1]) + (p[0] ? '/' + p[0].slice(2) : ''); }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === 'style') e.style.cssText = attrs[k]; else if (k === 'class') e.className = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    if (text != null) e.textContent = text;
    return e;
  }

  // ── CSS dùng chung ──
  var css = el('style');
  css.textContent =
    '.lwd-filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 14px}' +
    '.lwd-filters label{font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.3px}' +
    '.lwd-filters select{min-width:120px}' +
    '.lwd-note{font-size:11px;color:var(--muted)}' +
    '.lwd-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:16px}' +
    '.lwd-kpi{background:var(--surface);border:1px solid var(--border);border-radius:var(--r2,12px);padding:14px 16px;box-shadow:var(--sh);text-decoration:none;color:inherit;display:block}' +
    'a.lwd-kpi:hover{border-color:var(--accent)}' +
    '.lwd-kpi .k-l{font-size:11px;color:var(--muted);font-weight:600;margin-bottom:6px}' +
    '.lwd-kpi .k-v{font-size:22px;font-weight:700;color:var(--text);line-height:1.15}' +
    '.lwd-kpi .k-s{font-size:11px;color:var(--muted);margin-top:4px}' +
    '.lwd-kpi .k-flag{font-size:11px;font-weight:600;margin-top:4px;display:flex;gap:4px;align-items:center}' +
    '.lwd-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-bottom:14px}' +
    '.lwd-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--r2,12px);box-shadow:var(--sh);padding:14px 16px;min-width:0}' +
    '.lwd-card.wide{grid-column:1/-1}' +
    '.lwd-card h3{font-size:13px;font-weight:700;margin:0;color:var(--text)}' +
    '.lwd-card .c-sub{font-size:11px;color:var(--muted);margin:2px 0 10px}' +
    '.lwd-card .c-head{display:flex;justify-content:space-between;gap:8px;align-items:flex-start}' +
    '.lwd-card .c-tgl{font-size:10px;padding:3px 8px;white-space:nowrap}' +
    '.lwd-canvas{position:relative;height:260px}' +
    '.lwd-card.short .lwd-canvas{height:200px}' +
    '.lwd-tbl{width:100%;font-size:12px;border-collapse:collapse}' +
    '.lwd-tbl th,.lwd-tbl td{padding:5px 6px;border-bottom:1px solid var(--border);text-align:left}' +
    '.lwd-tbl td.r,.lwd-tbl th.r{text-align:right;font-variant-numeric:tabular-nums}' +
    '.lwd-root.loading .lwd-card,.lwd-root.loading .lwd-kpi{opacity:.55;transition:opacity .15s}' +
    '.lwd-empty{padding:24px;text-align:center;color:var(--muted);font-size:12px}' +
    '@media(max-width:900px){.lwd-grid{grid-template-columns:minmax(0,1fr)}}';
  document.head.appendChild(css);

  // ── Nạp Chart.js một lần ──
  var chartReady = null;
  function loadChart() {
    if (window.Chart) return Promise.resolve(true);
    if (chartReady) return chartReady;
    chartReady = new Promise(function (res) {
      var s = document.createElement('script');
      s.src = CHART_SRC; s.async = true;
      s.onload = function () { res(!!window.Chart); };
      s.onerror = function () { res(false); };
      document.head.appendChild(s);
      setTimeout(function () { res(!!window.Chart); }, 8000);
    });
    return chartReady;
  }

  // ── Thẻ biểu đồ + bảng số liệu (chế độ xem thay thế) ──
  function card(parent, title, sub, opts) {
    opts = opts || {};
    var c = el('div', { class: 'lwd-card' + (opts.wide ? ' wide' : '') + (opts.short ? ' short' : '') });
    var head = el('div', { class: 'c-head' });
    var t = el('div'); t.appendChild(el('h3', null, title)); if (sub) t.appendChild(el('div', { class: 'c-sub' }, sub));
    head.appendChild(t);
    var body = el('div');
    var tableWrap = el('div', { style: 'display:none;overflow-x:auto' });
    if (!opts.tableOnly) {
      var tgl = el('button', { class: 'btn btn-ghost c-tgl', type: 'button' }, 'Bảng số liệu');
      tgl.addEventListener('click', function () {
        var showTbl = tableWrap.style.display === 'none';
        tableWrap.style.display = showTbl ? '' : 'none';
        body.style.display = showTbl ? 'none' : '';
        tgl.textContent = showTbl ? 'Biểu đồ' : 'Bảng số liệu';
      });
      head.appendChild(tgl);
    } else { tableWrap.style.display = ''; body.style.display = 'none'; }
    c.appendChild(head);
    var cv = el('div', { class: 'lwd-canvas' }); var canvas = el('canvas', { role: 'img', 'aria-label': title });
    cv.appendChild(canvas); body.appendChild(cv);
    c.appendChild(body); c.appendChild(tableWrap);
    parent.appendChild(c);
    return { root: c, canvas: canvas, table: tableWrap, body: body };
  }
  function fillTable(wrap, headers, rows, rightCols) {
    wrap.innerHTML = '';
    var t = el('table', { class: 'lwd-tbl' }); var tr = el('tr');
    headers.forEach(function (h, i) { tr.appendChild(el('th', (rightCols || []).indexOf(i) >= 0 ? { class: 'r' } : null, h)); });
    var th = el('thead'); th.appendChild(tr); t.appendChild(th);
    var tb = el('tbody');
    if (!rows.length) { var r0 = el('tr'); var td0 = el('td', { colspan: headers.length, class: 'lwd-empty' }, 'Chưa có dữ liệu'); r0.appendChild(td0); tb.appendChild(r0); }
    rows.forEach(function (r) {
      var row = el('tr');
      r.forEach(function (v, i) {
        var td = el('td', (rightCols || []).indexOf(i) >= 0 ? { class: 'r' } : null);
        if (v && v.href) { var a = el('a', { href: v.href }, v.text); a.style.color = 'var(--accent)'; td.appendChild(a); }
        else td.textContent = v == null ? '—' : v;
        row.appendChild(td);
      });
      tb.appendChild(row);
    });
    t.appendChild(tb); wrap.appendChild(t);
  }

  // ── Chart.js cấu hình chung (lưới mảnh, trục nhạt, tooltip theo cột) ──
  var charts = [];
  function destroyAll() { charts.forEach(function (c) { try { c.destroy(); } catch (e) {} }); charts = []; }
  function baseOptions(T, o) {
    o = o || {};
    var horizontal = o.indexAxis === 'y';
    var valueAxis = {
      beginAtZero: true, stacked: !!o.stacked, max: o.max,
      grid: { color: T.grid, drawTicks: false }, border: { display: false },
      ticks: { color: T.muted, font: { size: 11 }, padding: 6, callback: o.tick || function (v) { return v.toLocaleString('vi-VN'); } }
    };
    var catAxis = {
      stacked: !!o.stacked, grid: { display: false }, border: { color: T.axis },
      ticks: { color: T.muted, font: { size: 11 }, autoSkip: true, maxRotation: 0 }
    };
    return {
      responsive: true, maintainAspectRatio: false, animation: { duration: 250 },
      indexAxis: o.indexAxis || 'x',
      interaction: { mode: horizontal ? 'nearest' : 'index', intersect: horizontal, axis: horizontal ? 'y' : 'x' },
      plugins: {
        legend: { display: !!o.legend, position: 'top', align: 'start',
          labels: { color: T.text, boxWidth: 12, boxHeight: 12, usePointStyle: false, font: { size: 11 } } },
        tooltip: {
          backgroundColor: T.dark ? '#0d0f12' : '#ffffff', titleColor: T.muted, bodyColor: T.text,
          borderColor: T.dark ? '#333944' : '#E4E6EA', borderWidth: 1, padding: 10, boxPadding: 4,
          bodyFont: { weight: '600' }, usePointStyle: true,
          callbacks: { label: function (ctx) {
            var v = horizontal ? ctx.parsed.x : ctx.parsed.y;
            return ' ' + (o.fmt ? o.fmt(v) : v.toLocaleString('vi-VN')) + '  ' + ctx.dataset.label;
          } }
        }
      },
      scales: horizontal ? { x: valueAxis, y: catAxis } : { x: catAxis, y: valueAxis }
    };
  }
  function barDs(label, data, color, extra) {
    return Object.assign({ label: label, data: data, backgroundColor: color, hoverBackgroundColor: color,
      borderRadius: 4, borderSkipped: 'start', maxBarThickness: 28, borderColor: 'transparent', borderWidth: 0 }, extra || {});
  }
  function lineDs(label, data, color) {
    return { label: label, data: data, borderColor: color, backgroundColor: color, borderWidth: 2,
      pointRadius: 4, pointHoverRadius: 6, pointBackgroundColor: color, tension: 0, spanGaps: true };
  }
  function draw(canvas, cfg) { if (!window.Chart) return; charts.push(new window.Chart(canvas, cfg)); }

  function kpi(parent, label, value, sub, opts) {
    opts = opts || {};
    var k = el(opts.href ? 'a' : 'div', { class: 'lwd-kpi' });
    if (opts.href) k.href = opts.href;
    k.appendChild(el('div', { class: 'k-l' }, label));
    k.appendChild(el('div', { class: 'k-v' }, value));
    if (opts.flag) {
      var f = el('div', { class: 'k-flag' });
      f.style.color = opts.flag.color;
      f.appendChild(el('span', { 'aria-hidden': 'true' }, opts.flag.icon));
      f.appendChild(el('span', null, opts.flag.text));
      k.appendChild(f);
    }
    if (sub) k.appendChild(el('div', { class: 'k-s' }, sub));
    parent.appendChild(k);
  }
  function slaFlag(T, p, target) {
    if (p == null) return null;
    target = target || 90;
    if (p >= target) return { icon: '✓', text: 'Đạt mục tiêu ' + target + '%', color: T.dark ? '#8FE38F' : '#006300' };
    if (p >= target - 15) return { icon: '!', text: 'Dưới mục tiêu ' + target + '%', color: T.dark ? '#FFD685' : '#8a5a00' };
    return { icon: '✕', text: 'Thấp hơn nhiều so với ' + target + '%', color: T.dark ? '#FF9B9B' : '#b02828' };
  }
  function select(parent, label, options, value, onChange) {
    var lb = el('label', null, label); parent.appendChild(lb);
    var s = el('select', { class: 'fi', 'data-nosearch': '' });
    options.forEach(function (o) { var op = el('option', { value: o[0] }, o[1]); if (String(o[0]) === String(value)) op.selected = true; s.appendChild(op); });
    s.addEventListener('change', function () { onChange(s.value); });
    parent.appendChild(s);
    return s;
  }
  function fetchJSON(url) {
    return fetch(url, { credentials: 'same-origin' }).then(function (r) { return r.json(); });
  }

  // ═══════════════ DASHBOARD KINH DOANH ═══════════════
  function crm(rootId) {
    var root = document.getElementById(rootId); if (!root) return;
    root.classList.add('lwd-root');
    var state = { year: new Date().getFullYear(), sales: '' };
    var filters = el('div', { class: 'lwd-filters' });
    var body = el('div');
    root.appendChild(filters); root.appendChild(body);
    var years = []; for (var y = state.year; y >= state.year - 4; y--) years.push([y, 'Năm ' + y]);
    select(filters, 'Kỳ', years, state.year, function (v) { state.year = +v; load(); });
    var salesHolder = el('span', { style: 'display:contents' }); filters.appendChild(salesHolder);
    var note = el('span', { class: 'lwd-note' }); filters.appendChild(note);

    function load() {
      root.classList.add('loading');
      var url = '/crm/api/analytics?year=' + state.year + (state.sales ? '&sales=' + encodeURIComponent(state.sales) : '');
      Promise.all([fetchJSON(url), loadChart()]).then(function (res) {
        root.classList.remove('loading');
        var r = res[0];
        if (!r.ok) { body.innerHTML = ''; body.appendChild(el('div', { class: 'lwd-empty' }, r.error || 'Không tải được số liệu')); return; }
        if (!salesHolder.childNodes.length && r.data.sales_users && r.data.sales_users.length) {
          select(salesHolder, 'Sales', [['', 'Tất cả']].concat(r.data.sales_users.map(function (u) { return [u.id, u.full_name]; })),
            state.sales, function (v) { state.sales = v; load(); });
        }
        note.textContent = (r.data.scope_mine ? 'Số liệu khách hàng bạn phụ trách · ' : '') +
          'Mục tiêu SLA: duyệt BG ≤' + r.data.sla.quote_approve_hours + 'h, gửi KH ≤' + r.data.sla.quote_send_hours +
          'h (tính từ lúc tạo BG), ký HĐ ≤' + r.data.sla.contract_sign_days + ' ngày sau khi KH chấp nhận' +
          (res[1] ? '' : ' · Không tải được thư viện biểu đồ – đang hiển thị bảng số liệu');
        renderCrm(body, r.data, !!res[1]);
      }).catch(function () { root.classList.remove('loading'); });
    }
    load();
  }

  function deltaFlag(T, cur, prev) {
    if (!prev) return null;
    var p = 100 * (cur - prev) / prev;
    var up = p >= 0;
    return { icon: up ? '▲' : '▼', text: (up ? '+' : '') + p.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + '% so với cùng kỳ',
      color: up ? (T.dark ? '#8FE38F' : '#006300') : (T.dark ? '#FF9B9B' : '#b02828') };
  }
  function hideChartsIfNoLib(body, hasChart) {
    if (hasChart) return;
    body.querySelectorAll('.lwd-card').forEach(function (c) {
      var b = c.children[1], t = c.children[2]; if (b && t) { b.style.display = 'none'; t.style.display = ''; }
      var btn = c.querySelector('.c-tgl'); if (btn) btn.style.display = 'none';
    });
  }
  function statusBar(T, card_, items, unit) {
    var o = baseOptions(T, { indexAxis: 'y' });
    o.plugins.tooltip.callbacks.label = function (ctx) { return ' ' + ctx.parsed.x + ' ' + unit; };
    draw(card_.canvas, { type: 'bar', data: { labels: items.map(function (b) { return b.label; }),
      datasets: [barDs('Số lượng', items.map(function (b) { return b.value; }), items.map(function (b) { return T[b.status]; }), { maxBarThickness: 22 })] }, options: o });
  }

  function renderCrm(body, d, hasChart) {
    destroyAll(); body.innerHTML = '';
    var T = theme(); var k = d.kpi;
    if (d.warnings && d.warnings.length) {
      var w = el('div', { class: 'lwd-note', style: 'margin:-6px 0 10px;color:var(--amber,#b7791f)' },
        '⚠ Một số khối số liệu chưa đọc được từ CSDL (' + d.warnings.length + '): ' + d.warnings.map(function (x) { return x.split(':')[0]; }).join(', '));
      body.appendChild(w);
    }
    var kp = el('div', { class: 'lwd-kpis' }); body.appendChild(kp);
    kpi(kp, 'Doanh thu thực ' + d.year, vndShort(k.revenue), vnd(k.revenue) + ' đ · WO đã duyệt', { href: '/crm/revenue?year=' + d.year, flag: deltaFlag(T, k.revenue, k.revenue_prev_ytd) });
    kpi(kp, 'Giá trị HĐ ký mới', vndShort(k.signed_value), vnd(k.signed_value) + ' đ', { href: '/crm/contracts' });
    kpi(kp, 'Doanh thu dự tính', vndShort(k.pipeline), 'WO nháp / chờ duyệt');
    kpi(kp, 'Tỷ lệ chốt báo giá', pct(k.win_rate), 'KH chấp nhận / BG đã gửi · ' + k.quotes + ' BG');
    kpi(kp, 'Khách hàng mới', String(k.new_customers || 0), 'Tạo trong năm ' + d.year, { href: '/crm/customers?status=lead' });
    kpi(kp, 'Duyệt BG đúng SLA', pct(k.approve_sla_pct), 'Trung vị ' + num(k.approve_median_h, ' giờ'), { flag: slaFlag(T, k.approve_sla_pct) });
    kpi(kp, 'Ký HĐ đúng SLA', pct(k.sign_sla_pct), 'Trung vị ' + num(k.sign_median_d, ' ngày'), { flag: slaFlag(T, k.sign_sla_pct) });
    kpi(kp, 'Triển khai WO KD đúng hạn', pct(k.crm_wo_sla_pct), k.crm_wo_overdue + ' WO đang quá hạn', { href: '/crm/work-orders?status=in_progress', flag: slaFlag(T, k.crm_wo_sla_pct) });
    kpi(kp, 'BG chờ duyệt quá hạn', String(k.pending_overdue), 'Quá ' + d.sla.quote_approve_hours + 'h chưa duyệt',
      { href: '/crm/quotations?status=pending_approval', flag: k.pending_overdue ? { icon: '!', text: 'Cần xử lý', color: T.dark ? '#FF9B9B' : '#b02828' } : null });

    var labels = d.months.map(monthLabel);
    var g = el('div', { class: 'lwd-grid' }); body.appendChild(g);

    // 1. Doanh thu theo tháng
    var c1 = card(g, 'Doanh thu theo tháng', 'Doanh thu thực (WO kinh doanh đã duyệt) và giá trị hợp đồng ký mới · VNĐ', { wide: true });
    fillTable(c1.table, ['Tháng', 'Doanh thu thực', 'Giá trị HĐ ký'], d.months.map(function (m, i) { return [monthLabel(m), vnd(d.revenue_by_month[i]), vnd(d.signed_by_month[i])]; }), [1, 2]);
    draw(c1.canvas, { type: 'bar', data: { labels: labels, datasets: [barDs('Doanh thu thực', d.revenue_by_month, T.s1), barDs('Giá trị HĐ ký', d.signed_by_month, T.s2)] },
      options: baseOptions(T, { legend: true, tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });

    // 2. Lũy kế so với cùng kỳ
    var c2 = card(g, 'Doanh thu lũy kế', 'Năm ' + d.year + ' so với năm ' + (d.year - 1) + ' · VNĐ');
    fillTable(c2.table, ['Tháng', 'Năm ' + d.year, 'Năm ' + (d.year - 1)], d.months.map(function (m, i) { return [monthLabel(m), d.cum_revenue[i] == null ? '—' : vnd(d.cum_revenue[i]), vnd(d.cum_revenue_prev[i])]; }), [1, 2]);
    draw(c2.canvas, { type: 'line', data: { labels: labels.map(function (l) { return l.split('/')[0]; }), datasets: [lineDs('Năm ' + d.year, d.cum_revenue, T.s1), lineDs('Năm ' + (d.year - 1), d.cum_revenue_prev, T.s2)] },
      options: baseOptions(T, { legend: true, tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });

    // 3. Doanh thu theo loại dịch vụ
    var c3 = card(g, 'Doanh thu theo loại dịch vụ', 'Doanh thu thực trong năm · VNĐ');
    fillTable(c3.table, ['Loại dịch vụ', 'Doanh thu'], d.by_service.map(function (s) { return [s.name, vnd(s.value)]; }), [1]);
    draw(c3.canvas, { type: 'bar', data: { labels: d.by_service.map(function (s) { return s.name; }), datasets: [barDs('Doanh thu', d.by_service.map(function (s) { return s.value; }), T.s1, { maxBarThickness: 18 })] },
      options: baseOptions(T, { indexAxis: 'y', tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });

    // 4. Doanh thu theo Sales
    var c4 = card(g, 'Doanh thu theo Sales', 'Doanh thu thực trong năm · VNĐ');
    fillTable(c4.table, ['Sales', 'Doanh thu'], d.by_sales.map(function (s) { return [s.name, vnd(s.value)]; }), [1]);
    draw(c4.canvas, { type: 'bar', data: { labels: d.by_sales.map(function (s) { return s.name; }), datasets: [barDs('Doanh thu', d.by_sales.map(function (s) { return s.value; }), T.s1, { maxBarThickness: 18 })] },
      options: baseOptions(T, { indexAxis: 'y', tick: vndShort, fmt: function (v) { return vnd(v) + ' đ'; } }) });

    hideChartsIfNoLib(body, hasChart);
  }

  // Tab "Báo giá & SLA" của Dashboard Kinh doanh (ui/sales_dash.js) — số liệu cả năm từ /crm/api/analytics
  function crmQuotes(body, d, hasChart) {
    var T = theme(); var k = d.kpi;
    var kp = el('div', { class: 'lwd-kpis' }); body.appendChild(kp);
    kpi(kp, 'Báo giá tạo trong năm', String(k.quotes || 0), 'Năm ' + d.year, { href: '/crm/quotations' });
    kpi(kp, 'Tỷ lệ chốt báo giá', pct(k.win_rate), 'KH chấp nhận / BG đã gửi');
    kpi(kp, 'Duyệt BG đúng SLA', pct(k.approve_sla_pct), 'Trung vị ' + num(k.approve_median_h, ' giờ') + ' · mục tiêu ≤' + d.sla.quote_approve_hours + 'h', { flag: slaFlag(T, k.approve_sla_pct) });
    kpi(kp, 'Gửi KH đúng SLA', pct(k.send_sla_pct), 'Trung vị ' + num(k.send_median_h, ' giờ') + ' · mục tiêu ≤' + d.sla.quote_send_hours + 'h', { flag: slaFlag(T, k.send_sla_pct) });
    kpi(kp, 'Ký HĐ đúng SLA', pct(k.sign_sla_pct), 'Trung vị ' + num(k.sign_median_d, ' ngày') + ' · mục tiêu ≤' + d.sla.contract_sign_days + ' ngày', { flag: slaFlag(T, k.sign_sla_pct) });
    kpi(kp, 'BG chờ duyệt quá hạn', String(k.pending_overdue), 'Quá ' + d.sla.quote_approve_hours + 'h chưa duyệt',
      { href: '/crm/quotations?status=pending_approval', flag: k.pending_overdue ? { icon: '!', text: 'Cần xử lý', color: T.dark ? '#FF9B9B' : '#b02828' } : null });
    var labels = d.months.map(monthLabel);
    var g = el('div', { class: 'lwd-grid' }); body.appendChild(g);
    // 5. Phễu
    var c5 = card(g, 'Phễu báo giá → hợp đồng', 'Số báo giá tạo trong năm đi tới từng bước');
    fillTable(c5.table, ['Bước', 'Số BG', '% so với BG tạo'], d.funnel.map(function (f) { return [f.label, f.value, pct(d.funnel[0].value ? 100 * f.value / d.funnel[0].value : null)]; }), [1, 2]);
    var o5 = baseOptions(T, { indexAxis: 'y' });
    o5.plugins.tooltip.callbacks.label = function (ctx) { var base = d.funnel[0].value || 1; return ' ' + ctx.parsed.x + ' BG  (' + pct(100 * ctx.parsed.x / base) + ')'; };
    draw(c5.canvas, { type: 'bar', data: { labels: d.funnel.map(function (f) { return f.label; }), datasets: [barDs('Số báo giá', d.funnel.map(function (f) { return f.value; }), T.ramp, { maxBarThickness: 22 })] }, options: o5 });

    // 6. Giá trị báo giá theo trạng thái
    var c6 = card(g, 'Giá trị báo giá theo trạng thái', 'Báo giá tạo trong năm, theo trạng thái hiện tại · VNĐ');
    fillTable(c6.table, ['Trạng thái', 'Số BG', 'Giá trị'], d.quote_status.map(function (s) { return [s.label, s.count, vnd(s.value)]; }), [1, 2]);
    var o6 = baseOptions(T, { indexAxis: 'y', tick: vndShort });
    o6.plugins.tooltip.callbacks.label = function (ctx) { var s = d.quote_status[ctx.dataIndex]; return ' ' + vnd(s.value) + ' đ  ·  ' + s.count + ' BG'; };
    draw(c6.canvas, { type: 'bar', data: { labels: d.quote_status.map(function (s) { return s.label; }), datasets: [barDs('Giá trị', d.quote_status.map(function (s) { return s.value; }), T.s1, { maxBarThickness: 18 })] }, options: o6 });

    // 7. SLA báo giá theo tháng
    var c7 = card(g, 'SLA báo giá theo tháng', '% BG được duyệt ≤' + d.sla.quote_approve_hours + 'h và gửi KH ≤' + d.sla.quote_send_hours + 'h (theo tháng tạo BG)');
    fillTable(c7.table, ['Tháng', 'Số BG', 'Duyệt đúng SLA', 'Gửi đúng SLA'], d.months.map(function (m, i) { return [monthLabel(m), d.quotes_by_month[i], pct(d.approve_sla_by_month[i]), pct(d.send_sla_by_month[i])]; }), [1, 2, 3]);
    draw(c7.canvas, { type: 'line', data: { labels: labels, datasets: [lineDs('Duyệt BG đúng SLA', d.approve_sla_by_month, T.s1), lineDs('Gửi KH đúng SLA', d.send_sla_by_month, T.s2)] },
      options: baseOptions(T, { legend: true, max: 100, tick: function (v) { return v + '%'; }, fmt: function (v) { return pct(v); } }) });

    // 8. SLA ký HĐ
    var c8 = card(g, 'SLA ký hợp đồng', 'BG được KH chấp nhận trong năm – ký HĐ trong ' + d.sla.contract_sign_days + ' ngày?');
    fillTable(c8.table, ['Tình trạng', 'Số BG'], d.sign_buckets.map(function (b) { return [b.label, b.value]; }), [1]);
    statusBar(T, c8, d.sign_buckets, 'báo giá');

    // 13. BG chờ duyệt quá SLA
    var c13 = card(g, 'Báo giá chờ duyệt quá SLA', 'Đang chờ duyệt lâu hơn ' + d.sla.quote_approve_hours + ' giờ', { tableOnly: true });
    fillTable(c13.table, ['Mã BG', 'Khách hàng', 'Đã chờ'], d.pending_overdue.map(function (q) {
      return [{ href: '/crm/quotations/' + q.id, text: q.code }, q.customer_name, q.hours >= 48 ? num(q.hours / 24, ' ngày') : num(q.hours, ' giờ')];
    }), [2]);
    hideChartsIfNoLib(body, hasChart);
  }

  // Tab "Triển khai & khách hàng" — SLA WO kinh doanh, KH mới, HĐ sắp hết hạn
  function crmOps(body, d, hasChart) {
    var T = theme(); var k = d.kpi;
    var kp = el('div', { class: 'lwd-kpis' }); body.appendChild(kp);
    kpi(kp, 'Triển khai WO KD đúng hạn', pct(k.crm_wo_sla_pct), 'WO hoàn thành trong năm ' + d.year, { href: '/crm/work-orders?status=completed', flag: slaFlag(T, k.crm_wo_sla_pct) });
    kpi(kp, 'WO KD đang quá hạn', String(k.crm_wo_overdue || 0), 'Đã duyệt / đang thực hiện', { href: '/crm/work-orders?status=in_progress',
      flag: k.crm_wo_overdue ? { icon: '!', text: 'Cần xử lý', color: T.dark ? '#FF9B9B' : '#b02828' } : null });
    kpi(kp, 'Khách hàng mới', String(k.new_customers || 0), 'Tạo trong năm ' + d.year, { href: '/crm/customers' });
    var expN = d.expiring.count.reduce(function (a, b) { return a + b; }, 0), expV = d.expiring.value.reduce(function (a, b) { return a + b; }, 0);
    kpi(kp, 'HĐ hết hạn 6 tháng tới', String(expN), vndShort(expV) + ' · cần chăm sóc gia hạn', { href: '/crm/contracts?expiring=1' });
    var labels = d.months.map(monthLabel);
    var g = el('div', { class: 'lwd-grid' }); body.appendChild(g);
    // 9. Triển khai WO kinh doanh theo tháng
    var c9 = card(g, 'SLA triển khai WO kinh doanh', 'WO hoàn thành theo tháng: đúng hạn / trễ hạn / chưa đặt hạn');
    fillTable(c9.table, ['Tháng', 'Đúng hạn', 'Trễ hạn', 'Chưa đặt hạn'], d.months.map(function (m, i) { return [monthLabel(m), d.crm_wo_on_time_by_month[i], d.crm_wo_late_by_month[i], d.crm_wo_no_deadline_by_month[i]]; }), [1, 2, 3]);
    draw(c9.canvas, { type: 'bar', data: { labels: labels, datasets: [
      barDs('Đúng hạn', d.crm_wo_on_time_by_month, T.good), barDs('Trễ hạn', d.crm_wo_late_by_month, T.critical), barDs('Chưa đặt hạn', d.crm_wo_no_deadline_by_month, T.neutral)
    ] }, options: baseOptions(T, { legend: true, stacked: true, fmt: function (v) { return v + ' WO'; } }) });

    // 10. WO KD đang triển khai theo hạn
    var c10 = card(g, 'WO kinh doanh đang triển khai', 'Đã duyệt / đang thực hiện, theo tình trạng hạn', { short: true });
    fillTable(c10.table, ['Tình trạng', 'Số WO'], d.crm_wo_open.map(function (b) { return [b.label, b.value]; }), [1]);
    statusBar(T, c10, d.crm_wo_open, 'WO');

    // 11. Khách hàng mới
    var c11 = card(g, 'Khách hàng mới theo tháng', 'Khách hàng (kể cả tiềm năng) tạo mới trong năm', { short: true });
    fillTable(c11.table, ['Tháng', 'Khách hàng mới'], d.months.map(function (m, i) { return [monthLabel(m), d.customers_by_month[i]]; }), [1]);
    draw(c11.canvas, { type: 'bar', data: { labels: labels, datasets: [barDs('Khách hàng mới', d.customers_by_month, T.s1)] },
      options: baseOptions(T, { fmt: function (v) { return v + ' KH'; } }) });

    // 12. HĐ sắp hết hạn
    var c12 = card(g, 'Hợp đồng hết hạn 6 tháng tới', 'Giá trị HĐ đang hiệu lực sẽ hết hạn – cần chăm sóc gia hạn · VNĐ', { short: true });
    fillTable(c12.table, ['Tháng', 'Số HĐ', 'Giá trị'], d.expiring.months.map(function (m, i) { return [monthLabel(m), d.expiring.count[i], vnd(d.expiring.value[i])]; }), [1, 2]);
    var o12 = baseOptions(T, { tick: vndShort });
    o12.plugins.tooltip.callbacks.label = function (ctx) { return ' ' + vnd(d.expiring.value[ctx.dataIndex]) + ' đ  ·  ' + d.expiring.count[ctx.dataIndex] + ' HĐ'; };
    draw(c12.canvas, { type: 'bar', data: { labels: d.expiring.months.map(monthLabel), datasets: [barDs('Giá trị HĐ hết hạn', d.expiring.value, T.s1)] }, options: o12 });

    hideChartsIfNoLib(body, hasChart);
  }

  // ═══════════════ DASHBOARD KỸ THUẬT ═══════════════
  function tech(rootId) {
    var root = document.getElementById(rootId); if (!root) return;
    root.classList.add('lwd-root');
    var state = { months: 6, tech: '' };
    var filters = el('div', { class: 'lwd-filters' });
    var body = el('div');
    root.appendChild(filters); root.appendChild(body);
    select(filters, 'Kỳ', [[3, '3 tháng gần nhất'], [6, '6 tháng gần nhất'], [12, '12 tháng gần nhất']], state.months, function (v) { state.months = +v; load(); });
    var techHolder = el('span', { style: 'display:contents' }); filters.appendChild(techHolder);
    var note = el('span', { class: 'lwd-note' }); filters.appendChild(note);
    function load() {
      root.classList.add('loading');
      var url = '/tech/api/analytics?months=' + state.months + (state.tech ? '&tech=' + encodeURIComponent(state.tech) : '');
      Promise.all([fetchJSON(url), loadChart()]).then(function (res) {
        root.classList.remove('loading');
        var r = res[0];
        if (!r.ok) { body.innerHTML = ''; body.appendChild(el('div', { class: 'lwd-empty' }, r.error || 'Không tải được số liệu')); return; }
        if (!techHolder.childNodes.length && r.data.technicians && r.data.technicians.length) {
          select(techHolder, 'Kỹ thuật viên', [['', 'Tất cả']].concat(r.data.technicians.map(function (u) { return [u.id, u.full_name]; })),
            state.tech, function (v) { state.tech = v; load(); });
        }
        note.textContent = (r.data.scope_mine ? 'WO của bạn · ' : '') +
          'Đúng hạn = nghiệm thu trước hạn hoàn thành của WO (hạn đã dời, nếu không có thì theo WO kinh doanh)' +
          (res[1] ? '' : ' · Không tải được thư viện biểu đồ – đang hiển thị bảng số liệu');
        renderTech(body, r.data, !!res[1]);
      }).catch(function () { root.classList.remove('loading'); });
    }
    load();
  }

  function renderTech(body, d, hasChart) {
    destroyAll(); body.innerHTML = '';
    var T = theme(); var k = d.kpi;
    var kp = el('div', { class: 'lwd-kpis' }); body.appendChild(kp);
    kpi(kp, 'WO đã nghiệm thu', String(k.done), d.months.length + ' tháng gần nhất', { href: '/wms/workorders?status=completed' });
    kpi(kp, 'Tỷ lệ đúng hạn', pct(k.on_time_pct), 'Trên các WO có đặt hạn', { flag: slaFlag(T, k.on_time_pct) });
    kpi(kp, 'WO hoàn thành trễ', String(k.late), 'Nghiệm thu sau hạn');
    kpi(kp, 'Đang mở – quá hạn', String(k.open_overdue), 'Chưa nghiệm thu, đã quá hạn',
      { href: '/wms/workorders?status=in_progress', flag: k.open_overdue ? { icon: '!', text: 'Cần xử lý', color: T.dark ? '#FF9B9B' : '#b02828' } : null });
    kpi(kp, 'Sắp đến hạn', String(k.due_soon), 'Còn ≤24 giờ');
    kpi(kp, 'Thời gian hoàn thành', num(k.median_hours != null && k.median_hours >= 48 ? k.median_hours / 24 : k.median_hours, k.median_hours != null && k.median_hours >= 48 ? ' ngày' : ' giờ'), 'Trung vị, từ lúc tạo WO');
    kpi(kp, 'Số lần dời hẹn', String(k.reschedules), 'Trong kỳ');

    var labels = d.months.map(monthLabel);
    var g = el('div', { class: 'lwd-grid' }); body.appendChild(g);

    var c1 = card(g, 'WO nghiệm thu theo tháng', 'Đúng hạn / trễ hạn / chưa đặt hạn', { wide: true });
    fillTable(c1.table, ['Tháng', 'Đúng hạn', 'Trễ hạn', 'Chưa đặt hạn', '% đúng hạn'], d.months.map(function (m, i) {
      return [monthLabel(m), d.on_time_by_month[i], d.late_by_month[i], d.no_deadline_by_month[i], pct(d.pct_by_month[i])];
    }), [1, 2, 3, 4]);
    draw(c1.canvas, { type: 'bar', data: { labels: labels, datasets: [
      barDs('Đúng hạn', d.on_time_by_month, T.good), barDs('Trễ hạn', d.late_by_month, T.critical), barDs('Chưa đặt hạn', d.no_deadline_by_month, T.neutral)
    ] }, options: baseOptions(T, { legend: true, stacked: true, fmt: function (v) { return v + ' WO'; } }) });

    var c2 = card(g, 'Tỷ lệ đúng hạn theo tháng', '% WO nghiệm thu trước hạn (trên WO có đặt hạn)');
    fillTable(c2.table, ['Tháng', '% đúng hạn'], d.months.map(function (m, i) { return [monthLabel(m), pct(d.pct_by_month[i])]; }), [1]);
    draw(c2.canvas, { type: 'line', data: { labels: labels, datasets: [lineDs('% đúng hạn', d.pct_by_month, T.s1)] },
      options: baseOptions(T, { max: 100, tick: function (v) { return v + '%'; }, fmt: function (v) { return pct(v); } }) });

    var c3 = card(g, 'WO đang mở theo tình trạng hạn', 'Chờ xử lý + đang thực hiện');
    fillTable(c3.table, ['Tình trạng', 'Số WO'], d.open_state.map(function (b) { return [b.label, b.value]; }), [1]);
    var o3 = baseOptions(T, { indexAxis: 'y' });
    o3.plugins.tooltip.callbacks.label = function (ctx) { return ' ' + ctx.parsed.x + ' WO'; };
    draw(c3.canvas, { type: 'bar', data: { labels: d.open_state.map(function (b) { return b.label; }),
      datasets: [barDs('Số WO', d.open_state.map(function (b) { return b.value; }), d.open_state.map(function (b) { return T[b.status]; }), { maxBarThickness: 22 })] }, options: o3 });

    var c4 = card(g, 'SLA theo kỹ thuật viên', 'WO nghiệm thu trong kỳ, xếp theo số lượng');
    fillTable(c4.table, ['Kỹ thuật viên', 'Đúng hạn', 'Trễ hạn', 'Chưa đặt hạn', '% đúng hạn'], d.by_tech.map(function (t) { return [t.name, t.on_time, t.late, t.no_deadline, pct(t.pct)]; }), [1, 2, 3, 4]);
    draw(c4.canvas, { type: 'bar', data: { labels: d.by_tech.map(function (t) { return t.name; }), datasets: [
      barDs('Đúng hạn', d.by_tech.map(function (t) { return t.on_time; }), T.good, { maxBarThickness: 18 }),
      barDs('Trễ hạn', d.by_tech.map(function (t) { return t.late; }), T.critical, { maxBarThickness: 18 }),
      barDs('Chưa đặt hạn', d.by_tech.map(function (t) { return t.no_deadline; }), T.neutral, { maxBarThickness: 18 })
    ] }, options: baseOptions(T, { indexAxis: 'y', legend: true, stacked: true, fmt: function (v) { return v + ' WO'; } }) });

    var c5 = card(g, 'SLA theo loại dịch vụ', 'WO nghiệm thu trong kỳ');
    fillTable(c5.table, ['Loại dịch vụ', 'Đúng hạn', 'Trễ hạn', 'Chưa đặt hạn', '% đúng hạn'], d.by_service.map(function (t) { return [t.name, t.on_time, t.late, t.no_deadline, pct(t.pct)]; }), [1, 2, 3, 4]);
    draw(c5.canvas, { type: 'bar', data: { labels: d.by_service.map(function (t) { return t.name; }), datasets: [
      barDs('Đúng hạn', d.by_service.map(function (t) { return t.on_time; }), T.good, { maxBarThickness: 18 }),
      barDs('Trễ hạn', d.by_service.map(function (t) { return t.late; }), T.critical, { maxBarThickness: 18 }),
      barDs('Chưa đặt hạn', d.by_service.map(function (t) { return t.no_deadline; }), T.neutral, { maxBarThickness: 18 })
    ] }, options: baseOptions(T, { indexAxis: 'y', legend: true, stacked: true, fmt: function (v) { return v + ' WO'; } }) });

    var c6 = card(g, 'Số lần dời hẹn theo tháng', 'Mỗi lần đổi lịch hẹn WO được tính 1 lần', { short: true });
    fillTable(c6.table, ['Tháng', 'Lần dời hẹn'], d.months.map(function (m, i) { return [monthLabel(m), d.reschedules_by_month[i]]; }), [1]);
    draw(c6.canvas, { type: 'bar', data: { labels: labels, datasets: [barDs('Lần dời hẹn', d.reschedules_by_month, T.s1)] },
      options: baseOptions(T, { fmt: function (v) { return v + ' lần'; } }) });

    var c7 = card(g, 'WO đang mở đã quá hạn', 'Xếp theo mức trễ, tối đa 15 WO', { tableOnly: true, wide: true });
    fillTable(c7.table, ['Mã WO', 'Khách hàng', 'KTV', 'Hạn', 'Trễ'], d.overdue_list.map(function (w) {
      return [{ href: '/wms/workorders/' + w.id, text: w.wo_code }, w.customer_name, w.tech_name, w.deadline, w.late_hours >= 48 ? num(w.late_hours / 24, ' ngày') : num(w.late_hours, ' giờ')];
    }), [4]);

    if (!hasChart) body.querySelectorAll('.lwd-card').forEach(function (c) {
      var b = c.children[1], t = c.children[2]; if (b && t) { b.style.display = 'none'; t.style.display = ''; }
      var btn = c.querySelector('.c-tgl'); if (btn) btn.style.display = 'none';
    });
  }

  window.LWDash = { crm: crm, tech: tech, crmQuotes: crmQuotes, crmOps: crmOps,
    _: { theme: theme, el: el, card: card, fillTable: fillTable, baseOptions: baseOptions, barDs: barDs, lineDs: lineDs,
      draw: draw, destroyAll: destroyAll, loadChart: loadChart, kpi: kpi, slaFlag: slaFlag, vnd: vnd, vndShort: vndShort,
      pct: pct, num: num, monthLabel: monthLabel, fetchJSON: fetchJSON, select: select, hideChartsIfNoLib: hideChartsIfNoLib } };
})();
