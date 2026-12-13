export interface OHLCVInput {
  open: number; high: number; low: number; close: number; volume: number;
}
export interface PredictionResponse { prediction_price: number; }
export interface PredictionHistoryItem extends PredictionResponse {
  id: string; timestamp: string; input: OHLCVInput; sessionDate?: string; targetDate?: string;
}
export interface MarketQuote { input: OHLCVInput; timestamp: number; nextTimestamp?: number; }
export interface NewsArticle { id: string; title: string; source: string; url: string; pub_date: string; published_wib: string; }
export interface PriceSession { session: string; close: number; }
export interface PriceEvidence {
  id: 'H1'; source: 'Yahoo Finance'; symbol: 'BBCA.JK'; currency: 'IDR'; url: string;
  last: PriceSession; previous: PriceSession | null; change_pct: number | null;
}
export interface NewsResponse {
  as_of: string; cutoff_at: string; fetched_at: string; market: PriceEvidence | null; articles: NewsArticle[]; summary: string | null;
  summary_status: 'ready' | 'not_configured' | 'unavailable';
  summary_model?: string | null;
}
export interface BacktestPoint { date: string; strategy: number; baseline: number; }
export interface BacktestTrade {
  source: 'rsi' | 'xgboost' | 'recovery'; signalDate: string; entryDate: string;
  exitDate: string | null; netReturn: number | null;
}
export interface BacktestResponse {
  period: { start: string; end: string }; folds: number; trades: number;
  strategyReturn: number; baselineReturn: number; alpha: number; maxDrawdown: number;
  tradeLog: BacktestTrade[]; points: BacktestPoint[];
  coreAllocation?: number; strategyLabel?: string; evaluationStatus?: string;
}
