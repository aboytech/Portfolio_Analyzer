"""
example_data.py - EXAMPLE numbers for the RiskWisely UI.

The page (app.py) only calls get_results(...). Right now it returns SIMULATED data so
we can build and test the website. The integration teammate replaces the inside of
get_results with the real calculations, keeping the SAME output (the dictionary below),
and the page will then show real data without any other change.

Output of get_results: a dictionary with
    "stats"      : DataFrame, one row per ticker, columns
                   "Annual return", "Typical yearly swing", "Worst fall", "Risk level"
    "growth"     : DataFrame, value of 100 invested in each ticker, one column per ticker (monthly)
    "weights"    : dict {ticker: share of the money, ..., "Cash": share}   (sums to 1)
    "summary"    : dict with "Expected return", "Typical yearly swing", "Sharpe ratio", "Bad year"
    "projection" : DataFrame by month with columns "Pessimistic", "Low", "Likely", "High",
                   "Optimistic", "Money you put in"
    "goal_chance": float between 0 and 1
    "loss_chance": float between 0 and 1 (ending below the money put in)
"""

import numpy as np
import pandas as pd

RISK_FREE = 0.03                     # 3% a year, used for the Sharpe ratio and the cash part

# Rough (annual return, annual volatility) used ONLY to simulate example data
EXAMPLE_PARAMS = {
    "AAPL": (0.20, 0.28), "MSFT": (0.18, 0.25), "NVDA": (0.35, 0.50), "TSLA": (0.25, 0.60),
    "KO": (0.07, 0.15), "JNJ": (0.07, 0.16), "PG": (0.08, 0.16),
    "SPY": (0.10, 0.16), "BND": (0.03, 0.05), "GLD": (0.06, 0.15),
}


def risk_level(volatility):
    """Plain-language risk label from the annual volatility."""
    if volatility < 0.08:
        return "Low"
    if volatility < 0.18:
        return "Moderate"
    if volatility < 0.30:
        return "High"
    return "Very high"


def _seed(picks):
    """A fixed seed from the tickers, so the same picks always give the same example numbers."""
    return sum(ord(ch) * (i + 1) for i, ch in enumerate("".join(sorted(picks))))


def get_results(picks, initial, monthly, months, goal, score, n_sims=2000):
    """
    EXAMPLE results for the chosen companies (simulated, NOT real market data).

    picks   : list of tickers, e.g. ["SPY", "BND", "AAPL", "KO"]
    initial : money invested now (EUR)
    monthly : money added every month (EUR)
    months  : investment horizon in months
    goal    : target amount at the end (EUR)
    score   : risk profile score 0-100 (higher = more adventurous)
    """
    rng = np.random.default_rng(_seed(picks))
    history = 120                                            # 10 years of monthly data

    # ---- 1. Simulated monthly returns: a common market move + each company's own move ----
    market = rng.standard_normal(history)
    returns = {}
    for t in picks:
        mu, vol = EXAMPLE_PARAMS.get(t, (0.09, 0.25))
        own = rng.standard_normal(history)
        returns[t] = mu / 12 + vol / np.sqrt(12) * (0.6 * market + 0.8 * own)
    returns = pd.DataFrame(returns, index=pd.period_range(end=pd.Period.now("M"), periods=history, freq="M"))

    # ---- 2. Risk of each company ----
    growth = 100 * (1 + returns).cumprod()
    stats = pd.DataFrame({
        "Annual return": returns.mean() * 12,
        "Typical yearly swing": returns.std() * np.sqrt(12),
        "Worst fall": (growth / growth.cummax() - 1).min(),
    })
    stats["Risk level"] = stats["Typical yearly swing"].apply(risk_level)

    # ---- 3. Placeholder strategy: calmer companies get more money; cautious users keep more cash ----
    cash = 0.30 * (100 - score) / 100                        # from 0% (score 100) to 30% (score 0)
    inv_vol = 1 / stats["Typical yearly swing"]
    weights = (1 - cash) * inv_vol / inv_vol.sum()
    weights = {t: float(w) for t, w in weights.items()}
    weights["Cash"] = float(cash)

    # ---- 4. Portfolio summary ----
    w = np.array([weights[t] for t in picks])
    port = returns.values @ w + cash * RISK_FREE / 12        # monthly portfolio returns
    exp_ret = port.mean() * 12
    vol = port.std() * np.sqrt(12)
    summary = {
        "Expected return": float(exp_ret),
        "Typical yearly swing": float(vol),
        "Sharpe ratio": float((exp_ret - RISK_FREE) / vol) if vol > 0 else 0.0,
        "Bad year": float(exp_ret - 2 * vol),                # roughly a 1-in-40 year
    }

    # ---- 5. Future: 2,000 possible paths, re-sampling past monthly returns ----
    sims = np.empty((n_sims, months + 1))
    sims[:, 0] = initial
    draws = rng.choice(port, size=(n_sims, months), replace=True)
    for m in range(months):
        sims[:, m + 1] = sims[:, m] * (1 + draws[:, m]) + monthly
    invested = initial + monthly * np.arange(months + 1)
    projection = pd.DataFrame({
        "Pessimistic": np.percentile(sims, 10, axis=0),
        "Low": np.percentile(sims, 25, axis=0),
        "Likely": np.percentile(sims, 50, axis=0),
        "High": np.percentile(sims, 75, axis=0),
        "Optimistic": np.percentile(sims, 90, axis=0),
        "Money you put in": invested,
    })

    return {
        "stats": stats,
        "growth": growth,
        "weights": weights,
        "summary": summary,
        "projection": projection,
        "goal_chance": float((sims[:, -1] >= goal).mean()),
        "loss_chance": float((sims[:, -1] < invested[-1]).mean()),
    }