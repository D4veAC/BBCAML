"""Train only the classifier on local AI labels. Validate by date and preserve human references."""
import argparse, csv, json
from collections import Counter
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import save_file
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from prediksi import buka, HERE, LABELS


def baca(file):
    with (HERE/file).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))


def scores(y,p):
    if not len(y): return {'n':0}
    return {'n':len(y),'benar':sum(int(a==b) for a,b in zip(y,p)),'akurasi':float(accuracy_score(y,p)),
            'macro_f1':float(f1_score(y,p,labels=LABELS,average='macro',zero_division=0)),
            'f1_per_kelas':dict(zip(LABELS,map(float,f1_score(y,p,labels=LABELS,average=None,zero_division=0)))),
            'matriks_baris_acuan':confusion_matrix(y,p,labels=LABELS).tolist()}


def features(titles):
    tok,m=buka();h=np.empty((len(titles),m.config.hidden_size),np.float32);sort=sorted(range(len(titles)),key=lambda i:len(titles[i]))
    with torch.inference_mode():
        for j in range(0,len(sort),32):
            b=sort[j:j+32];v=tok([titles[i] for i in b],padding=True,truncation=True,max_length=512,return_tensors='pt');h[b]=m.bert(**v).pooler_output.numpy()
    return h,m.classifier.weight.detach().numpy(),m.classifier.bias.detach().numpy()


def main(out,cache=None):
    out.mkdir(parents=True,exist_ok=True)
    if any((out/f).exists() for f in ('hasil_lokal.json','prediksi_lokal.csv','kepala-lokal.safetensors')):raise FileExistsError('Gunakan direktori keluaran baru')
    ds=baca('berita_label.csv');bench=baca('uji_bca_cnbc.csv');before=baca('prediksi_cnbc.csv');L=len(ds); assert [a['id'] for a in ds]==[a['id'] for a in before]
    titles=[r['judul'] for r in ds+bench];torch.manual_seed(42);torch.set_num_threads(4)
    if cache is None:x,w,b=features(titles)
    else:
        with np.load(cache,allow_pickle=False) as z:
            assert z['titles'].tolist()==titles;x,w,b=z['x'],z['w'],z['b']
    x=torch.from_numpy(x);head=torch.nn.Linear(x.shape[1],3);head.load_state_dict({'weight':torch.from_numpy(w),'bias':torch.from_numpy(b)})
    def predict():
        with torch.no_grad(): return np.asarray(LABELS)[head(x).argmax(1).numpy()]
    dec0=predict();assert dec0.tolist()==[r['model_cnbc'] for r in before]+[r['tuned'] for r in bench]
    ix={s:np.array([i for i,r in enumerate(ds) if r['split_lokal']==s]) for s in ('latih','validasi','uji')};ys=np.array([r['label_ai'] for r in ds]);yc=torch.tensor([LABELS.index(s) if s in LABELS else -1 for s in ys]);tr,de,te=[ix[k] for k in ('latih','validasi','uji')]
    assert max(ds[i]['tanggal'] for i in tr)<min(ds[i]['tanggal'] for i in de) and max(ds[i]['tanggal'] for i in de)<min(ds[i]['tanggal'] for i in te)
    assert not any(ds[i]['label_manusia_cnbc'] for i in np.r_[tr,de,te]);assert all(yc[i]>=0 for i in np.r_[tr,de,te]);
    # Start at the financial checkpoint; pick an epoch only on validation, including the unmodified classifier.
    best=0;history=[scores(ys[de],dec0[de])['macro_f1']];state={k:v.clone() for k,v in head.state_dict().items()}; opt=torch.optim.AdamW(head.parameters(),lr=.001,weight_decay=.01);cw=torch.bincount(yc[tr]).float().rsqrt();loss=torch.nn.CrossEntropyLoss(weight=cw)
    for epoch in range(1,21):
        for idx in torch.from_numpy(tr)[torch.randperm(len(tr))].split(32):
            opt.zero_grad();loss(head(x[idx]),yc[idx]).backward();opt.step()
        pred=predict()[de];history.append(float(f1_score(ys[de],pred,labels=LABELS,average='macro',zero_division=0)))
        if history[-1]>history[best]:best=epoch;state={k:v.clone() for k,v in head.state_dict().items()}
    head.load_state_dict(state);save_file(state,str(out/'kepala-lokal.safetensors'));after=predict();base=np.array([r['model_awal'] for r in before]);all_rel=np.flatnonzero(np.isin(ys,LABELS));matched=np.array([i for i,r in enumerate(ds) if r['label_manusia_cnbc']]);hm=[ds[i]['label_manusia_cnbc'] for i in matched];hmrel=np.array([i for i in matched if ys[i] in LABELS]);by=[r['label_acuan'] for r in bench]
    results={'urutan_kelas':LABELS,'jumlah_korpus':L,'distribusi_label_ai':dict(Counter(ys)),'jumlah_split':dict(Counter(r['split_lokal'] for r in ds)),'epoch_terpilih':best,'macro_f1_validasi_per_epoch':history,'uji_lokal_ai_Q4_2025':{k:scores(ys[te],a[te]) for k,a in [('awal',base),('cnbc',dec0),('adaptasi_lokal',after)]},
     'model_beku_seluruh_relevan_vs_ai':{k:scores(ys[all_rel],a[all_rel]) for k,a in [('awal',base),('cnbc',dec0)]},'uji_114_manusia_cnbc':{k:scores(by,a) for k,a in [('awal',[r['awal'] for r in bench]),('cnbc',dec0[L:]),('adaptasi_lokal',after[L:])]},'judul_yang_cocok_dengan_label_manusia':{'asal':dict(Counter(ds[i]['asal_split_cnbc'] for i in matched)),'model_cnbc':scores(hm,dec0[matched]),'adaptasi_lokal':scores(hm,after[matched]),'ai_vs_manusia_hanya_relevan':scores([ds[i]['label_manusia_cnbc'] for i in hmrel],ys[hmrel])}}
    (out/'hasil_lokal.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8');
    with (out/'prediksi_lokal.csv').open('w',encoding='utf8',newline='') as f:
        wri=csv.writer(f,lineterminator='\n');wri.writerow(['id','split_lokal','model_awal','model_cnbc','model_adaptasi_lokal']);wri.writerows((r['id'],r['split_lokal'],base[i],dec0[i],after[i]) for i,r in enumerate(ds))
    print('Best epoch:',best)
    for key in ('uji_lokal_ai_Q4_2025','uji_114_manusia_cnbc'): print(key,[(k,a['n'],round(a['akurasi'],4),round(a['macro_f1'],4)) for k,a in results[key].items()])
    print('Matched across archives',[(k,a.get('n'),a.get('benar')) for k,a in results['judul_yang_cocok_dengan_label_manusia'].items()]); print('Frozen financial model vs locally relevant AI reference:',results['model_beku_seluruh_relevan_vs_ai']['cnbc'])

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('output',type=Path);ap.add_argument('--cache',type=Path,help='Optional precomputed, ordered financial embeddings');args=ap.parse_args();main(args.output,args.cache)
