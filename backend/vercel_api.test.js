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
