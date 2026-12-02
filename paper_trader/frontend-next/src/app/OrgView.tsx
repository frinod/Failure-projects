"use client";
import { useEffect, useState } from "react";
import { jget, jpost, AgentStatus } from "@/lib/api";

export default function OrgView() {
  const [a, setA] = useState<AgentStatus | null>(null);
  const [hireBot, setHireBot] = useState("CandleBot");
  const [hireMsg, setHireMsg] = useState("");

  useEffect(() => {
    let on = true;
    const tick = async () => { try { if (on) setA(await jget<AgentStatus>("/agents/status")); } catch {} };
    tick();
    const id = setInterval(tick, 2000);
    return () => { on = false; clearInterval(id); };
  }, []);

  async function hire() {
    try {
      const r = await jpost("/agents/hire", { bot: hireBot });
      setHireMsg(r.ok ? `${r.bot} → ${r.instances} instances. ${r.note}` : r.error);
    } catch { setHireMsg("hire error"); }
  }

  return (
    <section>
      <div className="row" style={{ alignItems: "center", marginBottom: 12 }}>
        <div>
          <b>Virtual Headquarters</b> — live agent workforce
          <div className="muted">
            Mode: {a?.controller_mode ?? "—"} · total instances: {a?.total_instances ?? "—"}
            {a?.worker_pool ? ` · scan pool: ${a.worker_pool.pool_size} workers` : ""}
          </div>
        </div>
        <div className="spacer" />
        <div className="hire">
          <select value={hireBot} onChange={e => setHireBot(e.target.value)}>
            {["CandleBot", "ChartBot", "QuantBot", "NewsBot", "BullBot", "BearBot"].map(b =>
              <option key={b}>{b}</option>)}
          </select>
          <button className="act" onClick={hire}>+ Hire Agent</button>
        </div>
      </div>
      <div className="flow">Data flow:{" "}
        <b>ChartBot·CandleBot·QuantBot·NewsBot</b> → <b>BullBot / BearBot</b> → <b>JudgeBot</b>
      </div>
      {a && Object.entries(a.departments).map(([dept, bots]) => (
        <div className="dept" key={dept}>
          <h4>{dept}</h4>
          <div className="bots">
            {bots.map(b => {
              const active = b.status !== "idle";
              const cls = "bot" + (active ? " active" : "") + (b.bottleneck ? " bottleneck" : "");
              return (
                <div className={cls} key={b.name}>
                  <div className="inst">×{b.instances}</div>
                  <div className="name">{b.name}</div>
                  <div className="role">{b.role}</div>
                  <span className={"badge b-" + b.status}>{b.status}</span>
                  {b.bottleneck && <span className="badge" style={{
                    background: "rgba(251,189,35,.2)", color: "var(--amber)", marginLeft: 4
                  }}>bottleneck</span>}
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <div className="muted">{hireMsg}</div>
      <p className="note">Statuses reflect real pipeline activity. Hiring a scan bot
        (ChartBot/CandleBot/QuantBot/NewsBot) adds a real worker to the concurrency
        pool used by the universe scan.</p>
    </section>
  );
}
