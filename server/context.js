const DAY = 86_400_000;
const wib = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta', year: 'numeric', month: '2-digit', day: '2-digit' });
export const jakartaDate = (value = Date.now()) => wib.format(value);
const validDay = (s) => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s)
  && Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0, 10) === s;

export function windowFor(date, now = Date.now()) {
  if (!validDay(date) || date > jakartaDate(now)) return null;
  const midnight = Date.parse(`${date}T00:00:00+07:00`);
  return { date, midnight, cutoff: Math.min(now, midnight + (15 * 60 + 50) * 60_000), earliest: jakartaDate(midnight - 5 * DAY) };
}

export function eligibleNews(items, w) {
  const unique = new Map();
  for (const a of items) {
    if (!a.title || !validDay(a.pub_date) || a.pub_date < w.earliest || a.pub_date > w.date) continue;
    const exact = a.published_wib;
    // Legacy records without a publication time are first usable the next WIB day.
    const when = exact ? Date.parse(exact) : Date.parse(`${a.pub_date}T00:00:00+07:00`) + DAY;
    if (exact && (!Number.isFinite(when) || !/(Z|[+-]\d\d:\d\d)$/i.test(exact) || jakartaDate(when) !== a.pub_date || when >= w.cutoff)) continue;
    if (!exact && a.pub_date === w.date) continue;
    const k = a.url || `${a.pub_date}|${a.title}`;
    if (!unique.has(k)) unique.set(k, { a, when });
  }
  return [...unique.values()].sort((a, b) => b.when - a.when).slice(0, 12).map(r => r.a);
}

const ticker = 'BBCA.JK';
const historyUrl = 'https://finance.yahoo.com/quote/BBCA.JK/history/';
export async function retrieveMarket(w) {
  // A Yahoo daily timestamp marks session START. Never consume today's final OHLC or the live quote in meta.
  const from = w.midnight - 31 * DAY;
  const params = new URLSearchParams({ interval: '1d', period1: String(from / 1000), period2: String(w.midnight / 1000), includePrePost: 'false' });
  for (const host of ['query1.finance.yahoo.com', 'query2.finance.yahoo.com']) {
    try {
      const res = await fetch(`https://${host}/v8/finance/chart/${ticker}?${params}`, { headers: { Accept: 'application/json', 'User-Agent': 'Mozilla/5.0' }, redirect: 'error', signal: AbortSignal.timeout(3500) });
      if (!res.ok) continue;
      const chart = (await res.json())?.chart, row = chart?.result?.[0], closes = row?.indicators?.quote?.[0]?.close;
      if (chart?.error || row?.meta?.symbol !== ticker || row.meta.currency !== 'IDR' || row.meta.dataGranularity !== '1d' || !Array.isArray(row.timestamp) || !Array.isArray(closes)) continue;
      const sessions = new Map();
      row.timestamp.forEach((ts, i) => {
        if (Number.isFinite(ts) && ts * 1000 >= from && ts * 1000 < w.midnight) sessions.set(jakartaDate(ts * 1000), closes[i]);
      });
      const sorted = [...sessions].sort(([a], [b]) => b.localeCompare(a));
      if (!sorted.length || !Number.isFinite(sorted[0][1]) || sorted[0][1] <= 0) continue;
      const format = ([session, close]) => ({ session, close });
      const prev = sorted[1] && Number.isFinite(sorted[1][1]) && sorted[1][1] > 0 ? format(sorted[1]) : null;
      const last = format(sorted[0]);
      return { id: 'H1', symbol: ticker, currency: 'IDR', source: 'Yahoo Finance', url: historyUrl, last, previous: prev,
        change_pct: prev ? Math.round((last.close / prev.close - 1) * 10000) / 100 : null };
    } catch { /* No provider data: leave price evidence unavailable, never synthesize it. */ }
  }
  return null;
}
