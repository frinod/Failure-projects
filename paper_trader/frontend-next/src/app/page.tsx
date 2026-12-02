"use client";
import { useEffect, useState } from "react";
import { jget } from "@/lib/api";
import { registerNavigator } from "@/lib/selected";
import TradingView from "./TradingView";
import DebateView from "./DebateView";
import LearningView from "./LearningView";
import AgentsView from "./AgentsView";
import UniverseView from "./UniverseView";
import ScannerView from "./ScannerView";

type View = "trading" | "debate" | "learning" | "agents" | "universe" | "scanner";

export default function Home() {
  const [view, setView] = useState<View>("trading");
  const [live, setLive] = useState(false);
  const [market, setMarket] = useState("—");
  const [marketState, setMarketState] = useState("unknown");

  // Let other tabs (Universe/Scanner) switch to Trading via tradeSymbol().
  useEffect(() => {
    registerNavigator((v) => setView(v as View));
  }, []);

  useEffect(() => {
    let on = true;
    const tick = async () => {
      try {
        await jget("/health");
        if (!on) return;
        setLive(true);
        const m = await jget<any>("/market/status");
        setMarketState(m.state || "unknown");
        const next = (m.next_open_ist || "").slice(0, 16).replace("T", " ");
        setMarket(`${(m.state || "").toUpperCase()} · ${next}`);
      } catch { if (on) setLive(false); }
    };
    tick();
    const id = setInterval(tick, 15000);
    return () => { on = false; clearInterval(id); };
  }, []);

  const stateColor = marketState === "open" ? "var(--green)"
    : marketState === "closed" ? "var(--red)"
    : "var(--yellow)";

  return (
    <>
      <header>
        <span className={"dot" + (live ? " on" : "")} />
        <h1>⬡ PAPER TRADER · AI ENGINE</h1>
        <span className="muted" style={{ color: stateColor, fontSize: 10 }}>
          ● {market}
        </span>
        <div className="spacer" />
        <div className="nav-tabs">
          {([
            ["trading", "📈 Trading"],
            ["universe", "🌐 Universe"],
            ["scanner", "🔍 Scanner"],
            ["debate", "⚔ Debate"],
            ["learning", "🧠 Learning"],
            ["agents", "🤖 Agents"],
          ] as [View, string][]).map(([v, label]) => (
            <button key={v} className={view === v ? "active" : ""} onClick={() => setView(v)}>
              {label}
            </button>
          ))}
        </div>
      </header>
      <main>
        {view === "trading" && <TradingView />}
        {view === "universe" && <UniverseView />}
        {view === "scanner" && <ScannerView />}
        {view === "debate" && <DebateView />}
        {view === "learning" && <LearningView />}
        {view === "agents" && <AgentsView />}
      </main>
    </>
  );
}
