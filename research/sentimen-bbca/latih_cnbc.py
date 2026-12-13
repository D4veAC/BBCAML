"""Partial supervised fine-tuning on Indonesian financial headlines (CPU). See README.md."""
import argparse, collections, csv, hashlib, json, os, random, re, unicodedata
from pathlib import Path
from urllib.request import urlopen
import numpy as np
import torch
from torch.nn.utils.rnn import pad_sequence
from transformers import AutoModelForSequenceClassification, AutoTokenizer, __version__ as hf_version

HERE=Path(__file__).resolve().parent
REV='80ccb4c2817cf976534ac491020a9572e5dae54f'
MODEL='mdhugol/indonesia-bert-sentiment-classification'
SOURCE='https://raw.githubusercontent.com/triagungj/CNBCI-Sentiment-Analysis/54ed3eea4868d7366bd0ea4ed24d68b12f971d6a/Dataset/dataset.csv'
SHA='6f3aac29290dee1de2f9740e5e41c7081bd6e6ea631b3edf6cba67559456bc0a'
LABELS=('positif','netral','negatif'); SEED=42; BATCH=32
TARGET=re.compile(r'\b(?:bbca|bca|bank central asia)\b',re.I)

def norm(s):
    s=unicodedata.normalize('NFKC',s).casefold()
    return ' '.join(re.findall(r'[^\W\d_]+',s,flags=re.UNICODE))

def inputs(cache):
    source=cache/'cnbc-dataset.csv'
    if not source.exists():
        with urlopen(SOURCE,timeout=30) as r: raw=r.read()
        if hashlib.sha256(raw).hexdigest()!=SHA: raise ValueError('Unexpected source SHA-256')
        source.write_bytes(raw)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    local=[]; local_keys=set()
    with (HERE/'berita_label.csv').open(encoding='utf-8-sig',newline='') as f:
        for a in csv.DictReader(f):
            t=a['judul']; local.append(dict(title=t,date=a['tanggal'],split='local',y=-1));local_keys.update((norm(t),norm(t.removesuffix(' - '+a['media']))))
    if not local or len({r['title'] for r in local})!=len(local):raise ValueError('Check local corpus')
    groups=collections.defaultdict(list)
    with source.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            day=r['tanggal'].replace('/','-'); t=r['judul'].strip(); y=LABELS.index(r['sentimen'].strip().lower()); assert re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) and t
            groups[norm(t)].append((day,t,y))
    rows=[]; splits=collections.defaultdict(set)
    for key,group in groups.items():
        if not key or len({y for _,_,y in group})!=1:continue
        day,t,y=min(group); bca=any(TARGET.search(text) for _,text,_ in group)
        if key in local_keys and not bca: continue
        split='uji_bca' if bca else 'latih' if day<'2024-11-01' else 'validasi' if day<'2025-01-01' else 'uji_umum'
        rows.append(dict(title=t,date=day,split=split,y=y));splits[split].add(key)
    assert all(splits[a].isdisjoint(splits[b]) for a in splits for b in splits if a!=b)
    assert not ((splits['latih']|splits['validasi']) & local_keys)
    assert not any(TARGET.search(r['title']) for r in rows if r['split'] in ('latih','validasi'))
    assert max(r['date'] for r in rows if r['split']=='latih')<min(r['date'] for r in rows if r['split']=='validasi')
    return rows+local

def load_base():
    snap=Path.home()/'.cache/huggingface/hub/models--mdhugol--indonesia-bert-sentiment-classification/snapshots'/REV
    loc=str(snap) if (snap/'config.json').is_file() else MODEL
    tok=AutoTokenizer.from_pretrained(loc,revision=REV);model=AutoModelForSequenceClassification.from_pretrained(loc,revision=REV,use_safetensors=False,attn_implementation='eager').eval()
    assert [model.config.id2label[i] for i in range(3)]==['LABEL_0','LABEL_1','LABEL_2'];return tok,model

def tail(m,h,mask):
    bias=(~mask.bool())[:,None,None,:].to(h.dtype)*torch.finfo(h.dtype).min
    for block in m.bert.encoder.layer[-2:]:
        h=block(h,attention_mask=bias);h=h[0] if isinstance(h,tuple) else h
    return m.classifier(m.dropout(m.bert.pooler(h)))

def prepare(cache):
    rows=inputs(cache);tok,m=load_base();ids=tok([r['title'] for r in rows],truncation=False,verbose=False)['input_ids']; assert max(map(len,ids))<=m.config.max_position_embeddings
    order=sorted(range(len(rows)),key=lambda i:len(ids[i]));rows=[rows[i] for i in order];ids=[ids[i] for i in order];lens=np.array(list(map(len,ids)),dtype=np.int32);offs=np.r_[0,np.cumsum(lens)];p0=np.zeros((len(rows),3),dtype=np.float32)
    # ponytail: cache only the frozen prefix once on CPU; remove this cache when training the whole encoder on GPU.
    buf=np.lib.format.open_memmap(cache/'features.npy','w+',dtype=np.float16,shape=(int(offs[-1]),m.config.hidden_size));saved=[]
    hook=m.bert.encoder.layer[-2].register_forward_pre_hook(lambda _,args:saved.append(args[0].detach()))
    print('Split:',dict(collections.Counter(r['split'] for r in rows)),'cache MB',round(buf.nbytes/1e6),flush=True)
    with torch.no_grad():
        for a in range(0,len(rows),BATCH):
            b=min(a+BATCH,len(rows));v=tok.pad({'input_ids':ids[a:b]},padding=True,return_tensors='pt');saved.clear();logits=m(**v).logits;h=saved[0];p0[a:b]=logits.softmax(-1).numpy()
            for j,n in enumerate(lens[a:b]):buf[offs[a+j]:offs[a+j+1]]=h[j,:int(n)].numpy()
            if a==0:
                hook.remove();torch.testing.assert_close(tail(m,h,v['attention_mask']),logits,rtol=1e-4,atol=2e-5);hook=m.bert.encoder.layer[-2].register_forward_pre_hook(lambda _,args:saved.append(args[0].detach()))
            if (a//BATCH+1)%40==0:print('Encoded',b,'/',len(rows),flush=True)
    hook.remove();buf.flush();np.savez(cache/'indices.npz',offsets=offs,p0=p0);(cache/'rows.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf8');print('Prefix cache ready.',flush=True)

def setup():
    os.environ.setdefault('TOKENIZERS_PARALLELISM','false');random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.set_num_threads(min(6,os.cpu_count() or 1));torch.set_num_interop_threads(1)

def fit(cache,out):
    import gc
    from sklearn.metrics import accuracy_score,confusion_matrix,classification_report,f1_score
    out.mkdir(parents=True,exist_ok=True)
    if (out/'model').exists() or (out/'hasil.json').exists(): raise FileExistsError('Use a new output directory')
    rows=json.loads((cache/'rows.json').read_text(encoding='utf8'));features=np.load(cache/'features.npy',mmap_mode='r'); z=np.load(cache/'indices.npz');offs,p0=z['offsets'],z['p0']; y=np.array([r['y'] for r in rows]); names=['latih','validasi','uji_umum','uji_bca','local']; ix={s:np.array([i for i,r in enumerate(rows) if r['split']==s]) for s in names};assert all(len(v)>0 for v in ix.values())
    tok,m=load_base();m.requires_grad_(False);blocks=m.bert.encoder.layer[-2:];blocks.requires_grad_(True);m.bert.pooler.requires_grad_(True);m.classifier.requires_grad_(True)
    params=list(blocks.parameters())+list(m.bert.pooler.parameters())+list(m.classifier.parameters());trainable=sum(t.numel() for t in params); before=m.classifier.weight.detach().clone()
    opt=torch.optim.AdamW([{'params':list(blocks.parameters()),'lr':3e-5},{'params':list(m.bert.pooler.parameters())+list(m.classifier.parameters()),'lr':1e-4}],weight_decay=.01)
    def batches(indices):return [indices[i:i+BATCH] for i in range(0,len(indices),BATCH)]
    def emit(idx):
        seq=[torch.from_numpy(np.array(features[offs[i]:offs[i+1]],dtype=np.float32)) for i in idx];v=pad_sequence(seq,batch_first=True);length=torch.as_tensor(offs[idx+1]-offs[idx]);mask=torch.arange(v.shape[1])[None,:]<length[:,None];return tail(m,v,mask)
    def metric(idx,prob):
        yt=y[idx];yp=prob.argmax(1); rpt=classification_report(yt,yp,labels=[0,1,2],target_names=LABELS,zero_division=0,output_dict=True);
        return dict(n=len(idx),accuracy=float(accuracy_score(yt,yp)),macro_f1=float(rpt['macro avg']['f1-score']),per_class={l:rpt[l] for l in LABELS},confusion_true_by_pred=confusion_matrix(yt,yp,labels=[0,1,2]).tolist())
    best=-1.; best_epoch=None;history=[];state=cache/'best_trainable.pt'; rng=np.random.default_rng(SEED); weights=torch.tensor(1/np.sqrt(np.bincount(y[ix['latih']])),dtype=torch.float32); weights/=weights.mean();loss_fn=torch.nn.CrossEntropyLoss(weight=weights)
    for epoch in range(1,4):
        m.eval();blocks.train();m.dropout.train();perm=rng.permutation(ix['latih']); batch=[]
        for j in range(0,len(perm),BATCH*12):batch+=batches(np.sort(perm[j:j+BATCH*12]))
        rng.shuffle(batch);loss_sum=0.
        for j,ids in enumerate(batch):
            opt.zero_grad(set_to_none=True);logits=emit(ids);loss=loss_fn(logits,torch.as_tensor(y[ids],dtype=torch.long));loss.backward();torch.nn.utils.clip_grad_norm_(params,1.);opt.step();loss_sum+=float(loss.detach())*len(ids)
            if (j+1)%60==0:print('Epoch',epoch,'batches',j+1,'/',len(batch),flush=True)
        m.eval()
        with torch.no_grad():v=np.concatenate([emit(a).softmax(-1).numpy() for a in batches(ix['validasi'])])
        f1=float(f1_score(y[ix['validasi']],v.argmax(1),average='macro',labels=[0,1,2],zero_division=0));history.append({'epoch':epoch,'loss':loss_sum/len(perm),'macro_f1_validasi':f1}); print('Epoch',epoch,'dev macro-F1',round(f1,4),flush=True)
        if f1>best:
            best=f1;best_epoch=epoch;torch.save({n:t.detach().cpu() for n,t in m.named_parameters() if t.requires_grad},state)
    best_state=torch.load(state,map_location='cpu',weights_only=True);m.load_state_dict(best_state,strict=False);assert not torch.equal(before,m.classifier.weight);del best_state,opt,params
    m.config.id2label=dict(enumerate(LABELS));m.config.label2id={v:k for k,v in enumerate(LABELS)};m.save_pretrained(out/'model',safe_serialization=True);tok.save_pretrained(out/'model');del blocks,m;gc.collect()
    m=AutoModelForSequenceClassification.from_pretrained(out/'model',attn_implementation='eager',local_files_only=True).eval();tok=AutoTokenizer.from_pretrained(out/'model',local_files_only=True); assert tuple(m.config.id2label[i] for i in range(3))==LABELS
    all_ids=np.flatnonzero(np.isin([r['split'] for r in rows],['uji_umum','uji_bca','local','validasi']));p1=np.full_like(p0,np.nan);print('Evaluating saved checkpoint on',len(all_ids),'titles',flush=True)
    with torch.inference_mode():
        for k,ids in enumerate(batches(all_ids)):
            v=tok([rows[i]['title'] for i in ids],padding=True,return_tensors='pt');p1[ids]=m(**v).logits.softmax(-1).numpy()
            if (k+1)%60==0:print('Final evaluation batches',k+1,'/',len(batches(all_ids)),flush=True)
    assert np.isfinite(p1[all_ids]).all() and np.allclose(p1[all_ids].sum(axis=1),1,atol=1e-5)
    words={'pos_words': ['naik', 'laba', 'kinerja', 'tumbuh', 'dividen', 'cuan', 'menguat', 'rekor', 'borong', 'solid', 'ekspansi', 'optimis', 'positif', 'untung'], 'neg_words': ['turun', 'rugi', 'anjlok', 'melemah', 'tekanan', 'koreksi', 'jual', 'npl', 'macet', 'susut', 'merosot', 'pesimis']}
    def rule(t):
        t=t.lower();s=any(w in t for w in words['pos_words'])-any(w in t for w in words['neg_words']);return {1:0,0:1,-1:2}[s]
    keyword=np.eye(3)[[rule(r['title']) for r in rows]];maj=np.eye(3)[np.full(len(rows),np.bincount(y[ix['latih']]).argmax())]
    val={s:{n:metric(ix[s],a[ix[s]]) for n,a in [('kelas_terbanyak',maj),('kata_kunci',keyword),('awal',p0),('tuned',p1)]} for s in ['validasi','uji_umum','uji_bca']}
    for s in ['uji_umum','uji_bca']:print(s,{n:round(d['macro_f1'],4) for n,d in val[s].items()},flush=True)
    for fn,idx in [('prediksi_uji.csv',np.r_[ix['uji_bca'],ix['uji_umum']]),('prediksi_1397_bbca.csv',ix['local'])]:
        with (out/fn).open('w',encoding='utf-8-sig',newline='') as fp:
            w=csv.writer(fp);w.writerow(['tanggal','judul','subset','label_acuan','awal','tuned','p_positif_tuned','p_netral_tuned','p_negatif_tuned']);
            for i in sorted(idx,key=lambda i:(rows[i]['date'],rows[i]['title'])):r=rows[i];w.writerow([r['date'],r['title'],r['split'],LABELS[y[i]] if y[i]!=-1 else '',LABELS[p0[i].argmax()],LABELS[p1[i].argmax()],*[round(float(v),7) for v in p1[i]]])
    local={n:dict(collections.Counter(LABELS[a] for a in probs[ix['local']].argmax(1))) for n,probs in [('awal',p0),('tuned',p1)]};print('Local:',local,flush=True)
    with (out/'split.csv').open('w',encoding='utf-8',newline='') as fp:
        w=csv.writer(fp);w.writerow(['id_judul_sha256','tanggal','split','label_acuan']); w.writerows((hashlib.sha256(r['title'].encode()).hexdigest(),r['date'],r['split'],LABELS[r['y']]) for r in rows if r['y']!=-1)
    result=dict(source_url=SOURCE,source_sha256=SHA,model=MODEL,revision=REV,labels=LABELS,seed=SEED,torch=str(torch.__version__),transformers=hf_version,trainable_parameters=trainable,head_and_last_layers=2,epochs=history,best_epoch=best_epoch,selection='highest validation macro-F1; test untouched during selection',splits={s:len(a) for s,a in ix.items()},evaluasi=val,distribusi_lokal=local);(out/'hasil.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('cache',type=Path);ap.add_argument('output',type=Path);args=ap.parse_args();setup();args.cache.mkdir(parents=True,exist_ok=True);prepare(args.cache);fit(args.cache,args.output)
