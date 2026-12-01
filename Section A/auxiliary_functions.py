# Helper functions for Section A
import numpy as np
import pandas as pd
from pathlib import Path

# Path to the data, built from this file's own location, so it works no matter where the notebook is run from
DATA_DIR = Path(__file__).resolve().parent.parent / "Data on Assets"


def load_series(filename, new_name):
    """

    Load a 2-column Excel file (date, value) and index it by monthly period.
    
    """
    df = pd.read_excel(DATA_DIR / filename)
    df.columns = ["date", new_name]
    df["date"] = pd.to_datetime(df["date"]).dt.to_period("M")

    return df.set_index("date")[new_name]

def compute_excess_returns(prices, rf):
    """
    Compute monthly simple excess returns.

    Parameters
    ----------

    prices: pd.DataFrame
        Monthly price levels, one column per asset, indexed by monthly period

    rf: pd.Series
        Monthly risk_free rate in decimal form (0.008 = 0.8%), same index.

    
    Returns
    -------

    pd.DataFrame
        Simple excess returns (R_t - rf_t), first (NaN) month removed

    """

    returns = prices.pct_change().dropna()
    excess = returns.sub(rf, axis = 0)

    return excess.dropna()

def summary_stats(returns, periods_per_year = 12):
    """
    Annualized summary statistics for a set of excess return series.

    Parameters
    ----------

    returns: pd.DataFrame
        Periodic (e.g. monthly) simple excess returns, one column per asset.

    periods_per_year: int, default 12
        Number of periods in a year (12 for monthly data).

    
    Returns
    -------

    pd.DataFrame
        One row per asset with columns:
        - Annualized Mean: mean * periods_per_year
        - Annualized Volatility: std * sqrt(periods_per_year)
        - Annualized Sharpe: Annualized Mean / Annualized Volatility (no rf subtracted: inputs are already in excess return)
        - Skewness: sample skewness
        - Kurtosis: sample excess kurtosis (normal distribution = 0)
    
    """

    ann_mean = returns.mean() * periods_per_year
    ann_vol = returns.std() * np.sqrt(periods_per_year)

    stats = pd.DataFrame({
        "Annualized Mean": ann_mean,
        "Annualized Volatility": ann_vol,
        "Annualized Sharpe": ann_mean / ann_vol,
        "Skewness": returns.skew(),
        "Kurtosis": returns.kurt()
    })

    return stats

def benchmark_forecast(returns, window = 252, oos_start = "2001-01"):
    """
    Rolling-window historical mean (benchmark) forecast of excess returns.

    The forecast for month 't' is the mean of the previous 'window' months (t - window to t - 1), so it only uses information available before t.

    Parameters
    ----------

    returns: pd.DataFrame
        Monthly simple excess returns, one column per asset, indexed by monthly period.

    window: int, default 252
        Number of past months in each rolling estimate (252 = Jan 1980 - Dec 2000 in-sample period).

    oos_start: str, default '2001-01'
        First out-of-sample month to forecast.

    
    Returns
    -------

    pd.DataFrame
        Monthly benchmark forecasts, indexed by the month being forecast.
    
    """

    # Mean of the last 'window' months, including the current month
    rolling_mean = returns.rolling(window).mean()

    # Shift by one month: the forecast for t uses data up to t - 1 only (no look-ahead)
    forecast = rolling_mean.shift(1)

    # keep only the out-of-sample period
    return forecast.loc[oos_start:]


#Section A.4: Covariance Forecasting
def covariance_forecast(returns, window = 252, oos_start = "2001-01"):
    """
    Rolling-window forecast of the variance-covariance matrix of excess returns.

    The forecast for month 't' is the sample covariance matrix of the previous 'window' months (t - window to t - 1), so it only uses information available before t. Same window and timing as benchmark_forecast.

    Parameters
    ----------

    returns: pd.DataFrame
        Monthly simple excess returns, one column per asset, indexed by monthly period.

    window: int, default 252
        Number of past months in each rolling estimate (252 = Jan 1980 - Dec 2000 in-sample period).

    oos_start: str, default '2001-01'
        First out-of-sample month to forecast.


    Returns
    -------

    pd.DataFrame
        Stacked 2x2 covariance matrices with a two-level index (month being forecast, asset).
        Use .loc["2001-01"] to get the matrix for one month.

    """

    # Covariance matrix of the last 'window' months, including the current month (one 2x2 block per month)
    rolling_cov = returns.rolling(window).cov().dropna()

    # Shift by one month: move each matrix to the NEXT month's label, so the forecast for t uses data up to t - 1 only
    dates = rolling_cov.index.get_level_values(0) + 1
    rolling_cov.index = pd.MultiIndex.from_arrays([dates, rolling_cov.index.get_level_values(1)],
                                                  names = ["date", "asset"])

    # keep only the out-of-sample period (up to the last month with data, like benchmark_forecast)
    return rolling_cov.loc[pd.Period(oos_start, "M"):returns.index[-1]]


def covariance_to_vol_corr(cov_forecasts, periods_per_year = 12):
    """
    Turn stacked 2x2 covariance forecasts into annualized volatilities and the correlation.

    Parameters
    ----------

    cov_forecasts: pd.DataFrame
        Output of covariance_forecast (two-level index: date, asset; columns: assets).

    periods_per_year: int, default 12
        Number of periods in a year (12 for monthly data).


    Returns
    -------

    pd.DataFrame
        One row per forecast month with columns:
        - <asset> Volatility: sqrt(variance * periods_per_year), one column per asset
        - Correlation: covariance / (std_1 * std_2)

    """

    assets = list(cov_forecasts.columns)
    a, b = assets[0], assets[1]

    var_a = cov_forecasts.xs(a, level = "asset")[a]          # variance of asset a in each month
    var_b = cov_forecasts.xs(b, level = "asset")[b]          # variance of asset b
    cov_ab = cov_forecasts.xs(a, level = "asset")[b]         # covariance between a and b

    return pd.DataFrame({
        f"{a.capitalize()} Volatility": np.sqrt(var_a * periods_per_year),
        f"{b.capitalize()} Volatility": np.sqrt(var_b * periods_per_year),
        "Correlation": cov_ab / np.sqrt(var_a * var_b),
    })


