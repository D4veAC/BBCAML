import { createRequire } from 'node:module';
import express from 'express';

const require = createRequire(import.meta.url);
const corpus = require('./news-corpus.json');
const NEWS_QUERIES = [
  'BBCA saham', '"Bank Central Asia" saham', '"saham BCA"',
  'BBCA laba dividen buyback', 'BBCA asing broker target harga', 'BBCA kinerja kredit NPL',
];
const DEFAULT_MODELS = [
  'qwen/qwen3.8-27b', 'qwen/qwen3.6-27b', 'groq/compound',
  'groq/compound-mini', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b',
];
const app = express();
app.use(express.json({ limit: '16kb' }));

function asyncRoute(fn) {
  return (req, res) => Promise.resolve(fn(req, res)).catch((error) => {
    if (error instanceof TypeError) return res.status(400).json({ error: error.message });
    return res.status(503).json({ error: 'Service is unavailable.' });
  });
}

function jakartaDate(value = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta', year: 'numeric', month: '2-digit', day: '2-digit' }).format(value);
}

function decodeXml(value = '') {
  return value.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1').replace(/<[^>]+>/g, '').replaceAll('&amp;', '&')
    .replaceAll('&quot;', '"').replaceAll('&#39;', "'").replaceAll('&lt;', '<').replaceAll('&gt;', '>').trim();
}

function xmlTag(block, tag) {
  return decodeXml(block.match(new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${tag}>`, 'i'))?.[1] || '');
}

async function liveNews(asOf) {
  if (asOf < jakartaDate(new Date(Date.now() - 86400000))) return [];
  const jobs = NEWS_QUERIES.map(async (query) => {
    try {
      const url = `https://news.google.com/rss/search?${new URLSearchParams({ q: query, hl: 'id', gl: 'ID', ceid: 'ID:id' })}`;
      const response = await fetch(url, { headers: { 'User-Agent': 'BBCAML/1.0' }, signal: AbortSignal.timeout(10000) });
      if (!response.ok) return [];
      const xml = await response.text();
      return [...xml.matchAll(/<item>([\s\S]*?)<\/item>/gi)].map((match) => {
        const published = new Date(xmlTag(match[1], 'pubDate'));
        const title = xmlTag(match[1], 'title');
        const source = xmlTag(match[1], 'source') || title.split(' - ').at(-1) || '';
        return { title, source, url: xmlTag(match[1], 'link'), pub_date: jakartaDate(published), published_wib: published.toISOString() };
      }).filter((item) => item.title && item.pub_date <= asOf);
    } catch { return []; }
  });
  return (await Promise.all(jobs)).flat();
}

async function summarize(articles) {
  const keys = [process.env.GROQ_API_KEY, ...(process.env.GROQ_API_KEYS || '').split(',')].map((x) => x?.trim()).filter(Boolean);
  if (!keys.length) return { summary: null, summary_status: 'not_configured', summary_model: null };
  const configured = (process.env.GROQ_MODELS || '').split(',').map((x) => x.trim()).filter(Boolean);
  const evidence = articles.slice(0, 8).map(({ title, source, published_wib }) => ({ title, source, published_wib }));
  for (const key of [...new Set(keys)]) {
    let models = configured.length ? configured : DEFAULT_MODELS;
    try {
      const response = await fetch('https://api.groq.com/openai/v1/models', { headers: { Authorization: `Bearer ${key}` }, signal: AbortSignal.timeout(10000) });
      const available = response.ok ? (await response.json()).data.map((item) => item.id).filter((id) => !/whisper|orpheus|prompt-guard|safeguard/i.test(id)) : [];
      models = [...new Set([...models.filter((id) => !available.length || available.includes(id)), ...available])];
    } catch { /* use configured/default chain */ }
    for (const name of models) {
      try {
        const response = await fetch('https://api.groq.com/openai/v1/chat/completions', {
          method: 'POST', signal: AbortSignal.timeout(20000),
          headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
          body: JSON.stringify({ model: name, temperature: 0.1, max_completion_tokens: 400, messages: [
            { role: 'system', content: 'Ringkas bukti berita dalam bahasa Indonesia dalam 2-3 kalimat faktual. Jangan membuat prediksi harga, rekomendasi, angka, atau fakta baru.' },
            { role: 'user', content: JSON.stringify(evidence) },
          ] }),
        });
        if (!response.ok) continue;
        const summary = (await response.json())?.choices?.[0]?.message?.content?.trim();
        if (summary) return { summary, summary_status: 'ready', summary_model: name };
      } catch { /* continue fallback chain */ }
    }
  }
  return { summary: null, summary_status: 'unavailable', summary_model: null };
}

app.get('/api/status', (_req, res) => res.json({ status: 'ok', service: 'backend' }));
app.post('/api/sentimen', async (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  const title = typeof req.body?.title === 'string' ? req.body.title.trim() : '';
  if (!title || [...title].length > 500) return res.status(400).json({ error: 'Judul harus berisi 1 sampai 500 karakter.' });
  const token = process.env.SENTIMENT_API_TOKEN;
  const unavailable = () => res.status(503).json({ error: 'Layanan sentimen belum tersedia. Coba lagi sebentar.' });
  if (!process.env.SENTIMENT_API_URL || !token || token.length < 32) return unavailable();
  try {
    const url = new URL(process.env.SENTIMENT_API_URL);
    const local = url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) && !process.env.VERCEL;
    if ((url.protocol !== 'https:' && !local) || url.username || url.password) return unavailable();
    const upstream = await fetch(url, {
      method: 'POST', redirect: 'error', signal: AbortSignal.timeout(20000),
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ title }),
    });
    if (upstream.status === 429) return res.status(429).json({ error: 'Model sedang sibuk. Coba lagi sebentar.' });
    if (!upstream.ok) return unavailable();
    const { label, scores } = await upstream.json();
    const labels = ['positif', 'netral', 'negatif'];
    if (!labels.includes(label) || !labels.every(k => Number.isFinite(scores?.[k]) && scores[k] >= 0 && scores[k] <= 1)
        || Math.abs(labels.reduce((n, k) => n + scores[k], 0) - 1) > 0.001
        || labels.some(k => scores[k] > scores[label])) return unavailable();
    return res.json({ label, scores: Object.fromEntries(labels.map(k => [k, scores[k]])) });
  } catch { return unavailable(); }
});
app.get('/api/news', asyncRoute(async (req, res) => {
  const asOf = String(req.query.date || jakartaDate());
  if (!/^\d{4}-\d{2}-\d{2}$/.test(asOf) || asOf > jakartaDate()) return res.status(400).json({ error: 'Invalid news date' });
  const earliest = new Date(`${asOf}T00:00:00Z`); earliest.setUTCDate(earliest.getUTCDate() - 5);
  const combined = [...corpus.filter((item) => item.pub_date >= earliest.toISOString().slice(0, 10) && item.pub_date <= asOf), ...await liveNews(asOf)];
  const unique = [...new Map(combined.filter((item) => item.title).map((item) => [item.url || `${item.pub_date}|${item.title}`, item])).values()]
    .sort((a, b) => String(b.published_wib || b.pub_date).localeCompare(String(a.published_wib || a.pub_date))).slice(0, 12);
  const summary = await summarize(unique);
  res.setHeader('Cache-Control', 'no-store');
  res.json({ as_of: asOf, fetched_at: new Date().toISOString(), ...summary,
    articles: unique.map(({ title, source = '', url = '', published_wib = '' }) => ({ title, source, url, published_wib })) });
}));

export { app };
export default app;
