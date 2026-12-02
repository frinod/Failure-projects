import numpy as np
import pandas as pd
import pytest

from engine import exprlang as ex


def _df(n=300, seed=1):
    r = np.random.default_rng(seed)
    c = 100 + np.cumsum(r.normal(0, 1, n))
    return pd.DataFrame({"t": np.arange(n) * 300 + 1_700_000_000, "o": c, "h": c + 1, "l": c - 1, "c": c,
                         "v": r.integers(1000, 5000, n)})


def test_indicator_expression_matches_pandas():
    df = _df()
    out = ex.evaluate("ema(c, 9) - ema(c, 21)", df)
    exp = df.c.ewm(span=9, adjust=False).mean() - df.c.ewm(span=21, adjust=False).mean()
    assert np.allclose(out, exp)


def test_boolean_rule_and_cross_with_scalar():
    df = _df()
    sig = ex.signal_array("crossover(ema(c, 9), ema(c, 21)) and rsi(c, 14) < 70", df)
    assert sig.dtype == bool and 0 < sig.sum() < len(df) / 2
    assert ex.signal_array("crossover(rsi(c, 14), 30)", df).dtype == bool


def test_relvol_highest_and_not():
    df = _df()
    assert ex.signal_array("c > highest(h, 20) and relvol(20) > 1.2", df).sum() >= 0
    a = ex.signal_array("not (c > 100)", df)
    b = ex.signal_array("c <= 100", df)
    assert (a == b).all()


@pytest.mark.parametrize("bad", [
    "__import__('os').system('echo hi')", "c.__class__", "open('x')", "[x for x in c]", "lambda: 1",
    "c[0]", "foo(c)", "ema(c, 9, k=1)", "unknown_name > 1", "ema(c, 99999)", "x" * 500, "ema(c,", "c ** 2",
])
def test_unsafe_or_invalid_rejected(bad):
    with pytest.raises(ex.ExprError):
        ex.evaluate(bad, _df())
