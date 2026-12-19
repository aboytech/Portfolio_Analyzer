# FIN42330 Group Project

This project has two independent sections:

- **Section A: Return Forecasting and Portfolio Allocation.** A Jupyter notebook that forecasts US stock and bond excess returns and builds optimal portfolios.
- **Section B: RiskWisely.** A Streamlit website that helps beginner investors understand the risk of the companies they choose, with an AI advisor (Google Gemini).

## Quick start

You need Python 3.10 or newer. Run these commands from the main project folder (the one that contains this file).

**1. Install the packages for both sections**

```
python -m pip install -r "Section B/requirements.txt" notebook openpyxl scipy jinja2
```

**2. Run Section A**

```
cd "Section A"
python -m notebook Return_Forecasting_and_Portfolio_Allocation.ipynb
```

In the notebook, choose **Run → Run All Cells**. No internet connection or API key is needed.

**3. Run Section B** (in a new terminal, again from the main project folder)

```
cd "Section B"
python -m streamlit run app.py
```

The website opens at http://localhost:8501. To get real AI answers, add a Gemini API key first (see [API key](#api-key)).

## Project structure

```
├── Data on Assets/                  # Excel data files used by Section A
├── Section A/
│   ├── Return_Forecasting_and_Portfolio_Allocation.ipynb   # Results, tables, figures and discussion
│   └── auxiliary_functions.py                              # All the functions used by the notebook
└── Section B/
    ├── app.py                       # The website pages
    ├── market_data.py               # Company search, prices and exchange rates (Yahoo Finance)
    ├── portfolio.py                 # Risk, money split and simulated futures
    ├── ai_advisor.py                # System message and call to the Gemini API
    ├── .env.example                 # Template for the API key
    ├── requirements.txt             # Python packages
    └── README.md                    # More detail about the website
```

## How Section A is built

The calculations are functions in `auxiliary_functions.py`, each with a short description. The notebook calls them in order and shows the results.

| Part | What it does | Main functions |
|---|---|---|
| A1 | Excess returns and summary statistics, 1980–2023 | `compute_excess_returns`, `summary_stats` |
| A2 | Benchmark forecast: average of the previous 252 months | `benchmark_forecast` |
| A3 | Five predictive regressions, their combination, MSFE and the Diebold-Mariano test | `load_predictors`, `model_forecasts`, `diebold_mariano`, `forecast_evaluation` |
| A4 | Rolling forecasts of the variance-covariance matrix | `covariance_forecast`, `covariance_to_vol_corr` |
| A5 | Optimal portfolios with risk aversion of 3, and their performance | `optimal_weights`, `run_portfolios`, `portfolio_stats` |

Every forecast for a month uses only data available before that month. The notebook includes checks that confirm this for A2, A4 and A5.

## How Section B is built

1. **The user's profile:** a short quiz gives a risk score from 0 to 100. The user also enters their currency, amounts, time horizon and goal.
2. **The companies:** the user searches for any company or fund by name or ticker. The search, company details and prices come from Yahoo Finance.
3. **The results:** up to 10 years of monthly prices are converted to the user's currency. The website then shows the risk of each company, a suggested split of the money and 2,000 simulated futures.
4. **The AI advisor:** the user's answers and the calculated results are sent to Gemini, with a system message that sets its role, tone and limits. The page shows exactly what data is sent.

### API key

The website reads the key from a file called `.env` inside `Section B`.

1. If `Section B` has no `.env` file, make a copy of `.env.example` and name it `.env`.
2. Open `.env` and paste the key after `GEMINI_API_KEY=`. A free key is available at https://aistudio.google.com.
3. Leave `GEMINI_MODEL` empty to use the default model.
4. Restart the website if it is already running, because it reads the key when it starts.

Without a key the website still works. The AI advisor runs in demo mode and fills in a fixed answer with the user's own numbers.

## Recommendations

- **Keep the folder structure and file names.** Section A looks for the Excel files in `Data on Assets`, next to the `Section A` folder.
- **Run the notebook from top to bottom.** Later parts use results from earlier ones.
- **Stay online for Section B.** It downloads prices from Yahoo Finance, so results change slightly as new data arrives.
- **Choose at least two companies.** Each one needs at least two years of price history.
- **Use a separate Python environment** if you don't want to change your installed packages. Section B needs exact versions of Streamlit and its search box.

## If something goes wrong

| Problem | Solution |
|---|---|
| `ModuleNotFoundError` | Repeat step 1, using the same Python that runs the notebook or website |
| `FileNotFoundError` for an Excel file | Check that the four files are in `Data on Assets` with their original names |
| `streamlit` is not recognized | Use `python -m streamlit run app.py` |
| "Demo mode" in the AI advisor | Add the key to `Section B/.env` and restart the website |
| "Couldn't reach Yahoo Finance" | Check the internet connection, or run `python -m pip install --upgrade yfinance` |
| Port 8501 is already in use | Run `python -m streamlit run app.py --server.port 8502` |
