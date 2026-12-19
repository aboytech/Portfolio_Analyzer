"""
portfolio.py - the calculations behind the RiskWisely results page.

The page (app.py) calls get_results(...) with REAL monthly prices from market_data.py.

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
    "period"     : text, the months of data used, e.g. "Dec 2016 to Nov 2026"
    "n_months"   : int, number of monthly returns used
"""

import numpy as np
import pandas as pd

RISK_FREE = 0.03                     # assumption: cash earns 3% a year (also used for the Sharpe ratio)


def risk_level(volatility):
    """Plain-language risk label from the annual volatility."""
    if volatility < 0.08:
        return "Low"
    if volatility < 0.18:
        return "Moderate"
    if volatility < 0.30:
        return "High"
    return "Very high"


def company_stats(prices):
    """Past return and risk of each company, from monthly prices."""
    returns = prices.pct_change().dropna()
    stats = pd.DataFrame({
        "Annual return": returns.mean() * 12,
        "Typical yearly swing": returns.std() * np.sqrt(12),
        "Worst fall": (prices / prices.cummax() - 1).min(),
    })
    stats["Risk level"] = stats["Typical yearly swing"].apply(risk_level)
    return stats


def split_money(volatility, score):
    """
    Split the money between the companies and cash.
    Calmer companies get more money (inverse-volatility weights); cautious users keep more cash.
    """
    cash = 0.30 * (100 - score) / 100                        # from 0% (score 100) to 30% (score 0)
    # A fund whose price never moves (e.g. a money-market fund at 1.00) has a swing of 0, and 1/0 would break
    # the split, so every swing is treated as at least 1% a year
    inv_vol = 1 / volatility.clip(lower=0.01)
    shares = (1 - cash) * inv_vol / inv_vol.sum()
    weights = {t: float(w) for t, w in shares.items()}
    weights["Cash"] = float(cash)
    return weights


def simulate_future(portfolio_returns, initial, monthly, months, n_sims=2000):
    """
    Simulate possible futures by drawing past monthly portfolio returns at random.
    Returns an array with one row per simulated future and one column per month.
    """
    rng = np.random.default_rng(42)                          # fixed seed: the same inputs give the same answer
    draws = rng.choice(portfolio_returns, size=(n_sims, months), replace=True)
    sims = np.empty((n_sims, months + 1))
    sims[:, 0] = initial
    for m in range(months):
        sims[:, m + 1] = sims[:, m] * (1 + draws[:, m]) + monthly
    return sims


def get_results(prices, initial, monthly, months, goal, score):
    """
    All the numbers for the results page.

    prices  : DataFrame of monthly prices in the user's currency, one column per ticker
    initial : money invested now
    monthly : money added every month
    months  : investment horizon in months
    goal    : target amount at the end
    score   : risk profile score 0-100 (higher = more adventurous)
    """
    returns = prices.pct_change().dropna()
    stats = company_stats(prices)
    weights = split_money(stats["Typical yearly swing"], score)

    # Monthly returns of the whole portfolio, going back to the same split every month
    shares = np.array([weights[t] for t in returns.columns])
    port = returns.to_numpy() @ shares + weights["Cash"] * RISK_FREE / 12
    exp_ret = port.mean() * 12
    vol = port.std(ddof=1) * np.sqrt(12)
    summary = {
        "Expected return": float(exp_ret),
        "Typical yearly swing": float(vol),
        "Sharpe ratio": float((exp_ret - RISK_FREE) / vol) if vol > 0 else 0.0,
        "Bad year": float(exp_ret - 2 * vol),                # roughly a 1-in-40 year
    }

    sims = simulate_future(port, initial, monthly, months)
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
        "growth": 100 * prices / prices.iloc[0],
        "weights": weights,
        "summary": summary,
        "projection": projection,
        "goal_chance": float((sims[:, -1] >= goal).mean()),
        "loss_chance": float((sims[:, -1] < invested[-1]).mean()),
        "period": f"{returns.index[0].strftime('%b %Y')} to {returns.index[-1].strftime('%b %Y')}",
        "n_months": len(returns),
    }
