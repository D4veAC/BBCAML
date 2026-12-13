"""Independent, offline arithmetic and split check. Run: python verifikasi.py"""
from collections import Counter
import csv, json, re, unicodedata
from pathlib import Path
from urllib.parse import urlparse

P = Path(__file__).resolve().parent
CLASSES=('positif','netral','negatif')
def rows(name):
    with (P/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def check(pairs,expected):
    c=Counter(pairs);n=sum(c.values());scores=[]
    for k in CLASSES:
        denom=sum(c[k,t]+c[t,k] for t in CLASSES);scores.append(2*c[k,k]/denom if denom else 0.)
    assert (n,sum(c[k,k] for k in CLASSES))==(expected['n'],expected['benar'])
    assert abs(sum(scores)/3-expected['macro_f1'])<1e-10

def main():
    a=rows('berita_label.csv');b=rows('prediksi_lokal.csv');external=rows('uji_bca_cnbc.csv');summary=json.loads((P/'hasil_lokal.json').read_text());seen={}; s='split_lokal'
    assert len(a)==len({x['judul'] for x in a})==len({x['url'] for x in a})==1397 and len({x['tanggal'] for x in a})==609
    assert all(urlparse(x['url']).hostname=='news.google.com' and urlparse(x['url']).path.startswith('/rss/') for x in a)
    assert [x['id'] for x in a]==[x['id'] for x in b] and Counter(x['label_ai'] for x in a)==summary['distribusi_label_ai']
    gold=[x for x in a if x['label_manusia_cnbc']];assert len(gold)==10 and all(x['asal_split_cnbc']=='uji_bca' and x[s] not in ('latih','validasi','uji') for x in gold)
    for x in a:
        if x[s] not in ('latih','validasi','uji'):continue
        assert x['label_ai'] in CLASSES
        t=x['judul'];sfx=' - '+x['media'];t=t[:-len(sfx)] if t.casefold().endswith(sfx.casefold()) else t
        group=' '.join(re.findall(r'[^\W\d_]+',unicodedata.normalize('NFKC',t).casefold()));assert group not in seen;seen[group]=x[s]
        assert x[s]==('uji' if x['tanggal']>='2025-10-01' else 'validasi' if x['tanggal']>='2025-07-01' else 'latih')
    for k,col in [('awal','model_awal'),('cnbc','model_cnbc'),('adaptasi_lokal','model_adaptasi_lokal')]:
        check(((x['label_ai'],y[col]) for x,y in zip(a,b) if x[s]=='uji'),summary['uji_lokal_ai_Q4_2025'][k])
    check(((x['label_acuan'],x['tuned']) for x in external),summary['uji_114_manusia_cnbc']['cnbc']); print('OK: source URLs, annotations, held-out splits and macro-F1.')
if __name__=='__main__':main()
