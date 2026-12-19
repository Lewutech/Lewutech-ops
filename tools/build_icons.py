# -*- coding: utf-8 -*-
"""Sinh ui_icons.js tu bo icon Lucide (lucide-static, giay phep ISC).
  npm pack lucide-static@0.460.0 && tar xzf lucide-static-*.tgz
  python3 tools/build_icons.py package/icons
"""
import re, json, sys
import os
HERE=os.path.dirname(os.path.abspath(__file__))
SRC=(sys.argv[1] if len(sys.argv)>1 else 'node_modules/lucide-static/icons').rstrip('/')+'/'
EMOJI = {
 '✕':'x','✖':'x','✗':'x','❌':'x','✓':'check','✔':'check','✅':'circle-check','⛔':'ban','⚠':'triangle-alert','🚨':'siren',
 '⬇':'download','⬆':'upload','✏':'pencil','✎':'pencil','🔧':'wrench','🛠':'hammer','📋':'clipboard-list','📍':'map-pin','💾':'save',
 '☀':'sun','🌙':'moon','📦':'package','🖨':'printer','📅':'calendar','📆':'calendar','📡':'radio-tower','🔄':'refresh-cw','🔁':'repeat',
 '📁':'folder','📂':'folder','🗂':'layers','🗃':'archive','👤':'user','👥':'users','👁':'eye','🙈':'eye-off','📝':'file-pen-line','⚙':'settings',
 '🔒':'lock','🔓':'lock-open','🔑':'key-round','📊':'chart-column','📈':'trending-up','💹':'chart-line','📄':'file-text','📃':'scroll-text',
 '📑':'files','🧾':'receipt','💰':'wallet','💳':'credit-card','📥':'inbox','📤':'send','🔍':'search','🔎':'search','📎':'paperclip',
 '🎫':'ticket','☰':'menu','🏷':'tag','🏢':'building-2','🏬':'warehouse','🏭':'factory','🏛':'landmark','💼':'briefcase','👑':'crown',
 '🔗':'link','🚗':'car','🚚':'truck','💻':'laptop','🖥':'monitor','🔔':'bell','🎨':'palette','🕐':'clock','🕘':'history','⏱':'clock',
 '📷':'camera','📸':'camera','↩':'undo-2','🧰':'briefcase-business','🌱':'sprout','🌐':'globe','🗺':'map','⇄':'arrow-left-right','↻':'rotate-cw','↺':'rotate-ccw','🔃':'refresh-cw',
 '🧮':'calculator','🔖':'bookmark','🔌':'plug','⚡':'zap','💬':'message-square','🎧':'headset','♻':'recycle','🛒':'shopping-cart',
 '📒':'notebook-tabs','🧩':'puzzle','📏':'ruler','％':'percent','⏸':'hourglass','ℹ':'info','🎉':'circle-check','📌':'map-pin','🔙':'undo-2',
}
EXTRA=['layout-dashboard','chevron-down','chevron-left','chevron-right','plus','trash-2','log-out','file-spreadsheet','send','circle-alert',
 'info','circle-x','hourglass','gauge','boxes','arrow-right-left','file-check','user-check','list-checks','house','user-plus','shield-check','filter','ellipsis','external-link','copy','phone','mail','circle-dot','rotate-ccw','rotate-cw','panel-left','arrow-left','reply','bell-off','message-circle','smile-plus','quote']
names=sorted(set(EMOJI.values())|set(EXTRA))
P={}
for n in names:
    s=open(SRC+n+'.svg').read()
    inner=re.search(r'>\s*(.*)</svg>',s,re.S).group(1)
    P[n]=re.sub(r'\s+',' ',inner).replace(' />','/>').strip()
js=open(os.path.join(HERE,'ui_icons.tpl.js'),encoding='utf-8').read().replace('/*PATHS*/',json.dumps(P,ensure_ascii=False,separators=(',',':'))).replace('/*EMOJI*/',json.dumps(EMOJI,ensure_ascii=False,separators=(',',':')))
open(os.path.join(HERE,'..','ui_icons.js'),'w',encoding='utf-8').write(js)
print(len(P),'icons',len(js),'bytes')
