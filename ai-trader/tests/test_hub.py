import json
from engine.hub import Hub
from engine.market import SimFeed
from engine.paper import PaperBroker


def mk(tmp_path):
    feed = SimFeed(seed=3, history=3000)
    br = PaperBroker(capital=1_000_000, slippage_bps=5, persist=False)
    for sym, bars in feed.bars.items():
        b = bars[-1]
        br.on_bar(sym, b["o"], b["h"], b["l"], b["c"], b["t"])
    return feed, br, Hub(feed, br, str(tmp_path), research_days=60)


def test_frame_has_sessions(tmp_path):
    feed, br, hub = mk(tmp_path)
    df = hub.frame("TCS")
    assert len(df) >= 260 and (df.groupby("day").size().iloc[1:-1] == 75).all()


def test_analyze_and_payloads_are_json_safe(tmp_path):
    feed, br, hub = mk(tmp_path)
    for s in hub.tradable()[:4]:
        a = hub.analyze(s)
        assert a["decision"]
    json.dumps(hub.agents_payload(), default=str, allow_nan=False)
    json.dumps(hub.learning_payload(), default=str, allow_nan=False)
    assert len(hub.agents_payload()["board"]) == 12


def test_scan_does_not_trade_unless_auto(tmp_path):
    feed, br, hub = mk(tmp_path)
    for _ in range(40):
        for sym, b in feed.step().items():
            br.on_bar(sym, b["o"], b["h"], b["l"], b["c"], b["t"])
        hub.scan()
    assert not br.positions and not br.trades and hub.last
    assert hub.auto is False


def test_auto_trade_end_to_end_records_learning(tmp_path):
    feed, br, hub = mk(tmp_path)
    hub.set_auto(True)
    for _ in range(600):
        for sym, b in feed.step().items():
            br.on_bar(sym, b["o"], b["h"], b["l"], b["c"], b["t"])
        hub.scan()
    # whatever the committee decided, the bookkeeping must be consistent
    decisions = hub.journal.q("SELECT COUNT(*) FROM decisions")[0][0]
    assert decisions >= 1
    for t in br.trades:
        assert t["meta"]["analysis_id"] and t["meta"]["strategy_version"].endswith("@v1")
    losers = [t for t in br.trades if t["net_pnl"] <= 0]
    assert len(hub.journal.failures("live")) == len(losers)


def test_flow_payload(tmp_path):
    feed, br, hub = mk(tmp_path)
    d = hub.flow_payload()
    json.dumps(d, allow_nan=False)
    assert len(d["rows"]) == len(hub.tradable()) and all(-1 <= r["score"] <= 1 for r in d["rows"])
    assert d["rows"] == sorted(d["rows"], key=lambda r: -r["score"])
