"""
Tests that the self-learning loop is closed: params the Time Machine persists
are actually read back by the live strategy.
"""
import pytest

from app.backtest.strategies import TASignalStrategy
from app.market.optimizer import OptimizedParams


def test_strategy_reads_optimized_params(tmp_path, monkeypatch):
    import app.market.optimizer as opt
    monkeypatch.setattr(opt, "_PARAMS_PATH", tmp_path / "p.json")
    # Persist a distinctive config.
    opt.save_params(OptimizedParams(min_score=0.42, atr_stop=2.0,
                                    atr_target=4.0, note="learned"))
    strat = TASignalStrategy.from_optimized()
    assert strat.min_score == 0.42
    assert strat.atr_stop_mult == 2.0
    assert strat.atr_target_mult == 4.0


def test_strategy_falls_back_to_defaults_when_no_optimization(tmp_path, monkeypatch):
    import app.market.optimizer as opt
    monkeypatch.setattr(opt, "_PARAMS_PATH", tmp_path / "missing.json")
    strat = TASignalStrategy.from_optimized()
    # Defaults from OptimizedParams dataclass.
    assert strat.min_score == 0.25
    assert strat.atr_stop_mult == 1.5
    assert strat.atr_target_mult == 2.25
