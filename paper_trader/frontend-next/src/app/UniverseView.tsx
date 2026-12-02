"use client";
import { useEffect, useState, useCallback } from "react";
import { jget, jpost } from "@/lib/api";
import { tradeSymbol } from "@/lib/selected";

interface UniverseStats {
  total: number; nse_count: number; bse_count: number; both_exchanges: number;
  large_cap: number; mid_cap: number; small_cap: number; micro_cap: number;
  nano_cap: number; penny: number; unknown_cap: number;
  tradeable: number; watchlist_only: number; not_tradeable: number;
  suspended: number; sme: number; bullish: number; bearish: number;
  last_updated: number;
}

interface StockRow {
  symbol: string; company_name: string; exchange: string; sector: string;
  cap_tier: string; tradability: string; listing_status: string;
  last_price: number; market_cap_cr: number; avg_volume: number;
  avg_daily_turnover_cr: number; liquidity: string; volatility_pct: number;
  day_change_pct: number; scan_signal: string; scan_score: number;
  scan_tags: string[]; opportunity_score: number;
}

const CAP_COLORS: Record<string, string> = {
  large_cap: "var(--accent)", mid_cap: "var(--green)", small_cap: "var(--yellow)",
  micro_cap: "#ff9900", nano_cap: "#ff6600", penny: "var(--red)", unknown: "var(--text3)",
};

const TRADABILITY_BADGE: Record<string, string> = {
  tradeable: "badge-green", watchlist_only: "badge-yellow",
  not_tradeable: "badge-red", suspended: "badge-red",
};

function StatTile({ label, value, color, sub }: { label: string; value: number | string; color?: string; sub?: string }) {
  return (
    <div className="stat" style={{ minWidth: 90 }}>
      <div className="stat-label">{label}</div>
      <div className="stat-value" style={{ color: color || "var(--text)", fontSize: 20 }}>{value}</div>
      {sub && <div style={{ fontSize: 9, color: "var(--text3)" }}>{sub}</div>}
    </div>
  );
}

export default function UniverseView() {
  const [stats, setStats] = useState<UniverseStats | null>(null);
  const [stocks, setStocks] = useState<StockRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [enriching, setEnriching] = useState(false);
  const [tab, setTab] = useState<"overview" | "stocks" | "sectors">("overview");
  const [sectors, setSectors] = useState<{ sector: string; count: number }[]>([]);

  // Filters
  const [exchange, setExchange] = useState("ALL");
  const [capTier, setCapTier] = useState("");
  const [sector, setSector] = useState("");
  const [tradeableOnly, setTradeableOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const PAGE = 100;

  const loadStats = useCallback(async () => {
    try { setStats(await jget<UniverseStats>("/universe/stats")); } catch { /* */ }
  }, []);

  const loadStocks = useCallback(async (off = 0) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE), offset: String(off),
        ...(exchange !== "ALL" ? { exchange } : {}),
        ...(capTier ? { cap_tier: capTier } : {}),
        ...(sector ? { sector } : {}),
        ...(tradeableOnly ? { tradeable_only: "true" } : {}),
      });
      const r = await jget<any>(`/universe/stocks?${params}`);
      setStocks(r.stocks || []);
      setTotal(r.total || 0);
      setOffset(off);
    } catch { /* */ }
    setLoading(false);
  }, [exchange, capTier, sector, tradeableOnly]);

  const loadSectors = useCallback(async () => {
    try { setSectors((await jget<any>("/universe/sectors")).sectors || []); } catch { /* */ }
  }, []);

  useEffect(() => { loadStats(); }, [loadStats]);
  useEffect(() => { if (tab === "stocks") loadStocks(0); }, [tab, loadStocks]);
  useEffect(() => { if (tab === "sectors") loadSectors(); }, [tab, loadSectors]);

  const rebuild = async () => {
    setRebuilding(true);
    try { await jpost("/universe/rebuild", {}); await loadStats(); } catch { /* */ }
    setRebuilding(false);
  };

  const enrich = async () => {
    setEnriching(true);
    try { await jpost("/universe/enrich?max_stocks=100", {}); await loadStats(); } catch { /* */ }
    setEnriching(false);
  };

  const pnlColor = (v: number) => v > 0 ? "var(--green)" : v < 0 ? "var(--red)" : "var(--text)";

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 6, gap: 6, overflow: "hidden" }}>
      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
        <span style={{ color: "var(--accent)", fontSize: 14 }}>🌐</span>
        <span style={{ color: "var(--accent)", letterSpacing: 2, fontSize: 11, fontWeight: 700 }}>STOCK UNIVERSE · NSE + BSE</span>
        {stats && <span className="badge badge-blue">{stats.total.toLocaleString()} stocks</span>}
        <div className="spacer" />
        <div className="nav-tabs">
          {(["overview", "stocks", "sectors"] as const).map(t => (
            <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
              {t === "overview" ? "📊 Overview" : t === "stocks" ? "📋 All Stocks" : "🏭 Sectors"}
            </button>
          ))}
        </div>
        <button className="btn btn-accent" onClick={rebuild} disabled={rebuilding}>
          {rebuilding ? <span className="spinner" /> : "↺ Rebuild"}
        </button>
        <button className="btn" onClick={enrich} disabled={enriching}>
          {enriching ? <span className="spinner" /> : "⚡ Enrich"}
        </button>
      </div>

      {tab === "overview" && stats && (
        <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
          {/* Exchange split */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 12 }}>
            <div className="panel">
              <div className="panel-header"><span className="accent">◈</span> EXCHANGE COVERAGE</div>
              <div className="panel-body">
                <div className="stat-grid">
                  <StatTile label="Total Listed" value={stats.total.toLocaleString()} color="var(--accent)" />
                  <StatTile label="NSE" value={stats.nse_count.toLocaleString()} color="var(--green)" />
                  <StatTile label="BSE" value={stats.bse_count.toLocaleString()} color="var(--yellow)" />
                  <StatTile label="Both Exchanges" value={stats.both_exchanges.toLocaleString()} color="var(--purple)" />
                  <StatTile label="SME Listed" value={stats.sme.toLocaleString()} color="var(--text3)" />
                </div>
              </div>
            </div>
            <div className="panel">
              <div className="panel-header"><span className="accent">◈</span> MARKET CAP DISTRIBUTION</div>
              <div className="panel-body">
                {[
                  ["Large Cap (>₹20K Cr)", stats.large_cap, "var(--accent)"],
                  ["Mid Cap (₹5K–20K Cr)", stats.mid_cap, "var(--green)"],
                  ["Small Cap (₹500–5K Cr)", stats.small_cap, "var(--yellow)"],
                  ["Micro Cap (₹100–500 Cr)", stats.micro_cap, "#ff9900"],
                  ["Nano Cap (₹10–100 Cr)", stats.nano_cap, "#ff6600"],
                  ["Penny (price<₹10)", stats.penny, "var(--red)"],
                  ["Unknown", stats.unknown_cap, "var(--text3)"],
                ].map(([label, count, color]) => (
                  <div key={label as string} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 5 }}>
                    <span style={{ fontSize: 9, color: "var(--text3)", width: 160 }}>{label}</span>
                    <div style={{ flex: 1, height: 6, background: "var(--bg)", borderRadius: 3 }}>
                      <div style={{ width: `${Math.min((count as number) / stats.total * 100, 100)}%`, height: "100%", background: color as string, borderRadius: 3 }} />
                    </div>
                    <span style={{ fontSize: 10, color: color as string, width: 50, textAlign: "right" }}>{(count as number).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="panel">
              <div className="panel-header"><span className="accent">◈</span> TRADABILITY STATUS</div>
              <div className="panel-body">
                <div className="stat-grid">
                  <StatTile label="Tradeable" value={stats.tradeable.toLocaleString()} color="var(--green)" />
                  <StatTile label="Watchlist Only" value={stats.watchlist_only.toLocaleString()} color="var(--yellow)" />
                  <StatTile label="Not Tradeable" value={stats.not_tradeable.toLocaleString()} color="var(--red)" />
                  <StatTile label="Suspended" value={stats.suspended.toLocaleString()} color="var(--red)" />
                </div>
                <div style={{ marginTop: 12 }}>
                  <div style={{ display: "flex", gap: 8 }}>
                    <div className="stat" style={{ flex: 1, textAlign: "center" }}>
                      <div className="stat-label">Bullish</div>
                      <div className="stat-value green">{stats.bullish}</div>
                    </div>
                    <div className="stat" style={{ flex: 1, textAlign: "center" }}>
                      <div className="stat-label">Bearish</div>
                      <div className="stat-value red">{stats.bearish}</div>
                    </div>
                  </div>
                </div>
                {stats.last_updated > 0 && (
                  <div style={{ marginTop: 8, fontSize: 9, color: "var(--text3)" }}>
                    Last updated: {new Date(stats.last_updated * 1000).toLocaleString()}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Penny stock note */}
          <div className="card" style={{ borderLeft: "3px solid var(--yellow)", padding: "8px 12px" }}>
            <div style={{ fontSize: 10, color: "var(--yellow)", fontWeight: 700, marginBottom: 4 }}>⚠ PENNY STOCK RISK NOTICE</div>
            <div style={{ fontSize: 10, color: "var(--text2)", lineHeight: 1.6 }}>
              Penny stocks (price &lt; ₹10) are included in the universe but classified as WATCHLIST ONLY or NOT TRADEABLE
              unless they meet minimum volume (5,000 avg), price (₹0.50+), and liquidity thresholds.
              The system applies additional risk checks: circuit limits, bid-ask spread, manipulation risk, and data availability.
              Paper trades are only executed for stocks with TRADEABLE status.
            </div>
          </div>
        </div>
      )}

      {tab === "stocks" && (
        <div style={{ flex: 1, overflow: "hidden", display: "flex", flexDirection: "column", gap: 6 }} className="fade-in">
          {/* Filters */}
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexShrink: 0, flexWrap: "wrap" }}>
            <select value={exchange} onChange={e => setExchange(e.target.value)}>
              <option value="ALL">All Exchanges</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
            </select>
            <select value={capTier} onChange={e => setCapTier(e.target.value)}>
              <option value="">All Cap Tiers</option>
              <option value="large_cap">Large Cap</option>
              <option value="mid_cap">Mid Cap</option>
              <option value="small_cap">Small Cap</option>
              <option value="micro_cap">Micro Cap</option>
              <option value="nano_cap">Nano Cap</option>
              <option value="penny">Penny</option>
            </select>
            <input placeholder="Sector filter..." value={sector} onChange={e => setSector(e.target.value)} style={{ width: 140 }} />
            <label style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 10, color: "var(--text2)", cursor: "pointer" }}>
              <input type="checkbox" checked={tradeableOnly} onChange={e => setTradeableOnly(e.target.checked)} />
              Tradeable only
            </label>
            <button className="btn btn-accent" onClick={() => loadStocks(0)} disabled={loading}>
              {loading ? <span className="spinner" /> : "🔍 Filter"}
            </button>
            <span style={{ fontSize: 10, color: "var(--text3)" }}>{total.toLocaleString()} results</span>
            <div className="spacer" />
            <button className="btn" disabled={offset === 0} onClick={() => loadStocks(Math.max(0, offset - PAGE))}>◀ Prev</button>
            <span style={{ fontSize: 10, color: "var(--text3)" }}>{offset + 1}–{Math.min(offset + PAGE, total)}</span>
            <button className="btn" disabled={offset + PAGE >= total} onClick={() => loadStocks(offset + PAGE)}>Next ▶</button>
          </div>

          {/* Table */}
          <div style={{ flex: 1, overflow: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Symbol</th><th>Company</th><th>Exchange</th><th>Sector</th>
                  <th>Cap Tier</th><th>Price</th><th>Chg%</th><th>Mkt Cap (Cr)</th>
                  <th>Avg Vol</th><th>Liquidity</th><th>Tradability</th><th>Signal</th>
                </tr>
              </thead>
              <tbody>
                {stocks.length === 0 ? (
                  <tr><td colSpan={12} style={{ textAlign: "center", color: "var(--text3)", padding: 20 }}>
                    {loading ? <span className="spinner" /> : "No stocks. Click Filter or Rebuild to load the universe."}
                  </td></tr>
                ) : stocks.map(s => (
                  <tr key={s.symbol + s.exchange}>
                    <td style={{ color: "var(--accent)", fontWeight: 700, cursor: "pointer" }}
                        title="Click to trade" onClick={() => tradeSymbol(s.symbol)}>{s.symbol}</td>
                    <td style={{ maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "var(--text2)" }}>{s.company_name}</td>
                    <td><span className="badge badge-gray">{s.exchange}</span></td>
                    <td style={{ fontSize: 9, color: "var(--text3)" }}>{s.sector}</td>
                    <td><span style={{ fontSize: 9, color: CAP_COLORS[s.cap_tier] || "var(--text3)" }}>{s.cap_tier.replace("_", " ")}</span></td>
                    <td>{s.last_price > 0 ? `₹${s.last_price.toFixed(2)}` : "—"}</td>
                    <td style={{ color: pnlColor(s.day_change_pct) }}>
                      {s.day_change_pct !== 0 ? `${s.day_change_pct >= 0 ? "+" : ""}${s.day_change_pct.toFixed(2)}%` : "—"}
                    </td>
                    <td style={{ color: "var(--text2)" }}>{s.market_cap_cr > 0 ? s.market_cap_cr.toLocaleString("en-IN", { maximumFractionDigits: 0 }) : "—"}</td>
                    <td style={{ color: "var(--text3)", fontSize: 10 }}>{s.avg_volume > 0 ? s.avg_volume.toLocaleString("en-IN", { maximumFractionDigits: 0 }) : "—"}</td>
                    <td><span style={{ fontSize: 9, color: s.liquidity === "high" ? "var(--green)" : s.liquidity === "medium" ? "var(--yellow)" : "var(--text3)" }}>{s.liquidity}</span></td>
                    <td><span className={"badge " + (TRADABILITY_BADGE[s.tradability] || "badge-gray")} style={{ fontSize: 8 }}>{s.tradability.replace("_", " ")}</span></td>
                    <td><span className={"badge " + (s.scan_signal === "BUY" ? "badge-green" : s.scan_signal === "SELL" ? "badge-red" : "badge-gray")}>{s.scan_signal}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "sectors" && (
        <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 8 }}>
            {sectors.map(s => (
              <div key={s.sector} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 11, color: "var(--text)" }}>{s.sector}</span>
                <span style={{ fontSize: 14, fontWeight: 700, color: "var(--accent)" }}>{s.count}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
