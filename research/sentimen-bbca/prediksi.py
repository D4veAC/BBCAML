"""Load the pinned public IndoBERT plus the trained layers; no remote Python code."""
import argparse, json
from pathlib import Path
import torch
from safetensors.torch import load_file
from transformers import AutoModelForSequenceClassification, AutoTokenizer

HERE = Path(__file__).resolve().parent
BASE = 'mdhugol/indonesia-bert-sentiment-classification'
REV = '80ccb4c2817cf976534ac491020a9572e5dae54f'
LABELS = ('positif','netral','negatif')

def buka(*, lokal=False, awal=False):
    tok = AutoTokenizer.from_pretrained(BASE, revision=REV)
    m = AutoModelForSequenceClassification.from_pretrained(BASE, revision=REV, use_safetensors=False, attn_implementation='eager').eval()
    if not awal:
        weights = {}
        for file in ('blok10.safetensors','blok11-kepala.safetensors'):
            weights.update(load_file(str(HERE/'bobot'/file)))
        expected = {n for n,_ in m.named_parameters() if n.startswith(('bert.encoder.layer.10.','bert.encoder.layer.11.','bert.pooler.','classifier.'))}
        if expected != weights.keys(): raise ValueError('Incomplete trained layers')
        m.load_state_dict(weights,strict=False)
    if lokal:
        if awal: raise ValueError('The local classifier requires the financial encoder')
        m.classifier.load_state_dict(load_file(str(HERE/'bobot/kepala-lokal.safetensors')))
    m.config.id2label = dict(enumerate(LABELS)); m.config.label2id = {s:i for i,s in enumerate(LABELS)}
    return tok,m

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('judul');ap.add_argument('--lokal',action='store_true',help='classifier adapted with AI labels');args=ap.parse_args()
    if not args.judul.strip(): ap.error('judul tidak boleh kosong')
    tok,m=buka(lokal=args.lokal)
    with torch.inference_mode(): p=m(**tok(args.judul,return_tensors='pt',truncation=True,max_length=512)).logits.softmax(-1)[0]
    print(json.dumps(dict(zip(LABELS,map(float,p))),indent=2))
