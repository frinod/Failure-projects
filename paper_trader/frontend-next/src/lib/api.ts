// src/lib/api.ts — typed client for the paper_trader backend.
const BASE = "/api";

export async function jget<T = any>(path: string): Promise<T> {
  const r = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`GET ${path} -> ${r.status}`);
  return r.json();
}

export async function jpost<T = any>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`POST ${path} -> ${r.status}`);
  return r.json();
}

export interface Bot {
  name: string; department: string; role: string; status: string;
  instances: number; bottleneck: boolean; upstream: string[];
}
export interface AgentStatus {
  controller_mode: string;
  departments: Record<string, Bot[]>;
  bots: Bot[];
  total_instances: number;
  worker_pool?: { pool_size: number; base_workers: number; active: number };
}

export interface DomainDebate {
  domain: string; verdict: string;
  bull_confidence: number; bear_confidence: number; net_edge: number;
  bull_evidence: { source: string; claim: string; weight: number }[];
  bear_evidence: { source: string; claim: string; weight: number }[];
  rationale: string; elapsed_ms: number;
}

export interface MasterDebate {
  symbol: string; verdict: string; rationale: string; confidence: number;
  technical: DomainDebate | null;
  fundamental: DomainDebate | null;
  quant: DomainDebate | null;
  master_bull_thesis: string; master_bear_thesis: string;
  approving_domains: string[]; rejecting_domains: string[];
  elapsed_ms: number; error: string | null;
}

export interface LearningStats {
  total_trades: number; winning_trades: number; losing_trades: number;
  open_trades: number; win_rate: number; total_pnl: number;
  avg_win: number; avg_loss: number; profit_factor: number;
  max_drawdown: number; max_drawdown_pct: number;
  sharpe_approx: number; expectancy: number;
  mistakes_detected: number; improvements_implemented: number;
  judge_accuracy: number;
  approve_and_win: number; approve_and_loss: number;
  reject_and_win: number; reject_and_loss: number;
  top_failure_reasons: string[];
}

export interface TradeRecord {
  id: string; symbol: string; side: string;
  entry_price: number; exit_price: number | null;
  quantity: number; pnl: number | null; outcome: string;
  entry_time: number; exit_time: number | null;
  ta_signal: string | null; ta_score: number | null;
  mc_prob_up: number | null; fundamental_bias: string | null;
  debate_verdict: string | null; bull_confidence: number | null;
  bear_confidence: number | null; net_edge: number | null;
  reward_risk: number | null; stop_price: number | null; target_price: number | null;
  failure_reasons: string[]; improvement_suggestions: string[];
  failure_analysed: boolean;
}
