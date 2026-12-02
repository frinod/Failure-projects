"use client";
import { useEffect, useState, useCallback } from "react";
import { jget, jpost, LearningStats, TradeRecord } from "@/lib/api";

function StatCard({ label, value, color, sub }: { label: string; value: string | number; color?: string; sub?: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value" style={{ color: color || "var(--text)", fontSize: 18 }}>{value}</div>
      {sub && <div style={{ fontSize: 9, color: "var(--text3)", marginTop: 2 }}>{sub}</div>}
    </div>
  );
}

function WinRateRing({ rate }: { rate: number }) {
  const r = 36, cx = 44, cy = 44, stroke = 6;
  const circ = 2 * Math.PI * r;
  const fill = circ * (rate / 100);
  return (
    <svg width={88} height={88}>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="var(--bg3)" strokeWidth={stroke} />
      <circle cx={cx} cy={cy} r={r} fill="none"
        stroke={rate >= 50 ? "var(--green)" : "var(--red)"}
        strokeWidth={stroke} strokeDasharray={`${fill} ${circ}`}
        strokeLinecap="round" transform={`rotate(-90 ${cx} ${cy})`} />
      <text x={cx} y={cy - 4} textAnchor="middle" fill="var(--text)" fontSize={14} fontWeight={700}>{rate.toFixed(0)}%</text>
      <text x={cx} y={cy + 10} textAnchor="middle" fill="var(--text3)" fontSize={8}>WIN RATE</text>
    </svg>
  );
}

function OutcomeBar({ wins, losses, total }: { wins: number; losses: number; total: number }) {
  if (total === 0) return <div style={{ color: "var(--text3)", fontSize: 10 }}>No closed trades yet</div>;
  const wp = wins / total * 100, lp = losses / total * 100;
  return (
    <div>
      <div style={{ display: "flex", height: 12, borderRadius: 2, overflow: "hidden", marginBottom: 4 }}>
        <div style={{ width: `${wp}%`, background: "var(--green)" }} />
        <div style={{ width: `${lp}%`, background: "var(--red)" }} />
        <div style={{ flex: 1, background: "var(--bg3)" }} />
      </div>
      <div style={{ display: "flex", gap: 12, fontSize: 9, color: "var(--text3)" }}>
        <span style={{ color: "var(--green)" }}>▮ {wins} wins</span>
        <span style={{ color: "var(--red)" }}>▮ {losses} losses</span>
        <span>▮ {total - wins - losses} breakeven</span>
      </div>
    </div>
  );
}

export default function LearningView() {
  const [stats, setStats] = useState<LearningStats | null>(null);
  const [trades, setTrades] = useState<TradeRecord[]>([]);
  const [selected, setSelected] = useState<TradeRecord | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [tab, setTab] = useState<"overview" | "trades" | "failures">("overview");

  const load = useCallback(async () => {
    try {
      const [s, t] = await Promise.all([
        jget<LearningStats>("/learning/stats"),
        jget<any>("/learning/trades?limit=50"),
      ]);
      setStats(s);
      setTrades(t.trades || []);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { load(); const id = setInterval(load, 10000); return () => clearInterval(id); }, [load]);

  const analyseAll = async () => {
    setAnalysing(true);
    await jpost("/learning/analyse-all-losses", {});
    await load();
    setAnalysing(false);
  };

  const pnlColor = (v: number | null) => !v ? "var(--text)" : v > 0 ? "var(--green)" : "var(--red)";
  const outcomeColor = (o: string) => o === "win" ? "badge-green" : o === "loss" ? "badge-red" : o === "open" ? "badge-blue" : "badge-gray";

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 6, gap: 6, overflow: "hidden" }}>
      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
        <span style={{ color: "var(--accent)", fontSize: 14 }}>🧠</span>
        <span style={{ color: "var(--accent)", letterSpacing: 2, fontSize: 11, fontWeight: 700 }}>SELF-LEARNING ENGINE</span>
        <div className="spacer" />
        <div className="nav-tabs">
          {(["overview", "trades", "failures"] as const).map(t => (
            <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
              {t === "overview" ? "📊 Overview" : t === "trades" ? "📋 Trade Journal" : "🔍 Failure Analysis"}
            </button>
          ))}
        </div>
        <button className="btn btn-accent" onClick={analyseAll} disabled={analysing}>
          {analysing ? <span className="spinner" /> : "⚡ Analyse All Losses"}
        </button>
      </div>

      {tab === "overview" && stats && (
        <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
          {/* Top stats */}
          <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: 12, marginBottom: 12, alignItems: "start" }}>
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
              <WinRateRing rate={stats.win_rate} />
              <OutcomeBar wins={stats.winning_trades} losses={stats.losing_trades} total={stats.total_trades} />
            </div>
            <div className="learning-grid">
              <StatCard label="Total Trades" value={stats.total_trades} color="var(--accent)" />
              <StatCard label="Total P&L" value={`${stats.total_pnl >= 0 ? "+" : ""}₹${stats.total_pnl.toFixed(0)}`} color={pnlColor(stats.total_pnl)} />
              <StatCard label="Profit Factor" value={stats.profit_factor === Infinity ? "∞" : stats.profit_factor.toFixed(2)} color={stats.profit_factor >= 1 ? "var(--green)" : "var(--red)"} />
              <StatCard label="Expectancy" value={`₹${stats.expectancy.toFixed(0)}`} color={pnlColor(stats.expectancy)} sub="per trade" />
              <StatCard label="Avg Win" value={`₹${stats.avg_win.toFixed(0)}`} color="var(--green)" />
              <StatCard label="Avg Loss" value={`₹${stats.avg_loss.toFixed(0)}`} color="var(--red)" />
              <StatCard label="Max Drawdown" value={`₹${stats.max_drawdown.toFixed(0)}`} color="var(--red)" sub={`${stats.max_drawdown_pct.toFixed(1)}%`} />
              <StatCard label="Sharpe (approx)" value={stats.sharpe_approx.toFixed(2)} color={stats.sharpe_approx >= 1 ? "var(--green)" : "var(--yellow)"} />
            </div>
          </div>

          {/* Judge accuracy */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 12 }}>
            <div className="panel">
              <div className="panel-header"><span className="accent">◈</span> BOSS JUDGE ACCURACY</div>
              <div className="panel-body">
                <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
                  <div style={{ textAlign: "center" }}>
                    <div style={{ fontSize: 28, fontWeight: 700, color: stats.judge_accuracy >= 60 ? "var(--green)" : "var(--yellow)" }}>
                      {stats.judge_accuracy.toFixed(0)}%
                    </div>
                    <div style={{ fontSize: 9, color: "var(--text3)" }}>ACCURACY</div>
                  </div>
                  <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
                    <div className="card" style={{ textAlign: "center" }}>
                      <div style={{ color: "var(--green)", fontWeight: 700 }}>{stats.approve_and_win}</div>
                      <div style={{ fontSize: 9, color: "var(--text3)" }}>Approve → Win ✓</div>
                    </div>
                    <div className="card" style={{ textAlign: "center" }}>
                      <div style={{ color: "var(--red)", fontWeight: 700 }}>{stats.approve_and_loss}</div>
                      <div style={{ fontSize: 9, color: "var(--text3)" }}>Approve → Loss ✗</div>
                    </div>
                    <div className="card" style={{ textAlign: "center" }}>
                      <div style={{ color: "var(--green)", fontWeight: 700 }}>{stats.reject_and_loss}</div>
                      <div style={{ fontSize: 9, color: "var(--text3)" }}>Reject → Loss ✓</div>
                    </div>
                    <div className="card" style={{ textAlign: "center" }}>
                      <div style={{ color: "var(--yellow)", fontWeight: 700 }}>{stats.reject_and_win}</div>
                      <div style={{ fontSize: 9, color: "var(--text3)" }}>Reject → Win (missed)</div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header"><span className="accent">◈</span> LEARNING PROGRESS</div>
              <div className="panel-body">
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <StatCard label="Mistakes Detected" value={stats.mistakes_detected} color="var(--yellow)" />
                  <StatCard label="Improvements" value={stats.improvements_implemented} color="var(--accent)" />
                </div>
                {stats.top_failure_reasons.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    <div style={{ fontSize: 9, color: "var(--text3)", letterSpacing: 1, marginBottom: 4 }}>TOP FAILURE PATTERNS</div>
                    {stats.top_failure_reasons.slice(0, 3).map((r, i) => (
                      <div key={i} className="failure-reason">{r}</div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "trades" && (
        <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
          <table>
            <thead>
              <tr><th>Symbol</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>P&L</th><th>Outcome</th><th>TA</th><th>Verdict</th><th>Edge</th></tr>
            </thead>
            <tbody>
              {trades.length === 0 ? (
                <tr><td colSpan={10} style={{ textAlign: "center", color: "var(--text3)", padding: 20 }}>No trades recorded yet. Execute paper trades to populate the journal.</td></tr>
              ) : trades.map(t => (
                <tr key={t.id} style={{ cursor: "pointer" }} onClick={() => setSelected(selected?.id === t.id ? null : t)}>
                  <td style={{ color: "var(--accent)" }}>{t.symbol}</td>
                  <td><span className={"badge " + (t.side === "buy" ? "badge-green" : "badge-red")}>{t.side}</span></td>
                  <td>{t.quantity}</td>
                  <td>₹{t.entry_price.toFixed(2)}</td>
                  <td>{t.exit_price ? `₹${t.exit_price.toFixed(2)}` : "—"}</td>
                  <td style={{ color: pnlColor(t.pnl) }}>{t.pnl != null ? `${t.pnl >= 0 ? "+" : ""}₹${t.pnl.toFixed(0)}` : "—"}</td>
                  <td><span className={"badge " + outcomeColor(t.outcome)}>{t.outcome}</span></td>
                  <td style={{ color: "var(--text3)", fontSize: 10 }}>{t.ta_signal || "—"}</td>
                  <td>{t.debate_verdict ? <span className={"badge " + (t.debate_verdict === "approve" ? "badge-green" : "badge-gray")}>{t.debate_verdict}</span> : "—"}</td>
                  <td style={{ color: (t.net_edge || 0) >= 0 ? "var(--green)" : "var(--red)", fontSize: 10 }}>
                    {t.net_edge != null ? `${t.net_edge >= 0 ? "+" : ""}${(t.net_edge * 100).toFixed(0)}%` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {selected && (
            <div className="panel fade-in" style={{ margin: "8px 0" }}>
              <div className="panel-header"><span className="accent">◈</span> TRADE DETAIL · {selected.id}</div>
              <div className="panel-body" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <div style={{ fontSize: 9, color: "var(--text3)", marginBottom: 6 }}>ANALYSIS CONTEXT AT ENTRY</div>
                  {[
                    ["TA Signal", selected.ta_signal], ["TA Score", selected.ta_score?.toFixed(3)],
                    ["MC P(up)", selected.mc_prob_up ? `${selected.mc_prob_up.toFixed(0)}%` : null],
                    ["Fundamental", selected.fundamental_bias], ["Debate Verdict", selected.debate_verdict],
                    ["Bull Conf", selected.bull_confidence ? `${(selected.bull_confidence * 100).toFixed(0)}%` : null],
                    ["Bear Conf", selected.bear_confidence ? `${(selected.bear_confidence * 100).toFixed(0)}%` : null],
                    ["Net Edge", selected.net_edge ? `${(selected.net_edge * 100).toFixed(0)}%` : null],
                    ["R:R", selected.reward_risk?.toFixed(2)],
                    ["Stop", selected.stop_price ? `₹${selected.stop_price.toFixed(2)}` : null],
                    ["Target", selected.target_price ? `₹${selected.target_price.toFixed(2)}` : null],
                  ].filter(([, v]) => v).map(([k, v]) => (
                    <div key={k as string} style={{ display: "flex", justifyContent: "space-between", padding: "2px 0", borderBottom: "1px solid var(--border2)", fontSize: 10 }}>
                      <span style={{ color: "var(--text3)" }}>{k}</span>
                      <span style={{ color: "var(--text)" }}>{v}</span>
                    </div>
                  ))}
                </div>
                <div>
                  {selected.failure_analysed && (
                    <>
                      <div style={{ fontSize: 9, color: "var(--red)", letterSpacing: 1, marginBottom: 6 }}>FAILURE REASONS</div>
                      {selected.failure_reasons.map((r, i) => <div key={i} className="failure-reason">{r}</div>)}
                      <div style={{ fontSize: 9, color: "var(--accent)", letterSpacing: 1, margin: "8px 0 6px" }}>IMPROVEMENT SUGGESTIONS</div>
                      {selected.improvement_suggestions.map((s, i) => <div key={i} className="suggestion">{s}</div>)}
                    </>
                  )}
                  {!selected.failure_analysed && selected.outcome === "loss" && (
                    <div style={{ color: "var(--text3)", fontSize: 10 }}>Click "Analyse All Losses" to run failure analysis.</div>
                  )}
                  {selected.outcome !== "loss" && (
                    <div style={{ color: "var(--text3)", fontSize: 10 }}>Failure analysis only runs on losing trades.</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "failures" && (
        <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
          {trades.filter(t => t.failure_analysed).length === 0 ? (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: "100%", gap: 12, color: "var(--text3)" }}>
              <div style={{ fontSize: 32 }}>🔍</div>
              <div style={{ fontSize: 11, letterSpacing: 2 }}>NO FAILURE ANALYSIS YET</div>
              <div style={{ fontSize: 10 }}>Record losing trades and click "Analyse All Losses"</div>
            </div>
          ) : trades.filter(t => t.failure_analysed).map(t => (
            <div key={t.id} className="panel fade-in" style={{ marginBottom: 8 }}>
              <div className="panel-header">
                <span style={{ color: "var(--red)" }}>◈</span>
                {t.symbol} · {new Date(t.entry_time * 1000).toLocaleDateString()} ·
                <span style={{ color: "var(--red)", marginLeft: 4 }}>₹{t.pnl?.toFixed(0)} loss</span>
              </div>
              <div className="panel-body" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <div style={{ fontSize: 9, color: "var(--red)", letterSpacing: 1, marginBottom: 6 }}>WHY DID THIS TRADE FAIL?</div>
                  {t.failure_reasons.map((r, i) => <div key={i} className="failure-reason">{r}</div>)}
                </div>
                <div>
                  <div style={{ fontSize: 9, color: "var(--accent)", letterSpacing: 1, marginBottom: 6 }}>WHAT SHOULD BE IMPROVED?</div>
                  {t.improvement_suggestions.map((s, i) => <div key={i} className="suggestion">{s}</div>)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
