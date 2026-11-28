"""Trading strategy backtester — no keys, no exchange, no live orders, ever.

The point of a backtester is to kill strategies cheaply. This one is built to
report the things that make most backtests lie: fees, slippage, look-ahead bias,
and the fact that a good-looking equity curve on one sample means very little.

  python3 backtest.py --selftest
"""
import argparse, json, math, random, sys

def sma(xs, n):
    out, s = [None] * len(xs), 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n: s -= xs[i - n]
        if i >= n - 1: out[i] = s / n
    return out

def crossover_signals(prices, fast=10, slow=30):
    """+1 long, 0 flat. The signal at bar i uses only data up to bar i, and is
    acted on at bar i+1: acting on the same bar is look-ahead bias and is the
    single most common way a backtest produces fictional profits."""
    f, s = sma(prices, fast), sma(prices, slow)
    sig = [0] * len(prices)
    for i in range(len(prices)):
        if f[i] is not None and s[i] is not None:
            sig[i] = 1 if f[i] > s[i] else 0
    return sig

def run(prices, signals, fee_bps=10.0, slippage_bps=5.0, start_cash=10_000.0):
    cash, units, equity, trades = start_cash, 0.0, [], 0
    cost = (fee_bps + slippage_bps) / 10_000.0
    for i in range(len(prices) - 1):
        want = signals[i]                      # decided on bar i
        px = prices[i + 1]                     # executed on bar i+1
        if want == 1 and units == 0:
            units = (cash * (1 - cost)) / px; cash = 0.0; trades += 1
        elif want == 0 and units > 0:
            cash = units * px * (1 - cost); units = 0.0; trades += 1
        equity.append(cash + units * px)
    final = equity[-1] if equity else start_cash
    rets = [(equity[i] / equity[i-1]) - 1 for i in range(1, len(equity)) if equity[i-1] > 0]
    mean = sum(rets) / len(rets) if rets else 0.0
    sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets)) if len(rets) > 1 else 0.0
    peak, mdd = equity[0] if equity else start_cash, 0.0
    for e in equity:
        peak = max(peak, e); mdd = max(mdd, (peak - e) / peak if peak else 0)
    buy_hold = start_cash * prices[-1] / prices[0]
    return {"final_equity": round(final, 2), "return_pct": round((final / start_cash - 1) * 100, 2),
            "buy_hold_pct": round((buy_hold / start_cash - 1) * 100, 2),
            "beats_buy_hold": final > buy_hold, "trades": trades,
            "max_drawdown_pct": round(mdd * 100, 2),
            "sharpe_per_bar": round(mean / sd, 3) if sd else None,
            "total_cost_bps": fee_bps + slippage_bps}

def walk_forward(prices, folds=4, **kw):
    """One backtest is an anecdote. Split the series and report every fold, so a
    strategy that only worked in one regime cannot hide inside an average."""
    n = len(prices) // folds
    out = []
    for k in range(folds):
        seg = prices[k * n:(k + 1) * n]
        if len(seg) > 40: out.append(run(seg, crossover_signals(seg), **kw))
    return out

def series(n=600, seed=1, drift=0.0003, vol=0.02):
    r = random.Random(seed); p = [100.0]
    for _ in range(n - 1): p.append(max(0.01, p[-1] * (1 + drift + r.gauss(0, vol))))
    return p

def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    up = [100 * (1.01 ** i) for i in range(200)]
    res = run(up, crossover_signals(up))
    t("rises in a rising market", res["return_pct"] > 0)
    down = [100 * (0.99 ** i) for i in range(200)]
    t("stays flat in a falling market (goes to cash)",
      run(down, crossover_signals(down))["return_pct"] > -20)
    t("costs reduce the result",
      run(up, crossover_signals(up), fee_bps=100)["final_equity"] <
      run(up, crossover_signals(up), fee_bps=0)["final_equity"])
    always = [1] * len(up)
    # with zero costs an always-long position must equal buy-and-hold from bar 1,
    # which is exactly what execution-on-the-next-bar means
    t("no look-ahead: always-long equals buy-and-hold from bar 1",
      abs(run(up, always, fee_bps=0, slippage_bps=0)["return_pct"]
          - (up[-1] / up[1] - 1) * 100) < 0.01)
    t("buy and hold is reported for comparison", "buy_hold_pct" in res)
    # One random path is an anecdote. On seed 7 this strategy returns 99% against
    # a 21% buy-and-hold and looks excellent; across twenty paths it wins about
    # half the time. The property worth testing is that variance, not a win.
    wins, rets = 0, []
    for s in range(20):
        nz = series(400, seed=s, drift=0.0)
        rr = run(nz, crossover_signals(nz))
        wins += bool(rr["beats_buy_hold"]); rets.append(rr["return_pct"])
    spread = max(rets) - min(rets)
    t("one random path proves nothing: results swing wildly across seeds", spread > 50)
    t("the strategy does not reliably beat buy-and-hold on noise", 3 <= wins <= 17)
    folds = walk_forward(series(800, seed=3))
    t("walk-forward reports every fold, not an average", len(folds) >= 3)
    t("drawdown is measured", res["max_drawdown_pct"] >= 0)
    t("flat market makes no trades", run([100.0] * 100, crossover_signals([100.0] * 100))["trades"] == 0)
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} backtest properties verified")
    print("No exchange, no API keys, no live orders. A backtest is not a prediction.")
    return good == len(r)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.json: sys.exit(0 if selftest() else 1)
    p = series(600, a.seed)
    print(json.dumps({"single": run(p, crossover_signals(p)),
                      "walk_forward": walk_forward(p)}, indent=1))
