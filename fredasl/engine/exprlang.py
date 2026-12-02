"""A small, SAFE expression language for custom indicators and strategy rules.

Examples:
    ema(c, 9) - ema(c, 21)                         (custom indicator line)
    crossover(ema(c, 9), ema(c, 21)) and rsi(c, 14) < 70      (entry rule)
    c > highest(h, 20) and relvol(20) > 1.5

Only a whitelisted set of names and functions is allowed. No attribute access,
subscripts, imports, lambdas or comprehensions: user text is parsed with `ast`
and evaluated node by node, never passed to eval().
"""
import ast
import operator

import numpy as np
import pandas as pd

from . import indicators as ind

MAX_LEN, MAX_NODES, MAX_WINDOW = 400, 120, 2000


class ExprError(ValueError):
    pass


def _win(n):
    n = int(n)
    if not 1 <= n <= MAX_WINDOW:
        raise ExprError(f"window must be between 1 and {MAX_WINDOW}")
    return n


def _fn_table(df: pd.DataFrame):
    c, v = df["c"], df["v"]
    return {
        "sma": lambda x, n: x.rolling(_win(n)).mean(),
        "ema": lambda x, n: x.ewm(span=_win(n), adjust=False).mean(),
        "rsi": lambda x, n=14: ind.rsi(x, _win(n)),
        "atr": lambda n=14: ind.atr(df, _win(n)),
        "adx": lambda n=14: ind.adx(df, _win(n)),
        "highest": lambda x, n: x.rolling(_win(n)).max(),
        "lowest": lambda x, n: x.rolling(_win(n)).min(),
        "stdev": lambda x, n: x.rolling(_win(n)).std(ddof=0),
        "shift": lambda x, n=1: x.shift(_win(n)),
        "roc": lambda x, n=1: x.pct_change(_win(n)) * 100,
        "crossover": lambda a, b: (_s(a, df) > b) & (_s(a, df).shift() <= _s(b, df).shift()),
        "crossunder": lambda a, b: (_s(a, df) < b) & (_s(a, df).shift() >= _s(b, df).shift()),
        "vwap": lambda: ind.vwap(df),
        "obv": lambda: ind.obv(df),
        "relvol": lambda n=20: v / v.rolling(_win(n)).mean(),
        "abs": lambda x: abs(x),
        "max": lambda a, b: pd.concat([_s(a, df), _s(b, df)], axis=1).max(axis=1),
        "min": lambda a, b: pd.concat([_s(a, df), _s(b, df)], axis=1).min(axis=1),
        "sqrt": lambda x: np.sqrt(x),
        "log": lambda x: np.log(x),
        "where": lambda cond, a, b: pd.Series(np.where(_b(cond), _v(a), _v(b)), index=df.index),
    }


def _s(x, df=None):
    return x if isinstance(x, pd.Series) else pd.Series(float(x), index=df.index)


def _b(x):
    return x.fillna(False).astype(bool).values if isinstance(x, pd.Series) else bool(x)


def _v(x):
    return x.values if isinstance(x, pd.Series) else x


_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod}
_CMP = {ast.Lt: operator.lt, ast.Gt: operator.gt, ast.LtE: operator.le, ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}


def evaluate(expr: str, df: pd.DataFrame) -> pd.Series:
    """Evaluate `expr` over the bars in `df` (columns o,h,l,c,v). Returns a Series."""
    if not isinstance(expr, str) or not expr.strip():
        raise ExprError("empty expression")
    if len(expr) > MAX_LEN:
        raise ExprError("expression too long")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise ExprError(f"syntax error: {e.msg}")
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise ExprError("expression too complex")
    names = {"o": df["o"], "h": df["h"], "l": df["l"], "c": df["c"], "v": df["v"],
             "hl2": (df["h"] + df["l"]) / 2, "hlc3": (df["h"] + df["l"] + df["c"]) / 3}
    fns = _fn_table(df)

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Num):  # Python 3.7 compatibility
            return float(n.n)
        if isinstance(n, ast.Name):
            if n.id in names:
                return names[n.id]
            raise ExprError(f"unknown name '{n.id}'")
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            x = ev(n.operand)
            if isinstance(n.op, ast.USub):
                return -x
            if isinstance(n.op, ast.UAdd):
                return x
            if isinstance(n.op, ast.Not):
                return ~_s(x, df).fillna(False).astype(bool)
        if isinstance(n, ast.BoolOp):
            vals = [_s(ev(x), df).fillna(False).astype(bool) for x in n.values]
            out = vals[0]
            for x in vals[1:]:
                out = (out & x) if isinstance(n.op, ast.And) else (out | x)
            return out
        if isinstance(n, ast.Compare):
            left, out = ev(n.left), None
            for op, comp in zip(n.ops, n.comparators):
                if type(op) not in _CMP:
                    raise ExprError("unsupported comparison")
                right = ev(comp)
                r = _CMP[type(op)](left, right)
                out = r if out is None else (out & r)
                left = right
            return out
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or n.func.id not in fns or n.keywords:
                raise ExprError("unknown function or keyword arguments not allowed")
            try:
                return fns[n.func.id](*[ev(a) for a in n.args])
            except TypeError as e:
                raise ExprError(f"bad arguments for {n.func.id}(): {e}")
        raise ExprError(f"'{type(n).__name__}' is not allowed in expressions")

    out = ev(tree)
    if not isinstance(out, pd.Series):
        out = pd.Series(out, index=df.index)
    return out


def indicator_values(expr: str, df: pd.DataFrame) -> list:
    s = evaluate(expr, df).astype(float)
    return [None if not np.isfinite(x) else round(float(x), 4) for x in s]


def signal_array(expr: str, df: pd.DataFrame) -> np.ndarray:
    return evaluate(expr, df).fillna(False).astype(bool).values
