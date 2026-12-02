"use client";
import { useState } from "react";
import { jget, jpost } from "@/lib/api";

export default function ProfessionalView() {
  const [symbol, setSymbol] = useState("RELIANCE");
  const [qty, setQty] = useState("10");
  const [a, setA] = useState<any>(null);
  const [debate, setDebate] = useState<any>(null);
  const [pf, setPf] = useState<any>(null);
  const [status, setStatus] = useState("");
  const [orderMsg, setOrderMsg] = useState("");

  const fmt = (n: any) => (n === null || n === undefined ? "—" :
    typeof n === "number" ? n.toLocaleString() : n);

  async function analyze() {
    setStatus("analyzing…");
    try {
      const res = await jget(`/analyze/${symbol}?news=true`);
      setA(res); setStatus("updated " + new Date().toLocaleTimeString());
      refreshPortfolio();
    } catch (e: any) { setStatus("error: " + e.message); }
  }
  async function runDebate() {
    setDebate({ verdict: "…running…" });
    try { setDebate(await jget(`/debate/${symbol}`)); }
    catch { setDebate({ verdict: "error" }); }
  }
  async function order(side: string) {
    try {
      const o = await jpost("/paper/order", { symbol, side, quantity: parseInt(qty || "0") });
      setOrderMsg(`${side} ${qty} ${symbol}: ${o.status}` +
        (o.reason ? ` (${o.reason})` : ` @ ${o.fill_price}`));
      refreshPortfolio();
    } catch { setOrderMsg("order error"); }
  }
  async function refreshPortfolio() {
    try { setPf(await jget("/paper/portfolio")); } catch {}
  }

  const q = a?.quote || {}, t = a?.technical || {}, mc = a?.montecarlo || {},
        rk = a?.risk || {}, tl = a?.trade_levels || {};
  const chg = q.change_pct || 0;
  const v = debate?.verdict || "—";

  return (
    <section>
      <div className="row" style={{ marginBottom: 16, alignItems: "center" }}>
        <input value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())} />
        <button className="act" onClick={analyze}>Analyze</button>
        <button className="act ghost" onClick={runDebate}>Run Debate</button>
        <span className="muted">{status}</span>
      </div>
      <div className="row">
        <div className="card">
          <h3>Quote</h3>
          <div className="big">{fmt(q.price)}</div>
          <div className={chg >= 0 ? "pos" : "neg"}>{chg >= 0 ? "+" : ""}{chg}%</div>
          <div className="kv"><span className="k">Source</span><span>{q.source || "—"}</span></div>
          <div className="kv"><span className="k">Delay</span><span>{(q.delay_seconds ?? "—")}s</span></div>
        </div>
        <div className="card">
          <h3>Technical</h3>
          <div className="kv"><span className="k">Signal</span><span>{t.signal || "—"}</span></div>
          <div className="kv"><span className="k">Score</span><span>{t.score ?? "—"}</span></div>
          <div className="kv"><span className="k">RSI</span><span>{t.rsi ?? "—"}</span></div>
          <div className="kv"><span className="k">Supertrend</span><span>{t.supertrend || "—"}</span></div>
          <div className="kv"><span className="k">S / R</span><span>{fmt(t.nearest_support)} / {fmt(t.nearest_resistance)}</span></div>
        </div>
        <div className="card">
          <h3>Quant / Risk</h3>
          <div className="kv"><span className="k">P(up)/P(down)</span><span>{mc.prob_up ?? "—"}% / {mc.prob_down ?? "—"}%</span></div>
          <div className="kv"><span className="k">Reward:Risk</span><span>{rk.reward_risk ?? "—"}</span></div>
          <div className="kv"><span className="k">Ann. Vol</span><span>{rk.annualised_vol_pct ?? "—"}%</span></div>
          <div className="kv"><span className="k">Max DD</span><span>{rk.max_drawdown_pct ?? "—"}%</span></div>
        </div>
      </div>
      <div className="row" style={{ marginTop: 16 }}>
        <div className="card" style={{ flex: 2 }}>
          <h3>Debate Verdict (Bull vs Bear → Judge)</h3>
          <div className={"verdict v-" + v}>{String(v).toUpperCase()}</div>
          <div className="muted" style={{ marginTop: 6 }}>
            {debate?.final_ruling ? debate.final_ruling.rationale : "Run a debate to see the ruling."}
          </div>
        </div>
        <div className="card">
          <h3>Paper Trade</h3>
          <div className="kv"><span className="k">Entry/Stop/Target</span>
            <span>{fmt(tl.entry)} / {fmt(tl.stop)} / {fmt(tl.target)}</span></div>
          <div className="hire" style={{ margin: "10px 0" }}>
            <input value={qty} onChange={e => setQty(e.target.value)} style={{ width: 70 }} />
            <button className="act" onClick={() => order("buy")}>Buy</button>
            <button className="act sell" onClick={() => order("sell")}>Sell</button>
          </div>
          <div className="kv"><span className="k">Equity</span><span>{fmt(pf?.equity)}</span></div>
          <div className="kv"><span className="k">Cash</span><span>{fmt(pf?.cash)}</span></div>
          <div className="kv"><span className="k">Realised P&L</span>
            <span className={(pf?.realised_pnl ?? 0) >= 0 ? "pos" : "neg"}>{fmt(pf?.realised_pnl)}</span></div>
          <div className="muted">{orderMsg}</div>
        </div>
      </div>
      <p className="note">Near-real-time data (Angel One primary, Yahoo fallback).
        Probability-weighted, not guarantees. Paper trading only — not financial advice.</p>
    </section>
  );
}
