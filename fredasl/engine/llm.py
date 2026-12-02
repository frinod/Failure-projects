"""Optional LLM narrator.

The decision pipeline is deterministic and does not need a language model. A
narrator can turn a finished debate into a short plain-English briefing. It is
given the numbers and decisions AFTER they are final and can never change them.

ClaudeNarrator needs `pip install anthropic` and ANTHROPIC_API_KEY. It is NOT
exercised by the test-suite (no network / key in the build environment), so
treat it as untested until you run it once yourself.
"""
from __future__ import annotations
import os


class Narrator:
    def narrate(self, analysis: dict) -> str:        # pragma: no cover - interface
        raise NotImplementedError


def _digest(a: dict) -> str:
    c = a["candidate"]
    lines = [f"Symbol {a['symbol']}; candidate {c['side']} entry {c['entry']} stop {c['stop']} target {c['target']} (R:R {c['rr']}).",
             f"Final decision: {a['decision']}."]
    for k, rec in a["engines"].items():
        v = rec["verdict"]
        lines.append(f"{k} engine: {'ABSTAINED' if rec.get('abstain') else v['decision']} (bull {v['bull_strength']}, bear {v['bear_strength']}). "
                     + " ".join(v["rationale"][:2]))
    last = a["master"]["rounds"][-1]
    lines.append("Master bull points: " + "; ".join(c["text"] for c in last["bull"]["claims"] if c["status"] == "verified")[:600])
    lines.append("Master bear points: " + "; ".join(c["text"] for c in last["bear"]["claims"] if c["status"] == "verified")[:600])
    lines.append("Gates: " + "; ".join(f"{g['name']}={'ok' if g['ok'] else 'FAIL'}" for g in a["master"]["verdict"]["gates"]))
    return "\n".join(lines)


class ClaudeNarrator(Narrator):
    def __init__(self, model: str | None = None, api_key: str | None = None):
        import anthropic          # imported lazily so the project runs without it
        self.client = anthropic.Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"])
        self.model = model or os.environ.get("NARRATOR_MODEL", "claude-sonnet-5-5")

    def narrate(self, analysis: dict) -> str:
        msg = self.client.messages.create(
            model=self.model, max_tokens=350,
            system=("You write a 4-sentence briefing of a paper-trading committee decision for the trader. Use ONLY the facts given. "
                    "Do not add numbers, do not change or second-guess the decision, and say plainly if evidence was thin. "
                    "This is a paper-trading simulation, not financial advice."),
            messages=[{"role": "user", "content": _digest(analysis)}])
        return "".join(b.text for b in msg.content if getattr(b, "text", None)).strip()


def default_narrator():
    """ClaudeNarrator when the SDK and a key are available, otherwise None (template summaries only)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        return ClaudeNarrator()
    except Exception:
        return None
