# RiskWisely – Section B website

RiskWisely helps beginner investors understand the risk of the companies they want to buy: it builds a
risk profile from a short quiz, shows how risky each pick is, suggests how to split the money, simulates
possible futures, and lets the user ask an AI advisor (Google Gemini) about their own results.

## How to run

All commands are run from inside the `Section B` folder.

1. Install the packages (Python 3.10 or newer):
   ```
   pip install -r requirements.txt
   ```
2. If there is no `.env` file in this folder, make a copy of `.env.example` and name it `.env`.
   Open `.env` and paste your Gemini API key after `GEMINI_API_KEY=`
   (a free key is available at https://aistudio.google.com).
   Without a key the website still works: the AI advisor runs in demo mode and builds its answers from the numbers on the page.
3. Start the website:
   ```
   streamlit run app.py
   ```
   It opens in your browser at http://localhost:8501.

## Files

| File | What it does |
|---|---|
| `app.py` | The website: profile quiz, company picker and the results tabs |
| `ai_advisor.py` | The system message and the call to the Gemini API (with error handling) |
| `market_data.py` | Real company facts, prices and exchange rates from Yahoo Finance (`yfinance`) |
| `portfolio.py` | The calculations: risk of each company, money split and simulated futures |
| `.env.example` | Template with the API key names (values left empty) |
| `.env` | Your own API key. Git ignores this file, so the key is never uploaded |
| `.streamlit/config.toml` | The dark colour theme |
| `requirements.txt` | Python packages needed |

## Troubleshooting

- **"Demo mode" in the AI advisor tab:** no key was found. Check that `.env` is in the `Section B` folder and contains `GEMINI_API_KEY=<your key>`, then restart the app.
- **"Couldn't reach Yahoo Finance":** the website needs the internet to get prices. Check the connection, or run `pip install --upgrade yfinance`.
- **The model was not found:** put a current model name in `GEMINI_MODEL` in `.env`.
