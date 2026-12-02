"use client";
import { useState } from "react";
import { jget, MasterDebate, DomainDebate } from "@/lib/api";

function verdictBadge(v: string) {
  const map: Record<string, string> = {
    approve: "badge-green", approve_buy: "badge-green", approve_sell: "badge-green",
    reject: "badge-red", abstain: "badge-yellow",
    needs_proof: "badge-purple", wait_for_confirmation: "badge-yellow",
    request_more_evidence: "badge-purple",
  };
  return <span className={"badge " + (map[v] || "badge-gray")}>{v.replace(/_/g, " ").toUpperCase()}</span>;
}

function ConfBar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="conf-bar">
      <span className="conf-label">{label}</span>
      <div className="conf-track" style={{ flex: 1 }}>
        <div className="conf-fill" style={{ width: `${Math.round(value * 100)}%`, background: color, height: "100%", borderRadius: 2 }} />
      </div>
      <span style={{ fontSize: 9, color: "var(--text3)", width: 32, textAlign: "right" }}>{(value * 100).toFixed(0)}%</span>
    </div>
  );
}

function DomainPanel({ d, title }: { d: DomainDebate; title: string }) {
  const isApprove = d.verdict === "approve";
  const isReject = d.verdict === "reject";
  return (
    <div className="panel" style={{ borderColor: isApprove ? "rgba(0,255,136,0.3)" : isReject ? "rgba(255,51,102,0.3)" : "var(--border2)" }}>
      <div className="panel-header">
        <span style={{ color: isApprove ? "var(--green)" : isReject ? "var(--red)" : "var(--yellow)" }}>◈</span>
        {title} · {verdictBadge(d.verdict)}
        <span className="muted" style={{ marginLeft: "auto" }}>{d.elapsed_ms.toFixed(0)}ms</span>
      </div>
      <div className="panel-body">
        <ConfBar label="Bull" value={d.bull_confidence} color="var(--green)" />
        <ConfBar label="Bear" value={d.bear_confidence} color="var(--red)" />
        <div style={{ margin: "8px 0", fontSize: 10, color: "var(--text2)", fontStyle: "italic" }}>{d.rationale}</div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
          <div>
            <div style={{ fontSize: 9, color: "var(--green)", letterSpacing: 1, marginBottom: 4 }}>BULL EVIDENCE</div>
            {d.bull_evidence.length === 0 ? <div style={{ fontSize: 9, color: "var(--text3)" }}>None</div> :
              d.bull_evidence.map((e, i) => (
                <div key={i} className="evidence-item bull">{e.claim}</div>
              ))}
          </div>
          <div>
            <div style={{ fontSize: 9, color: "var(--red)", letterSpacing: 1, marginBottom: 4 }}>BEAR EVIDENCE</div>
            {d.bear_evidence.length === 0 ? <div style={{ fontSize: 9, color: "var(--text3)" }}>None</div> :
              d.bear_evidence.map((e, i) => (
                <div key={i} className="evidence-item bear">{e.claim}</div>
              ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function DebateView() {
  const [symbol, setSymbol] = useState("RELIANCE");
  const [input, setInput] = useState("RELIANCE");
  const [result, setResult] = useState<MasterDebate | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setLoading(true); setError(""); setResult(null);
    try {
      const r = await jget<MasterDebate>(`/debate3/${symbol}?fundamentals=true`);
      setResult(r);
    } catch (e: any) { setError(e.message); }
    setLoading(false);
  };

  const verdictStyle = (v: string) => {
    if (v.includes("approve")) return "verdict-approve";
    if (v === "reject") return "verdict-reject";
    if (v.includes("wait")) return "verdict-wait";
    return "verdict-more";
  };

  const verdictColor = (v: string) => {
    if (v.includes("approve")) return "var(--green)";
    if (v === "reject") return "var(--red)";
    if (v.includes("wait")) return "var(--yellow)";
    return "var(--purple)";
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 6, gap: 6, overflow: "hidden" }}>
      {/* Controls */}
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexShrink: 0 }}>
        <span style={{ color: "var(--text3)", fontSize: 10, letterSpacing: 1 }}>SYMBOL</span>
        <input value={input} onChange={e => setInput(e.target.value.toUpperCase())}
          onKeyDown={e => { if (e.key === "Enter") { setSymbol(input); setTimeout(run, 50); } }}
          style={{ width: 120 }} />
        <button className="btn btn-accent" onClick={() => { setSymbol(input); setTimeout(run, 50); }} disabled={loading}>
          {loading ? <span className="spinner" /> : "⚔ RUN 3-TIER DEBATE"}
        </button>
        {error && <span style={{ color: "var(--red)", fontSize: 10 }}>{error}</span>}
        <div className="spacer" />
        <div style={{ fontSize: 10, color: "var(--text3)" }}>
          TA Debate → FA Debate → Quant Debate → Master Bull vs Bear → Boss Judge
        </div>
      </div>

      {!result && !loading && (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 12, color: "var(--text3)" }}>
          <div style={{ fontSize: 40 }}>⚔</div>
          <div style={{ fontSize: 12, letterSpacing: 2 }}>ENTER A SYMBOL AND RUN THE 3-TIER DEBATE</div>
          <div style={{ fontSize: 10 }}>Technical · Fundamental · Quantitative → Master Decision</div>
        </div>
      )}

      {loading && (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 16 }}>
          <div style={{ fontSize: 24 }}>⚙</div>
          <div style={{ color: "var(--accent)", letterSpacing: 2, fontSize: 11 }}>RUNNING THREE-TIER DEBATE...</div>
          <div style={{ display: "flex", gap: 20, fontSize: 10, color: "var(--text3)" }}>
            <span>📊 TA Analysis</span><span>→</span>
            <span>📋 Fundamental</span><span>→</span>
            <span>📐 Quantitative</span><span>→</span>
            <span>⚖ Master Judge</span>
          </div>
        </div>
      )}

      {result && (
        <div style={{ flex: 1, overflow: "auto", display: "flex", flexDirection: "column", gap: 8 }} className="fade-in">
          {/* Master verdict */}
          <div className={"verdict-box " + verdictStyle(result.verdict)}>
            <div style={{ fontSize: 10, color: "var(--text3)", letterSpacing: 2, marginBottom: 6 }}>BOSS JUDGE FINAL DECISION · {result.symbol}</div>
            <div className="verdict-label" style={{ color: verdictColor(result.verdict) }}>
              {result.verdict.replace(/_/g, " ").toUpperCase()}
            </div>
            <div style={{ fontSize: 11, color: "var(--text2)", marginTop: 8, maxWidth: 700, margin: "8px auto 0" }}>{result.rationale}</div>
            <div style={{ display: "flex", gap: 16, justifyContent: "center", marginTop: 10, fontSize: 10 }}>
              <span style={{ color: "var(--green)" }}>✓ Approving: {result.approving_domains.join(", ") || "none"}</span>
              <span style={{ color: "var(--red)" }}>✗ Rejecting: {result.rejecting_domains.join(", ") || "none"}</span>
              <span style={{ color: "var(--accent)" }}>Confidence: {(result.confidence * 100).toFixed(0)}%</span>
              <span style={{ color: "var(--text3)" }}>{result.elapsed_ms.toFixed(0)}ms</span>
            </div>
          </div>

          {/* Domain debates */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
            {result.technical && <DomainPanel d={result.technical} title="TECHNICAL ANALYSIS" />}
            {result.fundamental && <DomainPanel d={result.fundamental} title="FUNDAMENTAL ANALYSIS" />}
            {result.quant && <DomainPanel d={result.quant} title="QUANTITATIVE ANALYSIS" />}
          </div>

          {/* Master Bull vs Bear */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            <div className="panel bull-panel">
              <div className="panel-header" style={{ color: "var(--green)" }}>🐂 MASTER BULL THESIS</div>
              <div className="panel-body" style={{ fontSize: 10, color: "var(--text2)", lineHeight: 1.6 }}>
                {result.master_bull_thesis}
              </div>
            </div>
            <div className="panel bear-panel">
              <div className="panel-header" style={{ color: "var(--red)" }}>🐻 MASTER BEAR THESIS</div>
              <div className="panel-body" style={{ fontSize: 10, color: "var(--text2)", lineHeight: 1.6 }}>
                {result.master_bear_thesis}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
