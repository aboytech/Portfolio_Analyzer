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
def load_predictors(filename = "PredictorData2023.xlsx",columns = ("d/p", "tbl", "tms", "dfy", "infl"),publication_lag = None):
    """
    Load the chosen predictors from the 'Monthly' sheet and lag them,
    so the row for month t only holds values known at the end of t - 1.
    Inflation is lagged 2 months because CPI is published one month late.
    """
    if publication_lag is None:
        publication_lag = {"infl": 2}
    df = pd.read_excel(DATA_DIR / filename, sheet_name = "Monthly")
    df["date"] = pd.PeriodIndex(df["yyyymm"].astype(str),freq = "M")
    df = df.set_index("date")[list(columns)]
    lagged = pd.DataFrame({col:df[col].shift(publication_lag.get(col,1))
                      for col in columns})
    return lagged

def ols_forecast(returns,predictor,window = 252, oos_start = "2001-01"):
    """
    Rolling OLS forecast: for each month t, fit r = a + b * x on the
    previous 'window' months, then forecast a + b * x_t.
    """
    data = pd.concat([returns,predictor], axis = 1, keys = ["r","x"]).dropna()
    oos_months = data.loc[oos_start:].index

    forecasts = {}
    for month in oos_months:
        t = data.index.get_loc(month)
        past = data.iloc[t - window:t]
        b = past["x"].cov(past["r"])/ past["x"].var()
        a = past["r"].mean()- b * past["x"].mean()
        forecasts[month] = a + b * data["x"].iloc[t]
    return pd.Series(forecasts, name = predictor.name)

def model_forecasts(returns, predictors, window = 252, oos_start = "2001-01"):
    """
    OLS forecasts for every predictor, plus the combination forecast
    (the simple average of the individual forecasts).
    """
    forecasts = pd.DataFrame({col: ols_forecast(returns, predictors[col], window, oos_start)
                              for col in predictors.columns})

    forecasts["combination"] = forecasts.mean(axis = 1)

    return forecasts

def diebold_mariano(actual, forecast_bench, forecast_model):
    """
    Diebold-Mariano (1995) test of equal predictive accuracy (squared errors, h = 1).
    H0: both forecasts are equally accurate.
    H1: the model forecast is more accurate than the benchmark.
    """
    from scipy.stats import norm

    d = (actual - forecast_bench) ** 2 - (actual - forecast_model) ** 2
    d = d.dropna()
    T = len(d)

    dm_stat = d.mean() / np.sqrt(d.var(ddof = 0) / T)
    p_one_sided = 1 - norm.cdf(dm_stat)
    p_two_sided = 2 * (1 - norm.cdf(abs(dm_stat)))

    return dm_stat, p_one_sided, p_two_sided

def forecast_evaluation(actual, forecast_bench, forecasts):
    """
    MSFE of the benchmark, MSFE ratio of each model to the benchmark,
    and the Diebold-Mariano test of each model against the benchmark.
    """
    msfe_bench = ((actual - forecast_bench) ** 2).mean()
    rows = {"benchmark": {"MSFE": msfe_bench, "MSFE Ratio": 1.0}}

    for col in forecasts.columns:
        msfe_model = ((actual - forecasts[col]) ** 2).mean()
        dm_stat, p_one, p_two = diebold_mariano(actual, forecast_bench, forecasts[col])
        rows[col] = {
            "MSFE": msfe_model,
            "MSFE Ratio": msfe_model / msfe_bench,
            "DM Statistic": dm_stat,
            "p-value (one-sided)": p_one,
            "p-value (two-sided)": p_two,
        }

    return pd.DataFrame(rows).T


#Section A.5: Optimal Portfolios
def optimal_weights(mean_forecasts, cov_forecasts, risk_aversion = 3):
    """
    Out-of-sample mean-variance optimal portfolio weights, one set per month.

    For each month t: w_t = (1 / risk_aversion) * inverse(Sigma_t) * mu_t, where mu_t is the 2x1 vector
    of excess return forecasts and Sigma_t the 2x2 covariance forecast for month t (both built from
    data up to t - 1 only). Whatever is not invested in the two assets sits in the risk-free asset.

    Parameters
    ----------

    mean_forecasts: pd.DataFrame
        Excess return forecasts, one column per asset, indexed by the month being forecast
        (e.g. the output of benchmark_forecast).

    cov_forecasts: pd.DataFrame
        Stacked 2x2 covariance forecasts with a (date, asset) index (output of covariance_forecast).

    risk_aversion: float, default 3
        The investor's risk aversion parameter lambda.


    Returns
    -------

    pd.DataFrame
        Optimal weights, one column per asset, indexed by month.
    
    """

    assets = list(mean_forecasts.columns)
    weights = {}

    for date in mean_forecasts.index:
        mu = mean_forecasts.loc[date, assets].to_numpy()                  # 2x1 forecast vector
        sigma = cov_forecasts.loc[date].loc[assets, assets].to_numpy()    # 2x2 forecast matrix, same asset order
        # Solving Sigma * x = mu is the same as inverse(Sigma) * mu, but numerically safer
        weights[date] = np.linalg.solve(sigma, mu) / risk_aversion

    return pd.DataFrame.from_dict(weights, orient = "index", columns = assets).rename_axis("date")


def portfolio_returns(weights, realized_returns):
    """
    Out-of-sample excess returns of a portfolio: R_p,t = w_t' r_t.

    The weights for month t are chosen with data up to t - 1 and earn the actual excess returns of month t,
    so there is no look-ahead.

    Parameters
    ----------

    weights: pd.DataFrame
        Portfolio weights, one column per asset, indexed by month (output of optimal_weights).

    realized_returns: pd.DataFrame
        Actual monthly excess returns, same columns.


    Returns
    -------

    pd.Series
        Monthly portfolio excess returns over the months in 'weights'.
    
    """

    realized = realized_returns.loc[weights.index, weights.columns]
    return (weights * realized).sum(axis = 1)


def portfolio_stats(port_returns, risk_aversion = 3, periods_per_year = 12):
    """
    Annualized summary statistics for one or more portfolio excess return series.

    Parameters
    ----------

    port_returns: pd.DataFrame
        Monthly portfolio excess returns, one column per portfolio.

    risk_aversion: float, default 3
        Used for the certainty equivalent return.

    periods_per_year: int, default 12
        Number of periods in a year (12 for monthly data).


    Returns
    -------

    pd.DataFrame
        One row per portfolio with columns:
        - Annualized Mean: mean * periods_per_year
        - Annualized Volatility: std * sqrt(periods_per_year)
        - Annualized Sharpe: Annualized Mean / Annualized Volatility
        - CER: annualized certainty equivalent return, periods_per_year * (mean - risk_aversion / 2 * variance),
          the risk-free return the investor would accept instead of holding the portfolio

    """

    ann_mean = port_returns.mean() * periods_per_year
    ann_vol = port_returns.std() * np.sqrt(periods_per_year)
    cer = (port_returns.mean() - risk_aversion / 2 * port_returns.var()) * periods_per_year

    return pd.DataFrame({
        "Annualized Mean": ann_mean,
        "Annualized Volatility": ann_vol,
        "Annualized Sharpe": ann_mean / ann_vol,
        "CER": cer,
    })


def run_portfolios(forecast_sets, cov_forecasts, realized_returns, risk_aversion = 3):
    """
    Build the optimal portfolio for every set of excess return forecasts.

    Parameters
    ----------

    forecast_sets: dict
        {name: forecast DataFrame}, e.g. {"Benchmark": bench, "Combination": comb, ...}.
        Each DataFrame has one column per asset, indexed by the month being forecast.

    cov_forecasts: pd.DataFrame
        Output of covariance_forecast.

    realized_returns: pd.DataFrame
        Actual monthly excess returns.

    risk_aversion: float, default 3


    Returns
    -------

    weights: dict
        {name: weights DataFrame}

    returns: pd.DataFrame
        Monthly portfolio excess returns, one column per forecast set.
    
    """

    weights = {}
    returns = {}

    for name, forecasts in forecast_sets.items():
        weights[name] = optimal_weights(forecasts, cov_forecasts, risk_aversion)
        returns[name] = portfolio_returns(weights[name], realized_returns)

    return weights, pd.DataFrame(returns)
