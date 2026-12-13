"""Persistent inference service for the human-label fine-tuned IndoBERT."""
import hmac
import os
from contextlib import asynccontextmanager
from threading import BoundedSemaphore

import torch
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from prediksi import LABELS, buka


@asynccontextmanager
async def lifespan(app):
    token = os.environ.get('SENTIMENT_API_TOKEN', '')
    if len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise RuntimeError('Set a private SENTIMENT_API_TOKEN of at least 32 ASCII characters.')
    app.state.auth = ('Bearer ' + token).encode()
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    app.state.tokenizer, app.state.model = buka()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
slot = BoundedSemaphore(1)  # One CPU inference at a time per worker.


class Headline(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, strict=True, extra='forbid')
    title: str = Field(min_length=1, max_length=500)


@app.get('/health')
def health():
    return {'status': 'ready'}


@app.post('/predict')
def predict(item: Headline, authorization: str = Header(default='')):
    if not hmac.compare_digest(authorization.encode(), app.state.auth):
        raise HTTPException(401, 'Unauthorized')
    if not slot.acquire(blocking=False):
        raise HTTPException(429, 'Busy', headers={'Retry-After': '1'})
    try:
        with torch.inference_mode():
            inputs = app.state.tokenizer(item.title, return_tensors='pt', truncation=True, max_length=512)
            p = app.state.model(**inputs).logits.softmax(-1)[0]
            return {'label': LABELS[int(p.argmax())], 'scores': dict(zip(LABELS, p.tolist()))}
    finally:
        slot.release()
