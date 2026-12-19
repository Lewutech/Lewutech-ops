import json, subprocess, sys, re, unicodedata
pdf, tocf, out = sys.argv[1:4]
toc = json.load(open(tocf))
n = int(re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout).group(1))
norm = lambda s: re.sub(r'\s+', ' ', unicodedata.normalize('NFC', s)).strip()
pages = [[norm(l) for l in subprocess.run(['pdftotext', '-layout', '-f', str(p), '-l', str(p), pdf, '-'], capture_output=True, text=True).stdout.split('\n') if l.strip()] for p in range(1, n + 1)]
res, cur, miss = {}, 1, []
for e in toc:
    t = norm(e['text']); found = None
    for p in range(cur, n + 1):
        for l in pages[p - 1]:
            if l == t or (len(l) > 25 and t.startswith(l) and '....' not in l):
                found = p; break
        if found: break
    if found: res[e['id']] = found; cur = found
    else: miss.append(t)
json.dump(res, open(out, 'w')); print('pages', n, 'mapped', len(res), '/', len(toc), 'missing', miss[:5])
