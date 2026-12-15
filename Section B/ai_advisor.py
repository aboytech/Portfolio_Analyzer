"""
ai_advisor.py - the AI advisor for RiskWisely.

The page (app.py) calls only:
    build_context(...)  -> the numbers the AI is allowed to see (also shown to the user)
    ask_ai(history, context) -> (answer_text, mode)   mode is "ai" or "demo"

If a GEMINI_API_KEY (free at aistudio.google.com) is set in the .env file, ask_ai calls Google Gemini.
If not, it returns a DEMO answer written from the numbers, so the page still works.
The integration teammate can switch provider or model here without touching app.py.
"""

import json
import os

try:
    from dotenv import load_dotenv     # reads the API key from the .env file
    load_dotenv()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# System message: the AI's role, tone and safety rules
# ---------------------------------------------------------------------------
SYSTEM_MESSAGE = """You are "RiskWisely", a friendly investment educator for beginners with no finance background.

HOW TO USE THE DATA
- The website computes every number with Python and sends them to you as JSON in the message that starts with
  "PORTFOLIO DATA". Use ONLY those numbers. Never invent prices, returns, news or statistics.
- If something is not in the data, say you don't have it.
- Never show the data's field names (like typical_yearly_swing); always use normal words.
- All figures come from past data: always remind the user that the past does not guarantee the future.
- The future figures are simulations that repeat past returns in a random order. They are not predictions.

HOW TO EXPLAIN
- Explain every technical term the first time, in one short phrase
  (e.g. "volatility - how much the price swings up and down").
- Use the user's own money: e.g. "a 12% fall would turn your 10,000 into 8,800", in the user's currency.
- Relate everything to their risk profile, time horizon and goal. Be honest about the bad scenarios.

WHAT NOT TO DO
- You are not a licensed financial adviser. Never promise returns, never call an investment "safe" or
  "guaranteed", and never tell the user to buy or sell a specific security. Offer options to consider.
- No tax or legal advice. Politely decline questions unrelated to personal investing.

STYLE
- Warm, clear, concise. Short paragraphs or bullet points. Under 250 words unless asked for more.
- End with: "This is educational information, not financial advice."
"""

QUICK_QUESTIONS = {
    "Explain my results": "Explain my results in simple words: my profile, the risk of each company, "
                          "how my money is split and why, and my chance of reaching my goal.",
    "What are my biggest risks?": "What are the 3 biggest risks in my plan? Use examples with my own money.",
    "How can I improve?": "Give me 3 practical ideas to improve my plan or my chance of reaching my goal.",
    "Is this right for me?": "Does this plan fit my risk profile and how long I want to invest? Why or why not?",
}


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-lite-latest"     # alias that always points to Google's latest Flash-Lite model


def has_api_key():
    """True if a Gemini API key is set in the .env file."""
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def build_context(profile, score, horizon_text, currency, initial, monthly, goal, picks_named, res):
    """
    The ONLY information sent to the AI: the user's answers and the computed results.
    No name, email or account details.
    """
    def pct(x):
        return f"{x:.1%}"

    stats = res["stats"]
    proj = res["projection"]
    return {
        "data_note": f"Real monthly market data from Yahoo Finance, {res['period']}, in the user's currency",
        "investor": {"risk_profile": profile, "risk_score_0_100": round(score),
                     "invests_for": horizon_text, "currency": currency,
                     "invest_now": initial, "every_month": monthly, "goal": goal},
        "companies": {t: {"name": name,
                          "annual_return": pct(stats.loc[t, "Annual return"]),
                          "typical_yearly_swing": pct(stats.loc[t, "Typical yearly swing"]),
                          "worst_fall": pct(stats.loc[t, "Worst fall"]),
                          "risk_level": stats.loc[t, "Risk level"]}
                      for t, name in picks_named.items()},
        "money_split": {t: pct(w) for t, w in res["weights"].items()},
        "portfolio": {"expected_return_per_year": pct(res["summary"]["Expected return"]),
                      "typical_yearly_swing": pct(res["summary"]["Typical yearly swing"]),
                      "sharpe_ratio": round(res["summary"]["Sharpe ratio"], 2),
                      "bad_year": pct(res["summary"]["Bad year"])},
        "future": {"money_put_in": round(proj["Money you put in"].iloc[-1]),
                   "pessimistic": round(proj["Pessimistic"].iloc[-1]),
                   "most_likely": round(proj["Likely"].iloc[-1]),
                   "optimistic": round(proj["Optimistic"].iloc[-1]),
                   "chance_of_reaching_goal": pct(res["goal_chance"]),
                   "chance_of_ending_below_money_put_in": pct(res["loss_chance"])},
    }


def _demo_answer(question, ctx):
    """A plain-language answer built from the numbers, used when no API key is set."""
    inv, port, fut = ctx["investor"], ctx["portfolio"], ctx["future"]
    cur = inv["currency"].split("(")[-1].rstrip(")")
    riskiest = max(ctx["companies"].items(),
                   key=lambda kv: float(kv[1]["typical_yearly_swing"].rstrip("%")))
    biggest = max(ctx["money_split"].items(), key=lambda kv: float(kv[1].rstrip("%")))
    return (
        f"**(Demo answer - add your GEMINI_API_KEY to the .env file to get real AI answers.)**\n\n"
        f"You asked: *{question}*\n\n"
        f"- **Your profile:** {inv['risk_profile']} ({inv['risk_score_0_100']}/100), investing for {inv['invests_for']}.\n"
        f"- **Expected return:** about {port['expected_return_per_year']} a year, with a typical yearly swing "
        f"(volatility - how much the value goes up and down) of {port['typical_yearly_swing']}.\n"
        f"- **A bad year** could be around {port['bad_year']}.\n"
        f"- **Riskiest pick:** {riskiest[1]['name']} ({riskiest[1]['risk_level']} risk, worst fall "
        f"{riskiest[1]['worst_fall']}).\n"
        f"- **Biggest share of your money:** {biggest[0]} ({biggest[1]}).\n"
        f"- **Future:** most likely about {cur}{fut['most_likely']:,} vs {cur}{fut['money_put_in']:,} put in; "
        f"chance of reaching your goal: {fut['chance_of_reaching_goal']}.\n\n"
        f"These figures are based on {ctx['data_note'][0].lower() + ctx['data_note'][1:]}. The past does not guarantee the future.\n\n"
        f"*This is educational information, not financial advice.*"
    )


def ask_ai(history, context):
    """
    history : list of {"role": "user" | "assistant", "content": str}, the last item is the new question
    context : output of build_context
    Returns (answer_text, mode) where mode is "ai" or "demo".
    """
    question = history[-1]["content"]
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _demo_answer(question, context), "demo"

    import requests
    model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL

    # The rules AND the numbers go in the system instruction; Gemini calls the assistant role "model"
    system_text = SYSTEM_MESSAGE + "\n\nPORTFOLIO DATA (JSON):\n" + json.dumps(context, indent=1)
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in history[-10:]]                 # keep the conversation short (stays within free limits)
    try:
        resp = requests.post(
            GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={"systemInstruction": {"parts": [{"text": system_text}]},
                  "contents": contents,
                  "generationConfig": {"maxOutputTokens": 2048}},
            timeout=60,
        )
    except requests.exceptions.RequestException:
        return "Sorry, I couldn't reach Gemini. Check your internet connection and try again.", "demo"

    if resp.status_code in (400, 403) and "API key" in resp.text:
        return "The Gemini API key was rejected. Check GEMINI_API_KEY in the .env file.", "demo"
    if resp.status_code == 404:
        return (f"The model '{model}' was not found. Put a current model name in GEMINI_MODEL "
                f"in the .env file (see aistudio.google.com).", "demo")
    if resp.status_code == 429:
        return "The free Gemini limit was reached for now. Wait a minute (or until tomorrow) and try again.", "demo"
    if not resp.ok:
        return f"Gemini returned an error ({resp.status_code}). Please try again.", "demo"

    try:
        parts = resp.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))   # skip internal "thinking"
    except (KeyError, IndexError, ValueError):
        return "Gemini returned an empty answer (it may have been blocked). Try rephrasing your question.", "demo"
    return (text.strip() or "Gemini returned an empty answer. Please try again."), "ai"
