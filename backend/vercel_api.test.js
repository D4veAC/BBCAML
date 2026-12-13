import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import test from 'node:test';
import app from '../server/index.js';

const realFetch = globalThis.fetch;

test('public site classifies titles through the private model and keeps the model token off the client', async (t) => {
  const server = app.listen(0, '127.0.0.1');
  await new Promise(resolve => server.once('listening', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const post = (title, path = '/api/sentimen') => realFetch(origin + path, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ title }) });
  const originalUrl = process.env.SENTIMENT_API_URL, originalToken = process.env.SENTIMENT_API_TOKEN;
  t.after(async () => {
    for (const [k,v] of [['SENTIMENT_API_URL',originalUrl],['SENTIMENT_API_TOKEN',originalToken]]) { if (v === undefined) delete process.env[k]; else process.env[k] = v; }
    await new Promise(resolve => server.close(resolve));
  });
  delete process.env.SENTIMENT_API_URL;
  assert.equal((await post('Contoh berita BBCA')).status, 503);
  assert.equal((await post('   ')).status, 400);
  assert.equal((await post('a'.repeat(501))).status, 400);
  assert.equal((await post('Dihapus', '/api/predict')).status, 404);
  const token = randomBytes(32).toString('hex');
  process.env.SENTIMENT_API_URL = 'https://model.example.invalid/predict'; process.env.SENTIMENT_API_TOKEN = token;
  const valid = { label: 'positif', scores: { positif: .8, netral: .12, negatif: .08 } };
  const upstream = t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(String(url), process.env.SENTIMENT_API_URL); assert.equal(options.redirect, 'error');
    assert.equal(options.headers.Authorization, `Bearer ${token}`); assert.deepEqual(JSON.parse(options.body), {title:'Laba BCA tumbuh'});
    return Response.json({...valid, private_data:'never return this'});
  });
  const ok = await post(' Laba BCA tumbuh '); assert.equal(ok.status, 200); assert.deepEqual(await ok.json(), valid);
  upstream.mock.mockImplementation(async () => Response.json({...valid, label:'negatif'}));
  assert.equal((await post('Laba BCA tumbuh')).status, 503);
  upstream.mock.mockImplementation(async () => new Response(null,{status:429}));
  assert.equal((await post('Coba lagi')).status, 429);
});

// A hard time boundary must govern the actual evidence, not just the date shown in the UI.
test('WIB cutoff excludes the exact boundary and undated-hour news, and never advances past now', async () => {
  const { windowFor, eligibleNews } = await import('../server/context.js');
  const date = '2025-10-23', day = Date.parse(`${date}T18:00:00+07:00`), w = windowFor(date, day);
  assert.equal(new Date(w.cutoff).toISOString(), '2025-10-23T08:50:00.000Z');
  assert.equal(windowFor('2025-02-30', day), null); assert.equal(windowFor('2025-10-24', day), null);
  const article = (title, pub_date, published_wib = '') => ({ title, url:`https://example.com/${title}`, pub_date, published_wib });
  const items = [article('before',date,'2025-10-23T08:49:59Z'),article('at',date,'2025-10-23T15:50:00+07:00'),
    article('late',date,'2025-10-23T16:01:00+07:00'),article('no-hour',date),article('yesterday-no-hour','2025-10-22'),
    article('mismatched',date,'2025-10-21T09:00:00+07:00'),article('no-zone',date,'2025-10-23T12:00:00'),article('too-old','2025-08-01')];
  assert.deepEqual(eligibleNews(items,w).map(r=>r.title), ['before','yesterday-no-hour']);
  const morning = windowFor(date,Date.parse(`${date}T09:30:00+07:00`)); assert.equal(morning.cutoff,Date.parse('2025-10-23T02:30:00Z'));
  assert.deepEqual(eligibleNews(items,morning).map(r=>r.title), ['yesterday-no-hour']);
  const next = windowFor('2025-10-24',Date.parse('2025-10-24T00:00:00+07:00'));
  assert.deepEqual(new Set(eligibleNews(items,next).map(r=>r.title)),new Set(['before','at','late','no-hour','yesterday-no-hour']));
});

test('news RAG sends only bounded BBCA closes and eligible source IDs to a plain chat model', async (t) => {
  const server = app.listen(0, '127.0.0.1'); await new Promise(r => server.once('listening',r));
  const vars = ['GROQ_API_KEY','GROQ_API_KEYS','GROQ_MODELS'], before = vars.map(k => process.env[k]);
  process.env.GROQ_API_KEY='fixture';delete process.env.GROQ_API_KEYS;process.env.GROQ_MODELS='groq/compound,qwen/fixture';
  t.after(async()=>{ vars.forEach((k,i)=>{ if(before[i]===undefined) delete process.env[k]; else process.env[k]=before[i]; });await new Promise(r=>server.close(r)); });
  const link = `http://127.0.0.1:${server.address().port}/api/news?date=2025-10-26`, ts = d => Date.parse(d+'T09:00:00+07:00')/1000;
  let yahooDown=false; const requests=[],prompts=[];
  t.mock.method(globalThis,'fetch',async(url,options)=>{
    const u=new URL(url);
    if (u.hostname.endsWith('.finance.yahoo.com')) {
      assert.equal(u.pathname,'/v8/finance/chart/BBCA.JK');assert.equal(+u.searchParams.get('period2'),Date.parse('2025-10-26T00:00:00+07:00')/1000);
      requests.push(u.hostname);if(yahooDown)return new Response(null,{status:429});
      return Response.json({chart:{error:null,result:[{meta:{symbol:'BBCA.JK',currency:'IDR',dataGranularity:'1d',regularMarketPrice:987654},timestamp:['2025-10-27','2025-10-24','2025-10-23','2025-10-26'].map(ts), indicators:{quote:[{close:[987654,8200,8000,987654]}],adjclose:[{adjclose:[987654]}]}}]}});
    }
    assert.equal(u.href,'https://api.groq.com/openai/v1/chat/completions');const req=JSON.parse(options.body);assert.equal(req.model,'qwen/fixture');
    const ev=JSON.parse(req.messages.at(-1).content);prompts.push(ev); assert.equal(JSON.stringify(ev).includes('987654'),false);
    assert.ok(ev.berita.length>0 && ev.berita.length<=8);assert.ok(ev.berita.every((a,i)=>a.id===`B${i+1}` && (a.published_wib?Date.parse(a.published_wib)<Date.parse(ev.cutoff_at):a.pub_date<'2025-10-26')));
    return Response.json({choices:[{message:{content:ev.harga?'Berita perbankan [B1]. Harga penutupan Rp8.200 [H1].':'Berita perbankan [B1].'}}]});
  });
  const r=await realFetch(link);assert.equal(r.status,200);const d=await r.json();
  assert.equal(d.cutoff_at,'2025-10-26T08:50:00.000Z');assert.deepEqual(d.market.last,{session:'2025-10-24',close:8200});
  assert.deepEqual(d.market.previous,{session:'2025-10-23',close:8000});assert.equal(d.market.change_pct,2.5);assert.deepEqual(prompts[0].harga,d.market);assert.equal(d.summary_status,'ready');assert.equal(d.articles[0].id,'B1');
  yahooDown=true;const missing=await (await realFetch(link)).json();assert.equal(missing.market,null);assert.equal(prompts.at(-1).harga,null);assert.ok(missing.articles.length);assert.deepEqual(requests.slice(-2),['query1.finance.yahoo.com','query2.finance.yahoo.com']);
  const invalid=await realFetch(link.replace('2025-10-26','2025-02-30'));assert.equal(invalid.status,400);
});
