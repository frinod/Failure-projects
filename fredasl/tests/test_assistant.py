"""Jarvis, driven through the real Anthropic SDK against a scripted local transport. No network and no API key."""
import json

import anthropic
import httpx2 as httpx

from fredasl import assistant as J
from fredasl.service import Service
from fredasl.universe import load_universe


def reply(*content, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": J.MODEL, "content": list(content), "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}


def text(t):
    return {"type": "text", "text": t}


def call(name, args=None, cid="tu_1"):
    return {"type": "tool_use", "id": cid, "name": name, "input": args or {}}


class FakeSvc:
    def __init__(self):
        self.calls = []

    def state(self):
        return dict(date="2026-11-09", time="10:00", session="OPEN", running=True, market_clock={"state": "CLOSED"}, platform="paper", strategy="vote@v1", ai_ready=True, halted=False, halt_reason="")

    def portfolio(self):
        return dict(budget=3000, plan={}, account_balance=50012.5, invested=0, cash=3000, today_pnl=12.5, equity=3012.5, total_pnl=12.5, positions=[], summary={}, total_trades=1, trades=[])

    def control(self, action, n=1, interval=None):
        self.calls.append(("control", action))
        return dict(running=False, date="d", time="t")

    def set_budget(self, amount):
        self.calls.append(("budget", amount))
        if amount > 50000:
            raise ValueError("budget cannot be more than the paper account balance")
        return {"applied": True}


def make(script, svc=None):
    seen = []

    def handler(request):
        seen.append({"body": json.loads(request.content), "beta": request.headers.get("anthropic-beta")})
        return httpx.Response(200, json=script.pop(0))
    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    return J.Assistant(svc or FakeSvc(), client=client), seen


def test_plain_answer_and_request_shape():
    a, seen = make([reply(text("Hello"))])
    assert a.chat("hi") == {"reply": "Hello", "ui": [], "error": False}
    body = seen[0]["body"]
    assert body["model"] == "claude-opus-5-5" and body["output_config"] == {"effort": "medium"} and body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in seen[0]["beta"]
    assert {"web_search", "web_fetch"} <= {t["name"] for t in body["tools"]}


def test_answers_from_live_app_data_through_a_tool():
    a, seen = make([reply(call("get_app_status"), stop="tool_use"), reply(text("Today's profit is 12.50."))])
    assert a.chat("how am I doing")["reply"] == "Today's profit is 12.50."
    result = seen[1]["body"]["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "tu_1" and json.loads(result["content"])["todays_profit"] == 12.5


def test_command_runs_and_opens_tab():
    svc = FakeSvc()
    a, _ = make([reply(call("control_market", {"action": "pause"}), call("open_tab", {"tab": "reports"}, "tu_2"), stop="tool_use"), reply(text("Paused."))], svc)
    r = a.chat("pause and show reports")
    assert svc.calls == [("control", "pause")] and r["ui"] == [{"open_tab": "reports"}]


def test_bad_command_is_reported_to_the_model_not_crashed():
    a, seen = make([reply(call("set_budget", {"amount": 60000}), stop="tool_use"), reply(text("Too high."))])
    assert a.chat("set budget 60000")["reply"] == "Too high."
    assert seen[1]["body"]["messages"][-1]["content"][0]["is_error"] is True


def test_web_content_cannot_trigger_a_change_in_the_same_turn():
    svc = FakeSvc()
    search = {"type": "server_tool_use", "id": "srv_1", "name": "web_search", "input": {"query": "x"}}
    a, seen = make([reply(search, call("set_budget", {"amount": 500}), stop="tool_use"), reply(text("I need you to ask directly."))], svc)
    a.chat("research this")
    assert svc.calls == [] and "Blocked" in seen[1]["body"]["messages"][-1]["content"][0]["content"]


def test_new_block_types_are_replayed_unchanged_within_a_turn():
    block = {"type": "web_search_tool_result", "tool_use_id": "srv_1", "content": [{"type": "web_search_result", "url": "https://x.test", "title": "x", "encrypted_content": "e", "page_age": None}]}
    a, seen = make([reply(block, stop="pause_turn"), reply(text("Done"))])
    a.chat("search")
    assert seen[1]["body"]["messages"][1]["content"] == [block]


def test_no_tool_exists_for_real_trading_or_the_broker_login():
    names = " ".join(t["name"] for t in J.TOOLS).lower().replace("get_order_block", "")
    for word in ("order", "connect", "platform", "login", "unlock"):
        assert word not in names


def test_history_keeps_only_text_and_is_trimmed():
    a, seen = make([reply(call("get_portfolio"), stop="tool_use"), reply(text("One")), reply(text("Two"))])
    a.chat("first")
    a.chat("second")
    assert seen[2]["body"]["messages"] == [{"role": "user", "content": "first"}, {"role": "assistant", "content": "One"}, {"role": "user", "content": "second"}]
    a.history = [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}] * 50
    a._finish("q", "a", [])
    assert len(a.history) == 2 * J.KEEP_EXCHANGES and a.history[0]["role"] == "user"


def test_refusal_and_empty_key_are_handled(monkeypatch, tmp_path):
    a, _ = make([reply(stop="refusal")])
    assert "can't help" in a.chat("x")["reply"]
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(J, "KEY_FILE", str(tmp_path / "none.env"))
    assert J.read_key(str(tmp_path / "none.env")) == ""


def test_key_is_read_from_the_owners_file(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    f = tmp_path / "assistant.env"
    f.write_text('# note\nANTHROPIC_API_KEY="abc"\n')
    assert J.read_key(str(f)) == "abc"


def test_api_errors_do_not_expose_request_details():
    def handler(request):
        return httpx.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
    a = J.Assistant(FakeSvc(), client=anthropic.Anthropic(api_key="secret-key", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler))))
    r = a.chat("hi")
    assert r["error"] and "rejected" in r["reply"] and "secret-key" not in r["reply"]


def test_updates_are_posted_for_trades_and_stream_by_id():
    a, _ = make([])
    a.on_trade({"symbol": "SBIN", "side": "LONG", "net_pnl": -5.0, "exit_reason": "STOP_LOSS"})
    a.on_day({"day": "2026-11-09", "day_pnl": 0, "equity": 3000})
    a.on_day({"day": "2026-11-10", "day_pnl": 7.5, "equity": 3007.5})
    v = a.view(0)["updates"]
    assert len(v) == 2 and "loss of Rs 5.00" in v[0]["text"] and v[0]["speak"] and "+7.50" in v[1]["text"]
    assert [u["id"] for u in a.view(1)["updates"]] == [2]


def test_service_wires_jarvis_into_trading_and_ticks():
    svc = Service(seed=4, autoplay=False, universe=load_universe(), dataset_symbols=12)
    assert svc.jarvis.on_trade in svc.trader.trade_listeners
    svc.tick()
    svc.trader.broker.halted, svc.trader.broker.halt_reason = True, "test halt"
    svc.jarvis.watch()
    assert any("halted" in u["text"] for u in svc.jarvis.view()["updates"])
