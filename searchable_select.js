/* searchable_select.js — Ô chọn có gợi ý khi gõ (phản ánh user: "Hầu hết các
 * nội dung nào có lọc thông tin lựa chọn thì nên cho phép nhập gợi ý").
 *
 * Tự động biến các <select class="mi|fi"> có nhiều lựa chọn (>= 7) hoặc có
 * thuộc tính data-search thành ô gõ-để-tìm. Thẻ <select> gốc vẫn được giữ lại
 * (ẩn) làm nguồn dữ liệu, nên mọi code cũ đọc/gán sel.value, onchange="..."
 * vẫn hoạt động bình thường. Tìm kiếm không phân biệt dấu (gõ "kho tong" ra
 * "Kho Tổng"). Bỏ qua các select có data-nosearch hoặc multiple.
 */
(function () {
  if (window.__ssLoaded) return;
  window.__ssLoaded = true;
  var MIN_OPTIONS = 5;
  // Ô chọn dữ liệu danh mục (KH, NCC, kho, SP, người dùng, dịch vụ, báo giá,
  // hợp đồng, PO, tỉnh, nhóm...) luôn có gợi ý dù lúc tải trang còn ít lựa chọn
  var MASTER_RE = /(cust|khach|supplier|sup|ncc|wh|warehouse|kho|prod|product|item|user|tech|ktv|sales|staff|assign|leader|team|svc|service|dichvu|quote|quotation|contract|hd|po\b|po[A-Z_]|pr[A-Z_]|province|tinh|group|grp|categ|cat[A-Z_]|site|serial|rma|wo[A-Z_]|ticket|type)/i;
  var css = document.createElement('style');
  css.textContent =
    '.ss-hidden{display:none!important}' +
    '.ss-wrap{position:relative;display:block;width:100%}' +
    '.ss-wrap.ss-off{display:none}' +
    '.ss-input{width:100%;box-sizing:border-box;padding-right:22px!important;text-overflow:ellipsis}' +
    '.ss-caret{position:absolute;right:8px;top:50%;transform:translateY(-50%);pointer-events:none;font-size:9px;opacity:.55}' +
    '.ss-list{position:fixed;z-index:10000;max-height:260px;overflow-y:auto;background:var(--surface,#fff);color:var(--text,#111);' +
    'border:1px solid var(--border,#ccc);border-radius:8px;padding:4px;box-shadow:0 8px 24px rgba(0,0,0,.18);font-size:12px}' +
    '.ss-opt{padding:6px 10px;border-radius:6px;cursor:pointer;line-height:1.35}' +
    '.ss-opt.ss-act,.ss-opt:hover{background:var(--surface2,#eef2f7)}' +
    '.ss-opt.ss-sel{font-weight:600}' +
    '.ss-empty{padding:6px 10px;color:var(--muted,#888)}';
  document.head.appendChild(css);

  function norm(s) {
    return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '')
      .replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  }
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; });
  }

  var list = null, cur = null;
  function closeList() { if (list) { list.remove(); list = null; } cur = null; }

  function enhance(sel) {
    if (sel.dataset.ssDone || sel.multiple || sel.hasAttribute('data-nosearch')) return;
    var key = (sel.id || '') + ' ' + (sel.name || '');
    if (!sel.hasAttribute('data-search') && sel.options.length < MIN_OPTIONS && !MASTER_RE.test(key)) return;
    // Bỏ qua select ẩn của ô chọn sản phẩm (đã có tìm kiếm riêng)
    if (sel.parentElement && sel.parentElement.querySelector('.line-prod-results')) return;
    sel.dataset.ssDone = '1';

    var wrap = document.createElement('span');
    wrap.className = 'ss-wrap';
    var inp = document.createElement('input');
    inp.type = 'text';
    inp.autocomplete = 'off';
    // Chỉ chép lớp trình bày (mi, fi…) sang ô gõ tìm. Lớp nghiệp vụ (cwProduct, inc-new, sr-p…) phải ở lại riêng
    // trên <select>: trước đây ô gõ cũng mang lớp đó và đứng trước <select> nên querySelector('.cwProduct') lấy nhầm
    // ô gõ → .value / .selectedOptions undefined (lỗi "Cannot read properties of undefined (reading '0')" khi nghiệm thu).
    var STYLE = { mi: 1, fi: 1, sm: 1, 'mi-sm': 1 };
    inp.className = ((sel.className || 'mi').split(/\s+/).filter(function (c) { return STYLE[c]; }).join(' ') || 'mi') + ' ss-input';
    if (sel.getAttribute('style')) inp.setAttribute('style', sel.getAttribute('style').replace(/display\s*:\s*none;?/i, ''));
    inp.placeholder = 'Gõ để tìm...';
    if (sel.id) inp.id = sel.id + '__ss';
    var caret = document.createElement('span');
    caret.className = 'ss-caret';
    caret.textContent = '▼';
    if (sel.classList.contains('fi')) {
      wrap.style.display = 'inline-block';
      wrap.style.width = 'auto';
      wrap.style.minWidth = Math.max(sel.offsetWidth || 0, 170) + 'px';
    }
    sel.parentNode.insertBefore(wrap, sel);
    wrap.appendChild(inp);
    wrap.appendChild(caret);
    wrap.appendChild(sel);
    var wasHidden = sel.style.display === 'none';
    sel.classList.add('ss-hidden');
    if (wasHidden) wrap.classList.add('ss-off');

    function text() {
      var o = sel.options[sel.selectedIndex];
      return o ? o.text.trim() : '';
    }
    function sync() {
      if (document.activeElement !== inp) inp.value = (sel.value === '' && /^--/.test(text())) ? '' : text();
      var o = sel.options[sel.selectedIndex];
      if (o && sel.value === '' && /^--/.test(o.text)) inp.placeholder = o.text.trim() + ' (gõ để tìm)';
      inp.disabled = sel.disabled;
    }
    sel.__ssSync = sync;

    // Đồng bộ khi code gán sel.value / sel.selectedIndex trực tiếp
    ['value', 'selectedIndex'].forEach(function (prop) {
      var d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
      try {
        Object.defineProperty(sel, prop, {
          configurable: true,
          get: function () { return d.get.call(this); },
          set: function (v) { d.set.call(this, v); sync(); }
        });
      } catch (e) {}
    });
    sel.addEventListener('change', sync);
    new MutationObserver(function () {
      sync();
      wrap.classList.toggle('ss-off', sel.style.display === 'none');
    }).observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'style'] });

    function choose(opt) {
      var changed = sel.value !== opt.value;
      sel.value = opt.value;
      inp.value = opt.text.trim();
      closeList();
      if (changed) sel.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function render(filter) {
      closeList();
      cur = sel;
      list = document.createElement('div');
      list.className = 'ss-list';
      var terms = norm(filter).split(/\s+/).filter(Boolean);
      var opts = Array.prototype.slice.call(sel.options).filter(function (o) {
        if (o.disabled && o.value === '') return false;
        if (!terms.length) return true;
        var t = norm(o.text);
        return terms.every(function (x) { return t.indexOf(x) >= 0; });
      });
      if (!opts.length) {
        list.innerHTML = '<div class="ss-empty">Không tìm thấy kết quả phù hợp</div>';
      } else {
        list.innerHTML = opts.slice(0, 200).map(function (o, i) {
          return '<div class="ss-opt' + (o.selected ? ' ss-sel' : '') + (i === 0 && terms.length ? ' ss-act' : '') +
            '" data-i="' + o.index + '">' + esc(o.text.trim()) + '</div>';
        }).join('');
      }
      document.body.appendChild(list);
      place();
      list.addEventListener('mousedown', function (e) {
        var el = e.target.closest('.ss-opt');
        e.preventDefault();
        if (el) choose(sel.options[+el.dataset.i]);
      });
    }
    function place() {
      if (!list) return;
      var r = inp.getBoundingClientRect();
      var below = window.innerHeight - r.bottom;
      list.style.left = r.left + 'px';
      list.style.width = Math.max(r.width, 220) + 'px';
      if (below < 200 && r.top > below) {
        list.style.top = '';
        list.style.bottom = (window.innerHeight - r.top + 2) + 'px';
      } else {
        list.style.bottom = '';
        list.style.top = (r.bottom + 2) + 'px';
      }
    }
    function move(dir) {
      if (!list) return;
      var items = list.querySelectorAll('.ss-opt');
      if (!items.length) return;
      var idx = -1;
      items.forEach(function (el, i) { if (el.classList.contains('ss-act')) idx = i; });
      if (idx >= 0) items[idx].classList.remove('ss-act');
      idx = Math.max(0, Math.min(items.length - 1, idx + dir));
      items[idx].classList.add('ss-act');
      items[idx].scrollIntoView({ block: 'nearest' });
    }

    inp.addEventListener('focus', function () { inp.select(); render(''); });
    inp.addEventListener('click', function () { if (!list || cur !== sel) render(''); });
    inp.addEventListener('input', function () { render(inp.value); });
    inp.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); if (!list) render(''); move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      else if (e.key === 'Enter') {
        if (list) {
          var a = list.querySelector('.ss-act') || list.querySelector('.ss-opt');
          if (a) { e.preventDefault(); choose(sel.options[+a.dataset.i]); }
        }
      } else if (e.key === 'Escape') { closeList(); inp.value = text(); }
      else if (e.key === 'Tab') { closeList(); }
    });
    inp.addEventListener('blur', function () {
      setTimeout(function () {
        if (cur === sel) closeList();
        if (inp.value.trim() === '') {
          var empty = Array.prototype.find.call(sel.options, function (o) { return o.value === ''; });
          if (empty && sel.value !== '') { sel.value = ''; sel.dispatchEvent(new Event('change', { bubbles: true })); }
        }
        sync();
      }, 120);
    });
    sync();
  }

  function scan(root) {
    (root || document).querySelectorAll('select.mi, select.fi, select[data-search]').forEach(enhance);
  }
  window.enhanceSearchableSelects = scan;

  window.addEventListener('scroll', function (e) {
    if (list && !list.contains(e.target)) closeList();
  }, true);
  window.addEventListener('resize', closeList);

  function start() {
    scan(document);
    var t = null;
    new MutationObserver(function (muts) {
      var need = muts.some(function (m) {
        // Thêm option vào select chưa có gợi ý (danh sách nạp sau bằng JS) → xét lại
        if (m.target && m.target.tagName === 'SELECT' && !m.target.dataset.ssDone) return true;
        return Array.prototype.some.call(m.addedNodes, function (n) {
          return n.nodeType === 1 && (n.tagName === 'SELECT' || n.tagName === 'OPTION' || (n.querySelector && n.querySelector('select')));
        });
      });
      if (!need) return;
      clearTimeout(t);
      t = setTimeout(function () { scan(document); }, 50);
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
