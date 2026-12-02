"use client";
import { useEffect, useRef, useState } from "react";
import { jget, jpost } from "@/lib/api";
import { getSelectedSymbol, setSelectedSymbol, subscribeSymbol } from "@/lib/selected";

const UNIVERSE = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
                  "SBIN", "ITC", "LT", "AXISBANK", "HINDUNILVR"];
const fmt = (n: any) => (n === null || n === undefined || n === "")
  ? "—" : (typeof n === "number" ? n.toLocaleString(undefined, { maximumFractionDigits: 2 }) : n);

export default function TradingView() {
  const [symbol, setSymbol] = useState(getSelectedSymbol());
  const [tf, setTf] = useState("5m");
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [otype, setOtype] = useState<"market" | "limit" | "sl_m" | "sl_l">("market");
  const [product, setProduct] = useState<"cnc" | "mis">("cnc");
  const [qty, setQty] = useState("10");
  const [limitPx, setLimitPx] = useState("0");
  const [trigPx, setTrigPx] = useState("0");
  const [quote, setQuote] = useState<any>(null);
  const [analysis, setAnalysis] = useState<any>(null);
  const [debate, setDebate] = useState<any>(null);
  const [pf, setPf] = useState<any>(null);
  const [orders, setOrders] = useState<any>({ orders: [], pending: [] });
  const [indices, setIndices] = useState<any[]>([]);
  const [wl, setWl] = useState<Record<string, any>>({});
  const [msg, setMsg] = useState("");
  const [toasts, setToasts] = useState<{ id: number; text: string; ok: boolean }[]>([]);
  function toast(text: string, ok: boolean) {
    const id = Date.now() + Math.random();
    setToasts(ts => [...ts, { id, text, ok }]);
    setTimeout(() => setToasts(ts => ts.filter(t => t.id !== id)), 4000);
  }
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const candlesRef = useRef<any[]>([]);
  const crossRef = useRef<{ cx: number; cy: number } | null>(null);
  const prevPx = useRef<Record<string, number>>({});

  // React to a symbol selected from Universe/Scanner tabs.
  useEffect(() => subscribeSymbol((s) => setSymbol(s)), []);

  useEffect(() => { loadChart(); analyze(); /* eslint-disable-next-line */ }, [symbol, tf]);

  useEffect(() => {
    const boot = () => { refreshPf(); refreshOrders(); refreshIndices(); refreshWatchlist(); };
    boot();
    const a = setInterval(() => { refreshPf(); refreshOrders(); }, 6000);
    const b = setInterval(refreshIndices, 10000);
    const c = setInterval(refreshWatchlist, 8000);
    const d = setInterval(loadChart, 30000);
    return () => { [a, b, c, d].forEach(clearInterval); };
    // eslint-disable-next-line
  }, []);

  async function loadChart() {
    try {
      const d = await jget<any>(`/chart/${symbol}?interval=${tf}&lookback=${tf === "1d" ? "1y" : "5d"}`);
      candlesRef.current = d.candles || [];
      drawChart();
      const c = candlesRef.current;
      if (c.length) setQuote((q: any) => ({ ...(q || {}), price: c[c.length - 1].c }));
    } catch {}
  }

  function drawChart() {
    const cv = canvasRef.current; if (!cv) return;
    const w = cv.clientWidth || 600; cv.width = w; const h = cv.height;
    const ctx = cv.getContext("2d"); if (!ctx) return;
    ctx.clearRect(0, 0, w, h);
    const data = candlesRef.current.slice(-120); if (!data.length) return;
    const volH = 46;                 // volume strip height at the bottom
    const priceH = h - volH - 4;
    const hi = Math.max(...data.map(c => c.h)), lo = Math.min(...data.map(c => c.l));
    const pad = (hi - lo) * 0.08 || 1, top = hi + pad, bot = lo - pad;
    const y = (v: number) => priceH - ((v - bot) / (top - bot)) * priceH;
    const cw = w / data.length, bw = Math.max(1, cw * 0.6);
    const maxVol = Math.max(...data.map(c => c.v || 0), 1);

    // price grid lines + labels
    ctx.strokeStyle = "rgba(26,58,92,0.4)"; ctx.fillStyle = "#4a7a9b";
    ctx.font = "9px monospace"; ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const gy = (priceH / 4) * i;
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke();
      const pv = top - ((top - bot) / 4) * i;
      ctx.fillText(pv.toFixed(1), 3, gy + 9);
    }

    data.forEach((c, i) => {
      const x = i * cw + cw / 2, up = c.c >= c.o;
      const col = up ? "#00ff88" : "#ff3366";
      // volume bar
      const vh = ((c.v || 0) / maxVol) * volH;
      ctx.fillStyle = up ? "rgba(0,255,136,0.25)" : "rgba(255,51,102,0.25)";
      ctx.fillRect(x - bw / 2, h - vh, bw, vh);
      // candle
      ctx.strokeStyle = col; ctx.fillStyle = col;
      ctx.beginPath(); ctx.moveTo(x, y(c.h)); ctx.lineTo(x, y(c.l)); ctx.stroke();
      const yo = y(c.o), yc = y(c.c); ctx.fillRect(x - bw / 2, Math.min(yo, yc), bw, Math.max(1, Math.abs(yc - yo)));
    });

    // last-price dashed line + label
    const last = data[data.length - 1].c;
    ctx.strokeStyle = "rgba(0,212,255,0.6)"; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(0, y(last)); ctx.lineTo(w, y(last)); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = "#00d4ff"; ctx.fillRect(w - 56, y(last) - 8, 54, 14);
    ctx.fillStyle = "#050a0f"; ctx.font = "bold 10px monospace";
    ctx.fillText(last.toFixed(2), w - 52, y(last) + 2);

    // crosshair
    if (crossRef.current) {
      const { cx, cy } = crossRef.current;
      ctx.strokeStyle = "rgba(122,168,204,0.4)"; ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, h); ctx.moveTo(0, cy); ctx.lineTo(w, cy); ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  async function analyze() {
    try {
      const a = await jget<any>(`/analyze/${symbol}?news=true`);
      setAnalysis(a); setQuote(a.quote);
    } catch {}
  }
  async function runDebate() {
    setDebate({ verdict: "…" });
    try { setDebate(await jget<any>(`/debate/${symbol}`)); } catch { setDebate({ verdict: "error" }); }
  }
  async function placeOrder() {
    const body = {
      symbol, side, quantity: parseInt(qty || "0"), order_type: otype, product,
      limit_price: (otype === "limit" || otype === "sl_l") ? parseFloat(limitPx || "0") : 0,
      trigger_price: (otype === "sl_m" || otype === "sl_l") ? parseFloat(trigPx || "0") : 0,
    };
    try {
      const o = await jpost<any>("/paper/order", body);
      const line = `${o.side.toUpperCase()} ${o.quantity} ${o.symbol} [${o.order_type}/${o.product}] → ${o.status}` +
        (o.reason ? ` · ${o.reason}` : (o.status === "filled" ? ` @ ${o.fill_price}` : ""));
      setMsg(line);
      toast(line, o.status === "filled" || o.status === "pending" || o.status === "trigger_pending");
      refreshPf(); refreshOrders();
    } catch { setMsg("order error"); toast("Order failed", false); }
  }
  async function cancelOrder(id: string) { await jpost("/paper/cancel", { order_id: id }); refreshOrders(); }
  async function refreshPf() { try { setPf(await jget("/paper/positions")); } catch {} }
  async function refreshOrders() { try { setOrders(await jget("/paper/orders")); } catch {} }
  async function refreshIndices() { try { const d = await jget<any>("/market/indices"); setIndices(d.indices || []); } catch {} }
  async function refreshWatchlist() {
    const out: Record<string, any> = {};
    await Promise.all(UNIVERSE.map(async s => { try { out[s] = await jget(`/quote/${s}`); } catch {} }));
    setWl(out);
  }

  const t = analysis?.technical || {}, mc = analysis?.montecarlo || {}, rk = analysis?.risk || {};
  const tl = analysis?.trade_levels || {};
  const v = debate?.verdict || "—";

  return (
    <>
      {/* indices ticker */}
      <div style={{ display: "flex", gap: 18, overflowX: "auto", padding: "6px 2px", marginBottom: 8, fontSize: 12 }}>
        {indices.map((x) => (
          <span key={x.name} style={{ whiteSpace: "nowrap" }}>
            <b>{x.name}</b> {fmt(x.value)}{" "}
            <span style={{ color: (x.change_pct || 0) >= 0 ? "var(--green)" : "var(--red)" }}>
              {x.change_pct != null ? `${x.change_pct >= 0 ? "+" : ""}${x.change_pct}%` : ""}
            </span>
          </span>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "190px 1fr 290px", gap: 10 }}>
        {/* watchlist */}
        <div className="panel" style={{ maxHeight: 620, overflow: "auto" }}>
          <h3>Watchlist</h3>
          {UNIVERSE.map((s) => {
            const q = wl[s] || {}; const c = q.change_pct || 0;
            const prev = prevPx.current[s];
            const flash = (q.price && prev !== undefined && q.price !== prev)
              ? (q.price > prev ? "flash-up" : "flash-down") : "";
            if (q.price) prevPx.current[s] = q.price;
            return (
              <div key={s} onClick={() => setSelectedSymbol(s)} className={flash}
                   style={{ display: "flex", justifyContent: "space-between", padding: "5px 6px",
                            borderRadius: 6, cursor: "pointer",
                            background: s === symbol ? "var(--bg3)" : "transparent" }}>
                <span style={{ fontWeight: 600 }}>{s}</span>
                <span>{fmt(q.price)} <span style={{ color: c >= 0 ? "var(--green)" : "var(--red)", fontSize: 11 }}>{c >= 0 ? "+" : ""}{c}%</span></span>
              </div>
            );
          })}
        </div>

        {/* center: chart + positions + orders */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="panel">
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 6 }}>
              <div><div className="muted">{symbol}</div>
                <div style={{ fontSize: 24, fontWeight: 700 }}>{fmt(quote?.price)}</div></div>
              <div className="spacer" />
              {["5m", "15m", "1d"].map((x) => (
                <button key={x} onClick={() => setTf(x)}
                        className={tf === x ? "active" : ""}
                        style={{ padding: "3px 10px", borderRadius: 5, cursor: "pointer",
                                 border: "1px solid var(--border)", fontSize: 11,
                                 background: tf === x ? "var(--accent)" : "var(--bg3)",
                                 color: tf === x ? "#fff" : "var(--muted)" }}>{x}</button>
              ))}
            </div>
            <canvas ref={canvasRef} height={320}
              onMouseMove={(e) => {
                const r = (e.target as HTMLCanvasElement).getBoundingClientRect();
                crossRef.current = { cx: e.clientX - r.left, cy: e.clientY - r.top };
                drawChart();
              }}
              onMouseLeave={() => { crossRef.current = null; drawChart(); }}
              style={{ width: "100%", background: "var(--bg)", borderRadius: 6, cursor: "crosshair" }} />
          </div>

          <div className="panel" style={{ maxHeight: 170, overflow: "auto" }}>
            <h3>Open Positions</h3>
            <table style={{ width: "100%", fontSize: 12 }}>
              <thead><tr><th>Sym</th><th style={{ textAlign: "right" }}>Qty</th><th style={{ textAlign: "right" }}>Avg</th>
                <th style={{ textAlign: "right" }}>LTP</th><th style={{ textAlign: "right" }}>P&L</th></tr></thead>
              <tbody>
                {(pf?.positions || []).length === 0
                  ? <tr><td colSpan={5} className="muted">No open positions.</td></tr>
                  : pf.positions.map((p: any) => (
                    <tr key={p.symbol}><td>{p.symbol}</td><td style={{ textAlign: "right" }}>{p.quantity}</td>
                      <td style={{ textAlign: "right" }}>{fmt(p.avg_cost)}</td>
                      <td style={{ textAlign: "right" }}>{fmt(p.last_price)}</td>
                      <td style={{ textAlign: "right", color: (p.unrealised_pnl || 0) >= 0 ? "var(--green)" : "var(--red)" }}>
                        {fmt(p.unrealised_pnl)} ({p.unrealised_pnl_pct || 0}%)</td></tr>
                  ))}
              </tbody>
            </table>
          </div>

          <div className="panel" style={{ maxHeight: 160, overflow: "auto" }}>
            <h3>Orders & Order Book</h3>
            <table style={{ width: "100%", fontSize: 12 }}>
              <thead><tr><th>Time</th><th>Sym</th><th>Side</th><th>Type</th>
                <th style={{ textAlign: "right" }}>Qty</th><th style={{ textAlign: "right" }}>Px</th><th>Status</th><th /></tr></thead>
              <tbody>
                {(orders.orders || []).length === 0
                  ? <tr><td colSpan={8} className="muted">No orders yet.</td></tr>
                  : orders.orders.slice(0, 12).map((o: any) => (
                    <tr key={o.id}><td>{new Date(o.timestamp * 1000).toLocaleTimeString()}</td><td>{o.symbol}</td>
                      <td style={{ color: o.side === "buy" ? "var(--green)" : "var(--red)" }}>{o.side}</td>
                      <td>{o.order_type}</td><td style={{ textAlign: "right" }}>{o.quantity}</td>
                      <td style={{ textAlign: "right" }}>{fmt(o.order_type === "limit" ? o.limit_price : (o.fill_price || o.requested_price))}</td>
                      <td>{o.status}</td>
                      <td>{(o.status === "pending" || o.status === "trigger_pending")
                        ? <span className="muted" style={{ cursor: "pointer", color: "var(--accent)" }} onClick={() => cancelOrder(o.id)}>cancel</span> : ""}</td></tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* right: order ticket + analysis */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="panel">
            <h3>Order Ticket</h3>
            <div style={{ display: "flex", gap: 4, marginBottom: 6 }}>
              {(["buy", "sell"] as const).map(s => (
                <button key={s} onClick={() => setSide(s)}
                        style={{ flex: 1, padding: 8, borderRadius: 6, fontWeight: 700, cursor: "pointer", border: "1px solid var(--border)",
                                 background: side === s ? (s === "buy" ? "var(--green)" : "var(--red)") : "var(--bg3)",
                                 color: side === s ? "#06281d" : "var(--muted)" }}>{s.toUpperCase()}</button>
              ))}
            </div>
            <div style={{ display: "flex", gap: 4, marginBottom: 6 }}>
              {(["market", "limit", "sl_m", "sl_l"] as const).map(x => (
                <button key={x} onClick={() => setOtype(x)}
                        style={{ flex: 1, padding: 6, borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: "pointer", border: "1px solid var(--border)",
                                 background: otype === x ? "var(--accent)" : "var(--bg3)", color: otype === x ? "#fff" : "var(--muted)" }}>
                  {x.toUpperCase().replace("_", "-")}</button>
              ))}
            </div>
            <div style={{ display: "flex", gap: 4, marginBottom: 6 }}>
              {(["cnc", "mis"] as const).map(p => (
                <button key={p} onClick={() => setProduct(p)}
                        style={{ flex: 1, padding: 6, borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: "pointer", border: "1px solid var(--border)",
                                 background: product === p ? "var(--accent)" : "var(--bg3)", color: product === p ? "#fff" : "var(--muted)" }}>
                  {p.toUpperCase()}</button>
              ))}
            </div>
            <label className="muted">Symbol</label>
            <input value={symbol} onChange={e => setSelectedSymbol(e.target.value.toUpperCase())} style={inp} />
            <label className="muted">Quantity</label>
            <input value={qty} onChange={e => setQty(e.target.value)} style={inp} />
            {(otype === "limit" || otype === "sl_l") && (<><label className="muted">Limit Price</label>
              <input value={limitPx} onChange={e => setLimitPx(e.target.value)} style={inp} /></>)}
            {(otype === "sl_m" || otype === "sl_l") && (<><label className="muted">Trigger Price</label>
              <input value={trigPx} onChange={e => setTrigPx(e.target.value)} style={inp} /></>)}
            <button onClick={placeOrder}
                    style={{ width: "100%", marginTop: 10, border: "none", borderRadius: 7, padding: 11, fontWeight: 700, cursor: "pointer",
                             background: side === "buy" ? "var(--green)" : "var(--red)", color: side === "buy" ? "#06281d" : "#fff" }}>
              {side.toUpperCase()} {symbol}</button>
            <div className="muted" style={{ marginTop: 6, minHeight: 14 }}>{msg}</div>
            <div style={{ marginTop: 8, borderTop: "1px solid var(--border)", paddingTop: 6, fontSize: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span className="muted">Equity</span><span>{fmt(pf?.equity)}</span></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span className="muted">Cash</span><span>{fmt(pf?.cash)}</span></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span className="muted">Realised</span>
                <span style={{ color: (pf?.realised_pnl || 0) >= 0 ? "var(--green)" : "var(--red)" }}>{fmt(pf?.realised_pnl)}</span></div>
            </div>
          </div>

          <div className="panel" style={{ flex: 1 }}>
            <h3>Analysis & Debate</h3>
            <span className="muted" style={{ cursor: "pointer", color: "var(--accent)" }} onClick={analyze}>↻ Analyze</span>
            <span className="muted" style={{ cursor: "pointer", color: "var(--accent)", marginLeft: 12 }} onClick={runDebate}>⚖ Debate</span>
            <div style={{ marginTop: 8, fontSize: 12 }}>
              <Row k="Signal" v={t.signal} /><Row k="RSI" v={t.rsi} />
              <Row k="P(up)/P(down)" v={`${mc.prob_up ?? "—"}% / ${mc.prob_down ?? "—"}%`} />
              <Row k="Reward:Risk" v={rk.reward_risk} />
              <Row k="Entry/Stop/Target" v={`${fmt(tl.entry)}/${fmt(tl.stop)}/${fmt(tl.target)}`} />
            </div>
            <div style={{ marginTop: 10, paddingTop: 8, borderTop: "1px solid var(--border)" }}>
              <div className="muted">Verdict</div>
              <div style={{ fontSize: 18, fontWeight: 800,
                color: v === "approve" ? "var(--green)" : v === "reject" ? "var(--red)" : "var(--yellow)" }}>
                {String(v).toUpperCase()}</div>
              <div className="muted" style={{ marginTop: 4 }}>{debate?.final_ruling?.rationale || ""}</div>
            </div>
          </div>
        </div>
      </div>

      {/* order toasts */}
      <div className="toast-wrap">
        {toasts.map(t => (
          <div key={t.id} className={"toast " + (t.ok ? "ok" : "err")}>{t.text}</div>
        ))}
      </div>
    </>
  );
}

const inp: React.CSSProperties = {
  width: "100%", background: "var(--bg3)", border: "1px solid var(--border)",
  color: "var(--text)", borderRadius: 6, padding: 7, marginBottom: 2,
};
function Row({ k, v }: { k: string; v: any }) {
  return (<div style={{ display: "flex", justifyContent: "space-between" }}>
    <span className="muted">{k}</span><span>{v === null || v === undefined ? "—" : String(v)}</span></div>);
}

