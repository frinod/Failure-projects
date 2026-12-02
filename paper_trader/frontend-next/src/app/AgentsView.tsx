"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { jget, jpost, AgentStatus } from "@/lib/api";

// Map the backend's 7 named bots into the spec's 4 "departments".
const DEPARTMENTS: { title: string; bots: string[] }[] = [
  { title: "Data Layer", bots: ["NewsBot"] },
  { title: "Analytics", bots: ["ChartBot", "CandleBot", "QuantBot"] },
  { title: "Debate Room", bots: ["BullBot", "BearBot"] },
  { title: "Executive Suite", bots: ["JudgeBot"] },
];

const AVATAR: Record<string, string> = {
  ChartBot: "📈", CandleBot: "🕯", QuantBot: "∑", NewsBot: "📰",
  BullBot: "🐂", BearBot: "🐻", JudgeBot: "⚖",
};

type Bot = AgentStatus["bots"][number];

function botStatusClass(s: string) {
  return s === "idle" ? "" : "working st-" + s;
}

function BotCard({ bot, spawn }: { bot: Bot; spawn: boolean }) {
  return (
    <div className={`hq-bot ${botStatusClass(bot.status)} ${bot.bottleneck ? "bottleneck" : ""} ${spawn ? "spawn" : ""}`}>
      <div className="avatar">{AVATAR[bot.name] || "🤖"}</div>
      <div className="bname">{bot.name}</div>
      <div className="brole">{bot.role}</div>
      <div className="bmeta">
        <span className={"status-chip"} style={{
          color: bot.status === "idle" ? "var(--text3)"
            : bot.status === "analyzing" ? "var(--accent)"
            : bot.status === "debating" ? "var(--yellow)" : "var(--purple)",
        }}>● {bot.status}</span>
        <span className="inst">×{bot.instances}</span>
      </div>
      {bot.bottleneck && (
        <div style={{ position: "absolute", top: 6, right: 8, fontSize: 8, color: "var(--yellow)" }}>⚠</div>
      )}
    </div>
  );
}

export default function AgentsView() {
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [hireBot, setHireBot] = useState("CandleBot");
  const [spawned, setSpawned] = useState<string | null>(null);
  const [market, setMarket] = useState<any>(null);
  const [ctrl, setCtrl] = useState<any>(null);
  const [ticker, setTicker] = useState<{ t: string; msg: string }[]>([]);
  const prevStatus = useRef<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const [s, m, c] = await Promise.all([
        jget<AgentStatus>("/agents/status"),
        jget<any>("/market/status").catch(() => null),
        jget<any>("/market/controller").catch(() => null),
      ]);
      setStatus(s); setMarket(m); setCtrl(c);
      // Build ticker events from status transitions (real activity).
      const now = new Date().toLocaleTimeString();
      const evs: { t: string; msg: string }[] = [];
      for (const b of s.bots) {
        const prev = prevStatus.current[b.name];
        if (prev !== b.status && b.status !== "idle") {
          evs.push({ t: now, msg: `${b.name} started ${b.status}` });
        }
        if (prev && prev !== "idle" && b.status === "idle") {
          evs.push({ t: now, msg: `${b.name} finished ${prev}` });
        }
        prevStatus.current[b.name] = b.status;
      }
      if (evs.length) setTicker(t => [...evs, ...t].slice(0, 40));
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { load(); const id = setInterval(load, 1500); return () => clearInterval(id); }, [load]);

  const byName: Record<string, Bot> = {};
  (status?.bots || []).forEach(b => { byName[b.name] = b; });
  const working = (names: string[]) => names.some(n => byName[n] && byName[n].status !== "idle");
  const fetchActive = working(["ChartBot", "CandleBot", "QuantBot", "NewsBot"]);
  const debateActive = working(["BullBot", "BearBot"]);
  const judgeActive = working(["JudgeBot"]);

  const hire = async () => {
    try {
      await jpost<any>("/agents/hire", { bot: hireBot });
      setSpawned(hireBot); setTimeout(() => setSpawned(null), 600);
      setTicker(t => [{ t: new Date().toLocaleTimeString(), msg: `Hired a ${hireBot}` }, ...t].slice(0, 40));
      load();
    } catch { /* ignore */ }
  };

  const modeColor = (m: string) => m === "live" || m === "live_scan" ? "var(--green)"
    : m === "time_machine" ? "var(--purple)" : "var(--yellow)";

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 8, gap: 8, overflow: "hidden" }}>
      {/* status bar */}
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexShrink: 0, flexWrap: "wrap" }}>
        {market && (
          <div className="card" style={{ display: "flex", gap: 10, alignItems: "center", padding: "6px 12px" }}>
            <span className="muted">MARKET</span>
            <span style={{ color: market.state === "open" ? "var(--green)" : "var(--red)", fontWeight: 700 }}>● {(market.state || "").toUpperCase()}</span>
          </div>
        )}
        {ctrl && (
          <div className="card" style={{ display: "flex", gap: 10, alignItems: "center", padding: "6px 12px" }}>
            <span className="muted">CONTROLLER</span>
            <span style={{ color: modeColor(ctrl.mode), fontWeight: 700 }}>{(ctrl.mode || "").replace(/_/g, " ").toUpperCase()}</span>
          </div>
        )}
        {status?.worker_pool && (
          <div className="card" style={{ display: "flex", gap: 10, alignItems: "center", padding: "6px 12px" }}>
            <span className="muted">WORKER POOL</span>
            <span style={{ color: "var(--accent)", fontWeight: 700 }}>{status.worker_pool.pool_size}</span>
            <span className="muted">· {status.worker_pool.active} active</span>
          </div>
        )}
        <div className="spacer" />
        <select value={hireBot} onChange={e => setHireBot(e.target.value)}>
          {["ChartBot", "CandleBot", "QuantBot", "NewsBot", "BullBot", "BearBot"].map(b => <option key={b}>{b}</option>)}
        </select>
        <button className="btn btn-accent" onClick={hire}>+ HIRE AGENT</button>
      </div>

      <div style={{ flex: 1, overflow: "auto", display: "flex", gap: 10 }}>
        {/* org chart with data-flow overlay */}
        <div className="hq-wrap" style={{ flex: 1, position: "relative" }}>
          {/* SVG flow layer (drawn behind cards) */}
          <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none", zIndex: 0 }}
               preserveAspectRatio="none">
            <defs />
            {/* vertical pipeline markers between department bands */}
            <line x1="50%" y1="14%" x2="50%" y2="34%" className={"flow-line" + (fetchActive ? " active" : "")} />
            <line x1="50%" y1="40%" x2="50%" y2="62%" className={"flow-line" + (debateActive ? " active" : "")} />
            <line x1="50%" y1="68%" x2="50%" y2="88%" className={"flow-line" + (judgeActive ? " active" : "")} />
          </svg>

          <div style={{ position: "relative", zIndex: 1 }}>
            {DEPARTMENTS.map(dept => {
              const bots = dept.bots.map(n => byName[n]).filter(Boolean) as Bot[];
              if (!bots.length) return null;
              const active = dept.bots.some(n => byName[n] && byName[n].status !== "idle");
              return (
                <div key={dept.title} className="hq-dept">
                  <div className="hq-dept-title">
                    {dept.title}
                    {active && <span style={{ color: "var(--accent)", fontSize: 9 }}>▸ processing…</span>}
                  </div>
                  <div className="hq-bots">
                    {bots.map(b => <BotCard key={b.name} bot={b} spawn={spawned === b.name} />)}
                  </div>
                  {/* flow arrow to next dept */}
                  {dept.title !== "Executive Suite" && (
                    <div style={{ textAlign: "center", marginTop: 8, color: active ? "var(--accent)" : "var(--text3)",
                                  fontSize: 14, animation: active ? "pulse 1s infinite" : "none" }}>▼</div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* right: live activity ticker */}
        <div style={{ width: 280, flexShrink: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          <div className="panel">
            <div className="panel-header"><span className="accent">◈</span> LIVE ACTIVITY</div>
            <div className="panel-body" style={{ padding: 0 }}>
              <div className="hq-ticker" style={{ height: 300, border: "none" }}>
                {ticker.length === 0
                  ? <div className="muted" style={{ padding: 6 }}>Agents idle. Trigger an analysis or debate from the Trading tab to see them work.</div>
                  : ticker.map((e, i) => (
                    <div key={i} className="ev"><span className="t">{e.t}</span>{e.msg}</div>
                  ))}
              </div>
            </div>
          </div>
          <div className="panel">
            <div className="panel-header"><span className="accent">◈</span> PIPELINE</div>
            <div className="panel-body" style={{ fontSize: 10, lineHeight: 1.8 }}>
              <div><span style={{ color: fetchActive ? "var(--accent)" : "var(--text3)" }}>●</span> Data/Analytics fetch</div>
              <div><span style={{ color: debateActive ? "var(--yellow)" : "var(--text3)" }}>●</span> Bull vs Bear debate</div>
              <div><span style={{ color: judgeActive ? "var(--purple)" : "var(--text3)" }}>●</span> Judge adjudication</div>
              <div className="muted" style={{ marginTop: 8 }}>
                Statuses reflect real pipeline activity from /agents/status. Hiring a
                scan bot grows the real worker pool.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
