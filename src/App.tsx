import { FormEvent, useRef, useState } from 'react';
import { dateInJakarta, parseNews } from './data/validation';
import { NewsResponse } from './types';

const classes = ['positif', 'netral', 'negatif'] as const;
type Label = typeof classes[number];
type Result = { label: Label; scores: Record<Label, number> };
const percent = new Intl.NumberFormat('id-ID', { style: 'percent', maximumFractionDigits: 1 });
const example = 'DPK Lesu, Laba BCA (BBCA) Tumbuh 12,7% Jadi Rp54,8 T di 2024';

export default function App() {
  const [title, setTitle] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const today = dateInJakarta(Date.now() / 1000);
  const [date, setDate] = useState(today);
  const [news, setNews] = useState<NewsResponse | null>(null);
  const [newsStatus, setNewsStatus] = useState('');
  const [loadingNews, setLoadingNews] = useState(false);

  function edit(value: string) { setTitle(value); setResult(null); setError(''); }
  async function classify(value: string) {
    if (inFlight.current) return;
    const text = value.trim();
    edit(value);
    if (!text || [...text].length > 500) { setError('Masukkan judul sepanjang 1 sampai 500 karakter.'); return; }
    inFlight.current = true; setBusy(true);
    try {
      const res = await fetch('/api/sentimen', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: text }), signal: AbortSignal.timeout(25000) });
      if (!res.ok) throw new Error(res.status === 429 ? 'Model sedang sibuk. Coba lagi sebentar.' : 'Model belum bisa dihubungi. Coba lagi sebentar.');
      const data = await res.json();
      if (!classes.includes(data?.label) || !classes.every(k => Number.isFinite(data?.scores?.[k]) && data.scores[k] >= 0 && data.scores[k] <= 1)) throw new Error('Hasil model tidak dapat dibaca. Coba lagi.');
      setResult(data);
    } catch (e) { setError(e instanceof Error && e.name === 'Error' ? e.message : 'Permintaan gagal. Periksa koneksi lalu coba lagi.'); }
    finally { inFlight.current = false; setBusy(false); }
  }
  async function fetchNews(e: FormEvent) {
    e.preventDefault(); setLoadingNews(true); setNews(null); setNewsStatus('');
    try {
      const res = await fetch(`/api/news?date=${encodeURIComponent(date)}`, { cache: 'no-store', signal: AbortSignal.timeout(30000) });
      if (!res.ok) throw new Error();
      const data = parseNews(await res.json()); setNews(data);
      if (!data.articles.length) setNewsStatus('Tidak ada judul untuk periode tersebut. Pilih tanggal lain.');
    } catch { setNewsStatus('Berita belum bisa dimuat. Coba lagi sebentar.'); }
    finally { setLoadingNews(false); }
  }
  return <>
    <header className="site-header"><div className="header-inner"><span className="brand">BBCAML</span><nav aria-label="Navigasi"><a href="#cek">Cek sentimen</a><a href="#berita">Berita</a></nav></div></header>
    <main className="workspace">
      <section id="cek" data-od-id="headline-sentiment" aria-labelledby="heading">
        <h1 id="heading">Sentimen berita BBCA</h1>
        <p className="intro">Bagaimana IndoBERT membaca nada sebuah judul berita?</p>
        <div className="tool-row">
          <form onSubmit={e => { e.preventDefault(); void classify(title); }}>
            <label htmlFor="judul">Judul berita</label>
            <textarea id="judul" ref={field} value={title} rows={3} maxLength={500} required disabled={busy} aria-describedby="input-help" placeholder="Ketik atau tempel judul berita di sini" onChange={e => edit(e.target.value)} />
            <div className="input-meta" id="input-help"><button type="button" className="text-button" disabled={busy} onClick={() => { edit(example); field.current?.focus(); }}>Pakai contoh judul</button><span>{[...title].length}/500</span></div>
            <button className="primary" type="submit" disabled={busy || !title.trim()}>{busy ? 'Memeriksa...' : 'Cek sentimen'}</button>
          </form>
          <section className="result" aria-label="Hasil klasifikasi" aria-live="polite" aria-atomic="true" aria-busy={busy}>
            <h2>Hasil IndoBERT</h2>
            {error ? <p className="error" role="alert">{error}</p> : result ? <><p className="verdict">{result.label}</p><dl className="scores">{classes.map(k => <div key={k}><dt>{k}</dt><dd><meter min={0} max={1} value={result.scores[k]} aria-label={`Skor ${k}`} />{percent.format(result.scores[k])}</dd></div>)}</dl><small>Persentase menunjukkan skor model untuk tiap label.</small></> : <p className="muted">{busy ? 'IndoBERT sedang membaca judul.' : 'Hasil positif, netral, atau negatif akan muncul di sini.'}</p>}
          </section>
        </div>
      </section>
      <section id="berita" data-od-id="news-context" aria-labelledby="news-heading"><h2 id="news-heading">Berita BBCA</h2><p className="muted">Pilih tanggal untuk mencari berita, lalu cek sentimen judulnya.</p>
        <form className="news-controls" onSubmit={fetchNews}><label>Tanggal berita<input type="date" required value={date} max={today} disabled={loadingNews} onChange={e => {setDate(e.target.value); setNews(null); setNewsStatus('');}} /></label><button type="submit" className="secondary" disabled={loadingNews || !date}>{loadingNews ? 'Memuat...' : 'Muat berita'}</button></form>
        <p role="status" className="muted">{newsStatus}</p>
        {news?.summary && <div className="summary"><h3>Ringkasan berita</h3><p>{news.summary}</p></div>}
        {news && news.articles.length > 0 && <ul className="headlines">{news.articles.map((a,i) => <li key={`${a.url}-${i}`}><div><small>{a.source}</small>{/^https?:\/\//i.test(a.url) ? <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a> : <span>{a.title}</span>}</div><button className="secondary" type="button" disabled={busy} aria-label={`Cek sentimen: ${a.title}`} onClick={() => {document.getElementById('cek')?.scrollIntoView(); field.current?.focus({preventScroll:true}); void classify(a.title);}}>Cek judul</button></li>)}</ul>}
      </section>
    </main>
  </>;
}
