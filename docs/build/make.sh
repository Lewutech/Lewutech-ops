#!/usr/bin/env bash
# Dựng lại tài liệu Word từ Markdown trong docs/ (cần Node + thư viện docx, LibreOffice, poppler-utils).
#   cd docs/build && bash make.sh            # dựng cả 3 tài liệu vào ../word/
# Dựng 2 lần: lần 1 dàn trang để lấy số trang các mục, lần 2 điền số trang thật vào Mục lục.
set -e
cd "$(dirname "$0")"
build() {
  K=$1; NAME=../word/$2
  node build.js cfg_$K.json - /tmp/p1_$K.docx >/dev/null
  (cd /tmp && soffice --headless --convert-to pdf p1_$K.docx >/dev/null 2>&1)
  python3 pages.py /tmp/p1_$K.pdf /tmp/p1_$K.docx.toc.json /tmp/map_$K.json
  node build.js cfg_$K.json /tmp/map_$K.json "$NAME" && rm -f "$NAME.toc.json"
}
build HDSD LWT-HD-01_Huong_dan_su_dung_LewuTech_Ops.docx
build QT   LWT-QT-01_Bo_quy_trinh_van_hanh_LewuTech_Ops.docx
build TL   LWT-TL-01_Tai_lieu_ky_thuat_LewuTech_Ops.docx
