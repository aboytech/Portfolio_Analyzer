"""
market_data.py - real market data for RiskWisely, downloaded from Yahoo Finance with yfinance.

The page (app.py) calls:
    search_companies(query)            -> companies and funds that match a name
    describe_companies(tickers)        -> name, type, price and risk of each ticker (step 3 of the page)
    get_monthly_prices(tickers, cur)   -> monthly prices in the user's currency (used for the results)

If the data cannot be used, these functions raise MarketDataError with a message we can show to the user.
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import yfinance as yf

HISTORY_MONTHS = 120                 # 10 years of monthly returns
MIN_MONTHS = 24                      # shortest history we accept
CALM_LIMIT = 0.20                    # companies with a yearly swing below 20% are called "calmer"

FUND = "Fund"
CALM = "Calmer company"
BUMPY = "Bumpier company"
NO_HISTORY = "Not enough history"

# Some exchanges quote prices in cents or pence: quoted currency -> (main currency, units per 1 of main currency)
MINOR_CURRENCIES = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}


class MarketDataError(Exception):
    """Raised when Yahoo Finance cannot be reached or has no usable data. The message is shown to the user."""


def search_companies(query, max_results=8):
    """Find stocks and funds by company name or ticker. Returns a list of (ticker, name, exchange)."""
    try:
        quotes = yf.Search(query, max_results=max_results).quotes
    except Exception as error:
        raise MarketDataError("Couldn't reach Yahoo Finance. Check your internet connection and try again.") from error

    results = []
    for q in quotes:
        if q.get("quoteType") in ("EQUITY", "ETF", "MUTUALFUND") and q.get("symbol"):
            name = q.get("longname") or q.get("shortname") or q["symbol"]
            results.append((q["symbol"], name, q.get("exchDisp", "")))
    return results


def _download_closes(symbols):
    """
    Month-end prices adjusted for dividends and splits, one column per symbol, indexed by month.
    The current month is left out because it is not finished yet.
    """
    symbols = list(symbols)
    this_month = pd.Period.now("M")
    start = (this_month - (HISTORY_MONTHS + 1)).start_time        # one extra price to get the first return
    try:
        data = yf.download(symbols, start=start, interval="1mo", auto_adjust=True, progress=False)
        closes = data["Close"]
    except Exception as error:
        raise MarketDataError("Couldn't download prices from Yahoo Finance. "
                              "Check your internet connection and try again.") from error

    closes.index = pd.DatetimeIndex(closes.index).tz_localize(None).to_period("M")
    closes = closes.groupby(level=0).last().reindex(columns=symbols)
    closes = closes.loc[closes.index < this_month].dropna(how="all")
    if closes.empty:
        raise MarketDataError(f"Couldn't get prices for {', '.join(symbols)} from Yahoo Finance. "
                              f"Check your internet connection, or remove a ticker that may no longer be traded.")
    return closes


def _get_info(ticker):
    """Yahoo's description of one ticker, or an empty dictionary if it is not available."""
    try:
        return yf.Ticker(ticker).info or {}
    except Exception:
        return {}


def _get_infos(tickers):
    """The descriptions of several tickers, downloaded at the same time to save waiting."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(tickers, pool.map(_get_info, tickers)))


def _main_currency(quoted):
    """Turn a quoted currency into (main currency, units), e.g. 'GBp' (pence) -> ('GBP', 100)."""
    return MINOR_CURRENCIES.get(quoted, (quoted, 1))


def describe_companies(tickers):
    """
    Facts shown on the 'Choose your companies' step, all from Yahoo Finance.

    Returns a dictionary {ticker: {"name", "type", "sector", "price", "currency", "year_change", "swing"}}.
    Numbers that are not available are None.
    """
    tickers = list(tickers)
    closes = _download_closes(tickers)
    infos = _get_infos(tickers)

    companies = {}
    for t in tickers:
        info = infos[t]
        prices = closes[t].dropna()
        returns = prices.pct_change().dropna()
        swing = float(returns.std() * np.sqrt(12)) if len(returns) >= MIN_MONTHS else None

        if swing is None:
            kind = NO_HISTORY
        elif not info:
            kind = ""                                              # Yahoo gave no description
        elif info.get("quoteType") in ("ETF", "MUTUALFUND"):
            kind = FUND
        else:
            kind = CALM if swing < CALM_LIMIT else BUMPY

        currency, units = _main_currency(info.get("currency"))
        price = info.get("regularMarketPrice") or info.get("currentPrice")
        companies[t] = {
            "name": info.get("longName") or info.get("shortName") or t,
            "type": kind,
            "sector": info.get("sector") or info.get("category") or "",
            "price": price / units if price else None,
            "currency": currency or "",
            "year_change": float(prices.iloc[-1] / prices.iloc[-13] - 1) if len(prices) >= 13 else None,
            "swing": swing,
        }
    return companies


def get_monthly_prices(tickers, currency):
    """
    Monthly prices of the chosen tickers in the user's currency, over the period they all have in common.

    tickers  : list of tickers, e.g. ["SPY", "RYA.IR"]
    currency : the user's currency code, e.g. "EUR"

    Prices are converted with each month's exchange rate, so the results include currency risk:
    a European who buys a US share also gains or loses when the dollar moves.
    """
    tickers = list(tickers)
    closes = _download_closes(tickers)
    last_month = pd.Period.now("M") - 1

    for t in tickers:
        prices = closes[t].dropna()
        if len(prices) < MIN_MONTHS + 1:
            raise MarketDataError(f"{t} doesn't have enough price history ({MIN_MONTHS // 12} years are needed). "
                                  f"Please remove it from your picks.")
        if prices.index[-1] < last_month - 1:
            raise MarketDataError(f"{t} has no recent prices, so it may no longer be traded. "
                                  f"Please remove it from your picks.")

    # The currency each ticker is quoted in (pence and cents cancel out in returns, so units are not needed)
    infos = _get_infos(tickers)
    quoted = {}
    for t in tickers:
        quoted[t] = _main_currency(infos[t].get("currency"))[0]
        if not quoted[t]:
            raise MarketDataError(f"Yahoo Finance didn't say which currency {t} is quoted in. Please try again.")

    # Exchange rates: value of 1 unit of each currency in US dollars
    if any(c != currency for c in quoted.values()):
        needed = sorted({currency, *quoted.values()} - {"USD"})
        rates = _download_closes([f"{c}USD=X" for c in needed])
        rates.columns = needed
        rates["USD"] = 1.0
        rates = rates.reindex(closes.index).ffill(limit=1)
        closes = pd.DataFrame({t: closes[t] * rates[quoted[t]] / rates[currency] for t in tickers})

    prices = closes.ffill(limit=1).dropna()                        # months that all the picks have in common
    if len(prices) < MIN_MONTHS + 1:
        raise MarketDataError("Your picks don't have enough price history in common. Please change one of them.")
    return prices.iloc[-(HISTORY_MONTHS + 1):]
