"use client";
import { useState } from "react";
import { jpost, jget } from "@/lib/api";
import { tradeSymbol } from "@/lib/selected";

interface ScanStock {
  symbol: string; company_name: string; exchange: string; sector: string;
  cap_tier: string; last_price: number; day_change_pct: number;
  market_cap_cr: number; avg_volume: number; liquidity: string;
  tradability: string; scan_signal: string; scan_score: number;
  scan_tags: string[]; opportunity_score: number; volatility_pct: number;
}

interface ScanResult {
  total_scanned: number; total_matched: number;
  bullish: number; bearish: number; elapsed_ms: number;
  stocks: ScanStock[];
}

const TAG_COLORS: Record<string, string> = {
  breakout: "badge-green", breakdown: "badge-red",
  unusual_volume: "badge-blue", strong_momentum_up: "badge-green",
  momentum_up: "badge-green", strong_momentum_down: "badge-red",
  momentum_down: "badge-red", near_support: "badge-yellow",
  near_resistance: "badge-yellow", oversold: "badge-green",
  overbought: "badge-red", supertrend_up: "badge-green",
  supertrend_down: "badge-red", high_volatility: "badge-purple",
  penny_stock: "badge-red", accumulation: "badge-green",
};

const PRESET_SCANS = [
  { label: "🚀 Top Bullish", signal: "BUY", tradeable_only: true },
  { label: "📉 Top Bearish", signal: "SELL", tradeable_only: true },
  { label: "💥 Breakouts", tags: ["breakout"], tradeable_only: true },
  { label: "📊 Unusual Volume", tags: ["unusual_volume"] },
  { label: "🔵 Large Cap BUY", signal: "BUY", cap_tiers: ["large_cap"] },
  { label: "🟡 Mid Cap BUY", signal: "BUY", cap_tiers: ["mid_cap"] },
  { label: "🟠 Small Cap", cap_tiers: ["small_cap"] },
  { label: "⚡ High Momentum", tags: ["strong_momentum_up"] },
  { label: "📍 Near Support", tags: ["near_support"] },
  { label: "🔴 Oversold", tags: ["oversold"] },
];

export default function ScannerView() {
  const [result, setResult] = useState<ScanResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Filter state
  const [exchange, setExchange] = useState("ALL");
  const [capTiers, setCapTiers] = useState<string[]>([]);
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minVolume, setMinVolume] = useState("");
  const [signal, setSignal] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  const [tradeableOnly, setTradeableOnly] = useState(false);
  const [sector, setSector] = useState("");
  const [minChange, setMinChange] = useState("");
  const [maxChange, setMaxChange] = useState("");
  const [minVol, setMinVol] = useState("");
  const [limit, setLimit] = useState("50");
  const [deep, setDeep] = useState(false);

  const buildRequest = (overrides: Record<string, any> = {}) => ({
    exchange: exchange !== "ALL" ? exchange : null,
    cap_tiers: capTiers,
    min_price: parseFloat(minPrice) || 0,
    max_price: parseFloat(maxPrice) || 0,
    min_avg_volume: parseFloat(minVolume) || 0,
    signal: signal || null,
    tags,
    tradeable_only: tradeableOnly,
    sector: sector || null,
    min_change_pct: parseFloat(minChange) || -100,
    max_change_pct: parseFloat(maxChange) || 100,
    min_volatility: parseFloat(minVol) || 0,
    limit: parseInt(limit) || 50,
    deep,
    deep_top_n: 30,
    ...overrides,
  });

  const scan = async (overrides: Record<string, any> = {}) => {
    setLoading(true); setError(""); setResult(null);
    try {
      const r = await jpost<ScanResult>("/universe/scan", buildRequest(overrides));
      setResult(r);
    } catch (e: any) { setError(e.message); }
    setLoading(false);
  };

  const runPreset = (preset: Record<string, any>) => {
    const { label, ...rest } = preset;
    scan(rest);
  };

  const toggleCapTier = (tier: string) => {
    setCapTiers(prev => prev.includes(tier) ? prev.filter(t => t !== tier) : [...prev, tier]);
  };

  const toggleTag = (tag: string) => {
    setTags(prev => prev.includes(tag) ? prev.filter(t => t !== tag) : [...prev, tag]);
  };

  const pnlColor = (v: number) => v > 0 ? "var(--green)" : v < 0 ? "var(--red)" : "var(--text)";

  return (
    <div style={{ display: "flex", height: "100%", gap: 6, padding: 6, overflow: "hidden" }}>
      {/* LEFT: Filter panel */}
      <div style={{ width: 240, flexShrink: 0, display: "flex", flexDirection: "column", gap: 6, overflow: "auto" }}>
        {/* Preset scans */}
        <div className="panel">
          <div className="panel-header"><span className="accent">◈</span> PRESET SCANS</div>
          <div className="panel-body" style={{ padding: 6, display: "flex", flexDirection: "column", gap: 4 }}>
            {PRESET_SCANS.map(p => (
              <button key={p.label} className="btn" style={{ textAlign: "left", fontSize: 10, padding: "4px 8px" }}
                onClick={() => runPreset(p)} disabled={loading}>
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Custom filters */}
        <div className="panel" style={{ flex: 1 }}>
          <div className="panel-header"><span className="accent">◈</span> CUSTOM FILTERS</div>
          <div className="panel-body" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div>
              <div className="stat-label" style={{ marginBottom: 4 }}>Exchange</div>
              <select value={exchange} onChange={e => setExchange(e.target.value)} style={{ width: "100%" }}>
                <option value="ALL">All</option>
                <option value="NSE">NSE</option>
                <option value="BSE">BSE</option>
              </select>
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 4 }}>Signal</div>
              <select value={signal} onChange={e => setSignal(e.target.value)} style={{ width: "100%" }}>
                <option value="">All</option>
                <option value="BUY">BUY</option>
                <option value="SELL">SELL</option>
                <option value="HOLD">HOLD</option>
              </select>
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 4 }}>Cap Tier</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                {["large_cap", "mid_cap", "small_cap", "micro_cap", "nano_cap", "penny"].map(t => (
                  <button key={t} className={"btn" + (capTiers.includes(t) ? " btn-accent" : "")}
                    style={{ padding: "2px 6px", fontSize: 9 }} onClick={() => toggleCapTier(t)}>
                    {t.replace("_cap", "").replace("_", " ")}
                  </button>
                ))}
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
              <div>
                <div className="stat-label" style={{ marginBottom: 2 }}>Min Price ₹</div>
                <input value={minPrice} onChange={e => setMinPrice(e.target.value)} style={{ width: "100%" }} placeholder="0" />
              </div>
              <div>
                <div className="stat-label" style={{ marginBottom: 2 }}>Max Price ₹</div>
                <input value={maxPrice} onChange={e => setMaxPrice(e.target.value)} style={{ width: "100%" }} placeholder="∞" />
              </div>
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 2 }}>Min Avg Volume</div>
              <input value={minVolume} onChange={e => setMinVolume(e.target.value)} style={{ width: "100%" }} placeholder="0" />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
              <div>
                <div className="stat-label" style={{ marginBottom: 2 }}>Min Chg%</div>
                <input value={minChange} onChange={e => setMinChange(e.target.value)} style={{ width: "100%" }} placeholder="-100" />
              </div>
              <div>
                <div className="stat-label" style={{ marginBottom: 2 }}>Max Chg%</div>
                <input value={maxChange} onChange={e => setMaxChange(e.target.value)} style={{ width: "100%" }} placeholder="100" />
              </div>
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 2 }}>Min Volatility%</div>
              <input value={minVol} onChange={e => setMinVol(e.target.value)} style={{ width: "100%" }} placeholder="0" />
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 2 }}>Sector</div>
              <input value={sector} onChange={e => setSector(e.target.value)} style={{ width: "100%" }} placeholder="e.g. Banking" />
            </div>
            <div>
              <div className="stat-label" style={{ marginBottom: 4 }}>Tags</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 3 }}>
                {["breakout", "breakdown", "unusual_volume", "near_support", "oversold", "overbought", "high_volatility"].map(t => (
                  <button key={t} className={"btn" + (tags.includes(t) ? " btn-accent" : "")}
                    style={{ padding: "2px 5px", fontSize: 8 }} onClick={() => toggleTag(t)}>
                    {t.replace(/_/g, " ")}
                  </button>
                ))}
              </div>
            </div>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10, color: "var(--text2)", cursor: "pointer" }}>
              <input type="checkbox" checked={tradeableOnly} onChange={e => setTradeableOnly(e.target.checked)} />
              Tradeable stocks only
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10, color: "var(--text2)", cursor: "pointer" }}>
              <input type="checkbox" checked={deep} onChange={e => setDeep(e.target.checked)} />
              Deep TA scan (slower)
            </label>
            <div>
              <div className="stat-label" style={{ marginBottom: 2 }}>Result Limit</div>
              <input value={limit} onChange={e => setLimit(e.target.value)} style={{ width: "100%" }} />
            </div>
            <button className="btn btn-accent" style={{ width: "100%", padding: 8 }} onClick={() => scan()} disabled={loading}>
              {loading ? <span className="spinner" /> : "🔍 SCAN UNIVERSE"}
            </button>
            {error && <div style={{ fontSize: 10, color: "var(--red)" }}>{error}</div>}
          </div>
        </div>
      </div>

      {/* RIGHT: Results */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 6, overflow: "hidden" }}>
        {!result && !loading && (
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 12, color: "var(--text3)" }}>
            <div style={{ fontSize: 40 }}>🔍</div>
            <div style={{ fontSize: 12, letterSpacing: 2 }}>SELECT A PRESET OR BUILD A CUSTOM SCAN</div>
            <div style={{ fontSize: 10 }}>Scans the entire NSE + BSE universe — large cap to penny stocks</div>
          </div>
        )}

        {loading && (
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 12 }}>
            <div style={{ fontSize: 24 }}>⚙</div>
            <div style={{ color: "var(--accent)", letterSpacing: 2, fontSize: 11 }}>SCANNING UNIVERSE...</div>
          </div>
        )}

        {result && (
          <>
            {/* Summary bar */}
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexShrink: 0 }}>
              <span className="badge badge-blue">{result.total_scanned.toLocaleString()} scanned</span>
              <span className="badge badge-gray">{result.total_matched.toLocaleString()} matched</span>
              <span className="badge badge-green">{result.bullish} bullish</span>
              <span className="badge badge-red">{result.bearish} bearish</span>
              <span style={{ fontSize: 9, color: "var(--text3)" }}>{result.elapsed_ms.toFixed(0)}ms</span>
            </div>

            {/* Results table */}
            <div style={{ flex: 1, overflow: "auto" }} className="fade-in">
              <table>
                <thead>
                  <tr>
                    <th>#</th><th>Symbol</th><th>Company</th><th>Exchange</th>
                    <th>Cap</th><th>Price</th><th>Chg%</th><th>Volume</th>
                    <th>Liquidity</th><th>Signal</th><th>Score</th><th>Tags</th><th>Opportunity</th>
                  </tr>
                </thead>
                <tbody>
                  {result.stocks.map((s, i) => (
                    <tr key={s.symbol + s.exchange}>
                      <td style={{ color: "var(--text3)", fontSize: 10 }}>{i + 1}</td>
                      <td style={{ color: "var(--accent)", fontWeight: 700, cursor: "pointer" }}
                          title="Click to trade" onClick={() => tradeSymbol(s.symbol)}>{s.symbol}</td>
                      <td style={{ maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: 10, color: "var(--text2)" }}>{s.company_name}</td>
                      <td><span className="badge badge-gray" style={{ fontSize: 8 }}>{s.exchange}</span></td>
                      <td style={{ fontSize: 9, color: "var(--text3)" }}>{s.cap_tier.replace("_cap", "").replace("_", " ")}</td>
                      <td>{s.last_price > 0 ? `₹${s.last_price.toFixed(2)}` : "—"}</td>
                      <td style={{ color: pnlColor(s.day_change_pct) }}>
                        {s.day_change_pct !== 0 ? `${s.day_change_pct >= 0 ? "+" : ""}${s.day_change_pct.toFixed(2)}%` : "—"}
                      </td>
                      <td style={{ fontSize: 10, color: "var(--text3)" }}>{s.avg_volume > 0 ? s.avg_volume.toLocaleString("en-IN", { maximumFractionDigits: 0 }) : "—"}</td>
                      <td style={{ fontSize: 9, color: s.liquidity === "high" ? "var(--green)" : s.liquidity === "medium" ? "var(--yellow)" : "var(--text3)" }}>{s.liquidity}</td>
                      <td><span className={"badge " + (s.scan_signal === "BUY" ? "badge-green" : s.scan_signal === "SELL" ? "badge-red" : "badge-gray")}>{s.scan_signal}</span></td>
                      <td style={{ color: pnlColor(s.scan_score) }}>{s.scan_score.toFixed(3)}</td>
                      <td style={{ maxWidth: 160 }}>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 2 }}>
                          {s.scan_tags.slice(0, 3).map(t => (
                            <span key={t} className={"badge " + (TAG_COLORS[t] || "badge-gray")} style={{ fontSize: 7 }}>
                              {t.replace(/_/g, " ")}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                          <div style={{ width: 50, height: 4, background: "var(--bg3)", borderRadius: 2 }}>
                            <div style={{ width: `${s.opportunity_score * 100}%`, height: "100%", background: "var(--accent)", borderRadius: 2 }} />
                          </div>
                          <span style={{ fontSize: 9, color: "var(--text3)" }}>{(s.opportunity_score * 100).toFixed(0)}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
