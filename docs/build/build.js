// Dựng tài liệu Word chuẩn văn bản lưu hành từ Markdown (nội dung trong docs/).
// node build.js <config.json> <pagesMap.json|-> <out.docx>
const fs = require('fs');
const path = require('path');
const D = require('docx');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, BorderStyle, ShadingType, ImageRun, Header, Footer, PageNumber, TabStopType, TabStopPosition,
  LevelFormat, PageBreak, Bookmark, InternalHyperlink, VerticalAlign, PositionalTab, PositionalTabAlignment,
  PositionalTabRelativeTo, PositionalTabLeader, TableLayoutType,
} = D;

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const pagesMap = process.argv[3] && process.argv[3] !== '-' ? JSON.parse(fs.readFileSync(process.argv[3], 'utf8')) : null;
const OUT = process.argv[4];

const C = { navy: '1F4E79', blue: '2E75B6', gray: '595959', light: 'EAF1FB', zebra: 'F5F8FC', border: 'BFBFBF', amber: 'FFF4E0', amberB: 'C98A1B' };
const FONT = 'Times New Roman';
const PAGE_W = 11906, PAGE_H = 16838, M_L = 1701, M_R = 1134, M_T = 1134, M_B = 1134;
const CW = PAGE_W - M_L - M_R; // 9071 DXA

// ── Markdown → blocks ───────────────────────────────────────────────────
function parseMd(src) {
  const lines = src.replace(/\r/g, '').split('\n');
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    let l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (l.startsWith('```')) {
      const code = []; i++;
      while (i < lines.length && !lines[i].startsWith('```')) code.push(lines[i++]);
      i++; blocks.push({ t: 'code', lines: code }); continue;
    }
    let m;
    if ((m = l.match(/^(#{1,3})\s+(.*)$/))) { blocks.push({ t: 'h', lv: m[1].length, text: m[2].trim() }); i++; continue; }
    if ((m = l.match(/^!\[(.*?)\]\((.*?)\)\s*$/))) { blocks.push({ t: 'img', cap: m[1], src: m[2] }); i++; continue; }
    if (l.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|')) {
        const r = lines[i].trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(s => s.trim().replace(/\\\|/g, '|'));
        if (!r.every(c => /^:?-{2,}:?$/.test(c))) rows.push(r);
        i++;
      }
      blocks.push({ t: 'table', rows }); continue;
    }
    if (l.startsWith('>')) {
      const q = [];
      while (i < lines.length && lines[i].startsWith('>')) q.push(lines[i++].replace(/^>\s?/, ''));
      blocks.push({ t: 'note', text: q.join(' ') }); continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const items = [];
      const ordered = /^\s*\d+\./.test(l);
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        const mm = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
        items.push({ lv: Math.min(Math.floor(mm[1].length / 2), 2), ord: /\d+\./.test(mm[2]), text: mm[3] });
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) { items[items.length - 1].text += ' ' + lines[i].trim(); i++; }
      }
      blocks.push({ t: 'list', ordered, items }); continue;
    }
    const para = [l.trim()]; i++;
    while (i < lines.length && lines[i].trim() && !/^(#|!\[|\||>|```|\s*([-*]|\d+\.)\s)/.test(lines[i])) para.push(lines[i++].trim());
    blocks.push({ t: 'p', text: para.join(' ') });
  }
  return blocks;
}

function clean(s) {
  return s.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/\\\*/g, '*').replace(/<br\s*\/?>/g, ' ');
}
function runs(text, base = {}) {
  text = clean(text);
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), font: FONT, ...base }));
    const tok = m[0];
    if (tok.startsWith('**')) out.push(new TextRun({ text: tok.slice(2, -2), bold: true, font: FONT, ...base }));
    else if (tok.startsWith('`')) out.push(new TextRun({ text: tok.slice(1, -1), font: 'Consolas', size: Math.max((base.size || 24) - 3, 16), color: '7A2E0E', ...Object.fromEntries(Object.entries(base).filter(([k]) => k !== 'size' && k !== 'font')) }));
    else out.push(new TextRun({ text: tok.slice(1, -1), italics: true, font: FONT, ...base }));
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), font: FONT, ...base }));
  return out;
}

// ── số trang ảnh ────────────────────────────────────────────────────────
function imgSize(file) {
  const b = fs.readFileSync(file);
  if (b[0] === 0x89) return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), type: 'png', data: b };
  let o = 2;
  while (o < b.length) {
    const marker = b[o + 1]; const len = b.readUInt16BE(o + 2);
    if (marker >= 0xC0 && marker <= 0xC3) return { h: b.readUInt16BE(o + 5), w: b.readUInt16BE(o + 7), type: 'jpg', data: b };
    o += 2 + len;
  }
  throw new Error('img ' + file);
}

// ── chuyển blocks → phần tử docx ────────────────────────────────────────
let figNo = 0, bmNo = 0, listInst = 0;
const tocEntries = [];
const thinB = { style: BorderStyle.SINGLE, size: 4, color: C.border };
const cellBorders = { top: thinB, bottom: thinB, left: thinB, right: thinB };

function colWidths(rows) {
  const n = Math.max(...rows.map(r => r.length));
  const len = Array(n).fill(0);
  rows.forEach(r => r.forEach((c, j) => { len[j] = Math.max(len[j], Math.min(clean(c).replace(/[*`]/g, '').length, 60)); }));
  const wts = len.map(x => Math.max(x, 6) ** 0.8);
  const sum = wts.reduce((a, b) => a + b, 0);
  let ws = wts.map(w => Math.max(Math.round(CW * w / sum), 900));
  const tot = ws.reduce((a, b) => a + b, 0);
  ws = ws.map(w => Math.round(w * CW / tot));
  ws[ws.length - 1] += CW - ws.reduce((a, b) => a + b, 0);
  return ws;
}

function mkTable(rows, opts = {}) {
  const ws = opts.widths || colWidths(rows);
  const n = ws.length;
  return new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: ws, layout: TableLayoutType.FIXED,
    rows: rows.map((r, ri) => new TableRow({
      tableHeader: ri === 0 && !opts.noHeader, cantSplit: true,
      children: Array.from({ length: n }, (_, j) => {
        const head = ri === 0 && !opts.noHeader;
        const txt = r[j] || '';
        return new TableCell({
          width: { size: ws[j], type: WidthType.DXA }, borders: cellBorders, verticalAlign: VerticalAlign.CENTER,
          margins: { top: 60, bottom: 60, left: 100, right: 100 },
          shading: head ? { type: ShadingType.CLEAR, color: 'auto', fill: C.navy } : (ri % 2 === 0 ? { type: ShadingType.CLEAR, color: 'auto', fill: C.zebra } : undefined),
          children: [new Paragraph({ spacing: { before: 0, after: 0, line: 264 }, alignment: head ? AlignmentType.CENTER : AlignmentType.LEFT,
            children: runs(txt, { size: 21, ...(head ? { bold: true, color: 'FFFFFF' } : {}) }) })],
        });
      }),
    })),
  });
}

function blocksToDocx(blocks, baseDir) {
  const out = [];
  let firstH1 = true;
  for (const b of blocks) {
    if (b.t === 'h') {
      const id = 'h' + (++bmNo);
      b.text = clean(b.text).replace(/`/g, '');
      if (b.lv <= 2) tocEntries.push({ lv: b.lv, text: b.text, id });
      const lvl = [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3][b.lv - 1];
      out.push(new Paragraph({ heading: lvl, pageBreakBefore: b.lv === 1 && !firstH1 ? true : undefined,
        children: [new Bookmark({ id, children: [new TextRun({ text: clean(b.text) })] })] }));
      if (b.lv === 1) firstH1 = false;
    } else if (b.t === 'p') {
      out.push(new Paragraph({ style: 'Body', children: runs(b.text) }));
    } else if (b.t === 'list') {
      const ref = b.ordered ? 'num' : 'bul';
      const inst = ++listInst;
      for (const it of b.items) {
        const useRef = it.ord ? 'num' : 'bul';
        out.push(new Paragraph({ style: 'ListBody', numbering: { reference: useRef, level: it.lv, instance: useRef === 'num' ? inst : undefined }, children: runs(it.text) }));
      }
    } else if (b.t === 'table') {
      out.push(mkTable(b.rows));
      out.push(new Paragraph({ spacing: { before: 0, after: 120 }, children: [] }));
    } else if (b.t === 'note') {
      out.push(new Paragraph({
        spacing: { before: 120, after: 160, line: 288 }, indent: { left: 120, right: 120 },
        shading: { type: ShadingType.CLEAR, color: 'auto', fill: C.amber },
        border: { left: { style: BorderStyle.SINGLE, size: 24, color: C.amberB, space: 8 } },
        children: runs(b.text, { size: 22 }),
      }));
    } else if (b.t === 'code') {
      b.lines.forEach((ln, k) => out.push(new Paragraph({
        spacing: { before: k === 0 ? 80 : 0, after: k === b.lines.length - 1 ? 160 : 0, line: 240 }, indent: { left: 200 },
        shading: { type: ShadingType.CLEAR, color: 'auto', fill: 'F2F2F2' }, keepLines: true,
        children: [new TextRun({ text: ln || ' ', font: 'Consolas', size: 15 })],
      })));
    } else if (b.t === 'img') {
      const f = path.resolve(baseDir, b.src);
      const im = imgSize(f);
      const maxW = 605, maxH = cfg.maxImgH || 600;
      let w = maxW, h = Math.round(im.h * maxW / im.w);
      if (h > maxH) { h = maxH; w = Math.round(im.w * maxH / im.h); }
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
        children: [new ImageRun({ type: im.type, data: im.data, transformation: { width: w, height: h },
          altText: { title: b.cap, description: b.cap, name: path.basename(f) } })] }));
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 200 },
        children: [new TextRun({ text: `Hình ${++figNo}. `, bold: true, italics: true, size: 21, font: FONT, color: C.gray }),
                   new TextRun({ text: b.cap, italics: true, size: 21, font: FONT, color: C.gray })] }));
    }
  }
  return out;
}

// ── nội dung ────────────────────────────────────────────────────────────
let md = '';
for (const part of cfg.parts) {
  let s = fs.readFileSync(part.file, 'utf8');
  if (part.dropUntil) s = s.slice(s.indexOf(part.dropUntil));
  if (part.dropFrom) { const k = s.indexOf(part.dropFrom); if (k >= 0) { const e = part.dropTo ? s.indexOf(part.dropTo, k) : -1; s = s.slice(0, k) + (e >= 0 ? s.slice(e) : ''); } }
  if (part.shift) s = s.replace(/^(#{1,3}\s+)(\d+)(\.\d*)?/gm, (m0, h, n, rest) => h + (Number(n) + part.shift) + (rest || ''));
  if (part.title) s = s.replace(/^#\s+.*$/m, '# ' + part.title);
  md += s + '\n\n';
}
const content = blocksToDocx(parseMd(md), cfg.baseDir);

// ── trang bìa, kiểm soát tài liệu, mục lục ─────────────────────────────
const P = (text, o = {}) => new Paragraph({ alignment: o.align || AlignmentType.CENTER, spacing: { before: o.before || 0, after: o.after ?? 0 },
  children: [new TextRun({ text, font: o.font || FONT, size: o.size || 24, bold: o.bold, italics: o.italics, color: o.color, characterSpacing: o.cs })] });

const meta = cfg.meta;
const cover = [
  P('CÔNG TY TNHH LEWU TECH', { size: 30, bold: true, color: C.navy }),
  P('118/127A/28 Phan Huy Ích, Phường Tân Sơn, Thành phố Hồ Chí Minh', { size: 21, color: C.gray, before: 60 }),
  new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 18, color: C.navy, space: 4 } }, spacing: { after: 1600 }, children: [] }),
  P(meta.docType, { size: 26, bold: true, color: C.blue, cs: 40, after: 240 }),
  P(meta.title, { size: 44, bold: true, color: C.navy, after: 200 }),
  P(meta.subtitle, { size: 28, italics: true, color: C.gray, after: 1400 }),
  mkTable([
    ['Mã tài liệu', meta.code], ['Phiên bản', meta.version], ['Ngày ban hành', meta.date], ['Ngày hiệu lực', meta.effective],
    ['Đơn vị soạn thảo', meta.owner], ['Phạm vi lưu hành', meta.scope],
  ], { noHeader: true, widths: [3000, CW - 3000] }),
  P(' ', { after: 1500 }),
  P(`TP. Hồ Chí Minh, tháng ${meta.month} năm ${meta.year}`, { size: 24, italics: true, after: 200 }),
  P('TÀI LIỆU NỘI BỘ – KHÔNG SAO CHÉP, PHÁT TÁN KHI CHƯA ĐƯỢC PHÉP', { size: 20, bold: true, color: 'C00000', cs: 10 }),
];

const H = (t) => new Paragraph({ style: 'FrontTitle', children: [new TextRun({ text: t })] });
const sigRow = (label, h) => new TableRow({ height: h ? { value: h, rule: 'atLeast' } : undefined, children: [label, '', '', ''].map((t, j) => new TableCell({
  width: { size: j === 0 ? 1871 : 2400, type: WidthType.DXA }, borders: cellBorders, verticalAlign: VerticalAlign.CENTER,
  margins: { top: 60, bottom: 60, left: 100, right: 100 }, shading: j === 0 ? { type: ShadingType.CLEAR, color: 'auto', fill: C.light } : undefined,
  children: [new Paragraph({ children: [new TextRun({ text: t, font: FONT, size: 22, bold: j === 0 })] })] })) });
const control = [
  H('KIỂM SOÁT TÀI LIỆU'),
  new Paragraph({ style: 'Body', children: runs('**Phê duyệt ban hành**') }),
  new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: [1871, 2400, 2400, 2400], layout: TableLayoutType.FIXED, rows: [
    new TableRow({ tableHeader: true, children: ['', 'Soạn thảo', 'Kiểm tra', 'Phê duyệt'].map((t, j) => new TableCell({
      width: { size: j === 0 ? 1871 : 2400, type: WidthType.DXA }, borders: cellBorders, shading: { type: ShadingType.CLEAR, color: 'auto', fill: C.navy },
      margins: { top: 60, bottom: 60, left: 100, right: 100 },
      children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: t, font: FONT, size: 22, bold: true, color: 'FFFFFF' })] })] })) }),
    sigRow('Chữ ký', 1300), sigRow('Họ và tên'), sigRow('Chức vụ'), sigRow('Ngày'),
  ] }),
  new Paragraph({ spacing: { after: 200 }, children: [] }),
  new Paragraph({ style: 'Body', children: runs('**Theo dõi sửa đổi**') }),
  mkTable([['Phiên bản', 'Ngày', 'Nội dung sửa đổi', 'Người thực hiện'], ...meta.revisions, ['', '', '', ''], ['', '', '', '']], { widths: [1300, 1500, 4471, 1800] }),
  new Paragraph({ spacing: { after: 200 }, children: [] }),
  new Paragraph({ style: 'Body', children: runs('**Nơi nhận / phân phối**') }),
  ...meta.distribution.map(d => new Paragraph({ style: 'ListBody', numbering: { reference: 'bul', level: 0 }, children: runs(d) })),
  new Paragraph({ style: 'Body', spacing: { before: 200 }, children: runs('*Bản điện tử trên hệ thống quản lý tài liệu là bản có hiệu lực. Bản in chỉ có giá trị tham khảo khi không có dấu kiểm soát.*', { size: 21, color: C.gray }) }),
];

const toc = [
  new Paragraph({ children: [new PageBreak()] }),
  H('MỤC LỤC'),
  ...tocEntries.map(e => new Paragraph({
    style: e.lv === 1 ? 'TOC1x' : 'TOC2x',
    tabStops: [{ type: TabStopType.RIGHT, position: CW, leader: 'dot' }],
    children: [new InternalHyperlink({ anchor: e.id, children: [new TextRun({ text: e.text, font: FONT })] }),
               new TextRun({ text: '\t' + (pagesMap ? (pagesMap[e.id] ?? '') : '0'), font: FONT })],
  })),
];

// ── đầu trang / chân trang ──────────────────────────────────────────────
const header = new Header({ children: [new Paragraph({
  border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: C.navy, space: 4 } },
  tabStops: [{ type: TabStopType.RIGHT, position: CW }],
  children: [new TextRun({ text: 'CÔNG TY TNHH LEWU TECH', bold: true, size: 18, font: FONT, color: C.navy }),
             new TextRun({ text: `\t${meta.code}  |  Phiên bản ${meta.version}`, size: 18, font: FONT, color: C.gray })] })] });
const footer = new Footer({ children: [new Paragraph({
  border: { top: { style: BorderStyle.SINGLE, size: 4, color: C.border, space: 4 } },
  tabStops: [{ type: TabStopType.RIGHT, position: CW }],
  children: [new TextRun({ text: `${meta.short} – Tài liệu nội bộ`, size: 18, font: FONT, color: C.gray, italics: true }),
             new TextRun({ children: ['\tTrang ', PageNumber.CURRENT, ' / ', PageNumber.TOTAL_PAGES], size: 18, font: FONT, color: C.gray })] })] });

const bulletLv = (lv) => ({ level: lv, format: LevelFormat.BULLET, text: ['•', '–', '▪'][lv], alignment: AlignmentType.LEFT,
  style: { paragraph: { indent: { left: 567 + lv * 397, hanging: 283 } } } });
const numLv = (lv) => ({ level: lv, format: lv === 0 ? LevelFormat.DECIMAL : LevelFormat.LOWER_LETTER, text: lv === 0 ? '%1.' : '%2)', alignment: AlignmentType.LEFT,
  style: { paragraph: { indent: { left: 567 + lv * 397, hanging: 340 } } } });

const doc = new Document({
  creator: 'Công ty TNHH LewuTech', title: `${meta.title} – ${meta.docType}`, description: meta.code,
  styles: {
    default: { document: { run: { font: FONT, size: 24 } } },
    paragraphStyles: [
      { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: C.navy },
        paragraph: { spacing: { before: 120, after: 200 }, keepNext: true, keepLines: true, outlineLevel: 0,
          border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: C.blue, space: 4 } } } },
      { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: C.navy }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, keepLines: true, outlineLevel: 1 } },
      { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 24, bold: true, italics: true, color: C.blue }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
      { id: 'Body', name: 'Body Text LWT', basedOn: 'Normal', run: { font: FONT, size: 24 },
        paragraph: { spacing: { before: 0, after: 120, line: 300 }, alignment: AlignmentType.JUSTIFIED } },
      { id: 'ListBody', name: 'List LWT', basedOn: 'Normal', run: { font: FONT, size: 24 }, paragraph: { spacing: { before: 0, after: 80, line: 288 } } },
      { id: 'FrontTitle', name: 'Front Title', basedOn: 'Normal', run: { font: FONT, size: 28, bold: true, color: C.navy },
        paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 120, after: 280 } } },
      { id: 'TOC1x', name: 'TOC Level 1', basedOn: 'Normal', run: { font: FONT, size: 24, bold: true }, paragraph: { spacing: { before: 100, after: 30 } } },
      { id: 'TOC2x', name: 'TOC Level 2', basedOn: 'Normal', run: { font: FONT, size: 23 }, paragraph: { spacing: { before: 0, after: 20 }, indent: { left: 425 } } },
    ],
  },
  numbering: { config: [
    { reference: 'bul', levels: [0, 1, 2].map(bulletLv) },
    { reference: 'num', levels: [0, 1, 2].map(numLv) },
  ] },
  sections: [
    { properties: { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: M_T, bottom: M_B, left: M_L, right: M_R } } }, children: cover },
    { properties: { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: M_T, bottom: M_B, left: M_L, right: M_R, header: 567, footer: 567 } } },
      headers: { default: header }, footers: { default: footer },
      children: [...control, ...toc, new Paragraph({ children: [new PageBreak()] }), ...content] },
  ],
});

Packer.toBuffer(doc).then(buf => { fs.writeFileSync(OUT, buf); fs.writeFileSync(OUT + '.toc.json', JSON.stringify(tocEntries)); console.log('ok', OUT, tocEntries.length, 'toc', figNo, 'figs'); });
