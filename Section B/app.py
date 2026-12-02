"""
RiskWisely - Section B website (UI)
Run from the 'Section B' folder with:  streamlit run app.py
"""

import matplotlib.pyplot as plt
import streamlit as st

from ai_advisor import QUICK_QUESTIONS, ask_ai, build_context, has_api_key
from example_data import get_results      # EXAMPLE data for now; the integration teammate swaps in real functions

# Page settings: browser tab title, icon and wide layout (must be the first Streamlit command)
st.set_page_config(page_title="RiskWisely", page_icon="📈", layout="wide")

# Chart style that matches the dark violet design
COLOURS = ["#8B6CFF", "#3EC6E0", "#4ADE9B", "#F5B547", "#FF7A59", "#E87BA4", "#5B8DEF", "#C9C6D6"]
CASH_COLOUR = "#6E6B80"
plt.rcParams.update({
    "figure.facecolor": "#0D0C12", "axes.facecolor": "#0D0C12", "savefig.facecolor": "#0D0C12",
    "axes.edgecolor": "#2B2938", "axes.labelcolor": "#9C99AD", "text.color": "#F5F4FA",
    "xtick.color": "#9C99AD", "ytick.color": "#9C99AD", "axes.grid": True, "grid.color": "#211F2C",
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "legend.labelcolor": "#C9C6D6", "font.size": 10, "lines.linewidth": 2,
})


# =====================================================================
# SIDEBAR - Step 1: investor profile quiz, Step 2: the user's money
# =====================================================================
st.sidebar.title("RiskWisely")
st.sidebar.caption("Invest with your eyes open.")

# ---------- Step 1: the quiz ----------
# Each question: (text, {answer: points}). More points = more willing to take risk.
QUIZ = {
    "horizon": ("When will you need this money?",
                {"In less than 1 year": 0, "In 1-2 years": 1, "In 2-5 years": 2,
                 "In 5-10 years": 3, "In more than 10 years": 4}),
    "drop": ("If your investment fell 20% in one month, what would you do?",
             {"Sell everything": 0, "Sell some": 1, "Do nothing": 2, "Buy more": 3}),
    "goal": ("What is your main goal?",
             {"Protect my money": 0, "Steady income": 1, "Balanced growth": 2, "Maximum growth": 3}),
    "experience": ("How much investing experience do you have?",
                   {"None": 0, "A little": 1, "Some": 2, "A lot": 3}),
    "income": ("How stable is your income?",
               {"Unstable": 0, "Somewhat stable": 1, "Stable": 2, "Very stable": 3}),
    "emergency": ("Do you have savings for emergencies (3-6 months of expenses)?",
                  {"No": 0, "Partly": 1, "Yes": 3}),
}

with st.sidebar.expander("Step 1 · Your profile", expanded=True):
    age = st.slider("Your age", 18, 85, 30)
    answers = {}
    for key, (question, options) in QUIZ.items():
        answers[key] = st.radio(question, list(options.keys()), index=2 if len(options) > 3 else 1, key=key)

# Turn the answers into a score from 0 to 100 (placeholder: the integration teammate can replace this)
points = sum(QUIZ[key][1][answer] for key, answer in answers.items())
max_points = sum(max(options.values()) for _, options in QUIZ.values())
score = 100 * points / max_points
score = max(0, min(100, score + (45 - age) / 2))   # younger investors can usually take a bit more risk

if score < 25:
    profile = "Conservative"
elif score < 50:
    profile = "Moderately conservative"
elif score < 70:
    profile = "Balanced"
elif score < 85:
    profile = "Growth"
else:
    profile = "Aggressive"

st.sidebar.metric("Your risk profile", profile, f"{score:.0f} / 100", delta_color="off")
st.sidebar.progress(score / 100, text="Cautious  ←→  Adventurous")

# ---------- Step 2: the user's money ----------
CURRENCIES = {"EUR (€)": "€", "USD ($)": "$", "GBP (£)": "£", "CHF (Fr)": "Fr ", "JPY (¥)": "¥"}

with st.sidebar.expander("Step 2 · Your money", expanded=True):
    currency = st.selectbox("Your currency", list(CURRENCIES))
    CUR = CURRENCIES[currency]                          # symbol used everywhere on the page
    initial = st.number_input(f"Invest now ({CUR.strip()})", min_value=0, value=10_000, step=500)
    monthly = st.number_input(f"Every month ({CUR.strip()})", min_value=0, value=200, step=50)

    # How long: the user types any number and chooses months or years
    col_amount, col_unit = st.columns(2)
    horizon_amount = col_amount.number_input("Invest for", min_value=1, max_value=600, value=10, step=1)
    horizon_unit = col_unit.selectbox("Unit", ["years", "months"])
    months = horizon_amount * 12 if horizon_unit == "years" else horizon_amount   # everything in months
    horizon_text = f"{horizon_amount} {horizon_unit[:-1] if horizon_amount == 1 else horizon_unit}"

    goal = st.number_input(f"Goal at the end ({CUR.strip()})", min_value=0, value=50_000, step=1_000)

st.sidebar.info("Educational tool, not financial advice. Past performance does not guarantee future results.")


# =====================================================================
# MAIN AREA - two pages: 1) build your plan, 2) your results
# =====================================================================

# ---------- Data and helpers used on both pages ----------
# Popular picks, grouped so beginners can mix calm, growth and diversified investments
COMPANIES = {
    "AAPL": ("Apple", "Growth company"),
    "MSFT": ("Microsoft", "Growth company"),
    "NVDA": ("NVIDIA", "Growth company"),
    "TSLA": ("Tesla", "Growth company"),
    "KO": ("Coca-Cola", "Calm company"),
    "JNJ": ("Johnson & Johnson", "Calm company"),
    "PG": ("Procter & Gamble", "Calm company"),
    "SPY": ("S&P 500 fund", "Fund (instant diversification)"),
    "BND": ("Bond fund", "Fund (instant diversification)"),
    "GLD": ("Gold", "Fund (instant diversification)"),
}
MAX_PICKS = 8

# Streamlit's memory between clicks
if "page" not in st.session_state:
    st.session_state.page = "setup"                    # which page we are on: "setup" or "results"
if "names" not in st.session_state:
    st.session_state.names = {}                        # companies found by search: ticker -> name
if "chosen" not in st.session_state:
    st.session_state.chosen = ["SPY", "BND", "AAPL", "KO"]   # the user's saved picks
if "picks" not in st.session_state:
    st.session_state.picks = list(st.session_state.chosen)   # the picks box on page 1


def company_name(ticker):
    """The company name for a ticker, from the popular list or from a search."""
    if ticker in COMPANIES:
        return COMPANIES[ticker][0]
    return st.session_state.names.get(ticker, ticker)


def label(ticker):
    """How each ticker is shown in the list, e.g. 'AAPL · Apple'."""
    return f"{ticker} · {company_name(ticker)}"


@st.cache_data(ttl=3600, show_spinner=False)
def search_companies(query):
    """
    Look up stocks and funds on Yahoo Finance by company name (or ticker).
    Returns a list of (ticker, name, exchange), or None if Yahoo cannot be reached.
    Results are cached for an hour so the same search is not repeated.
    """
    try:
        import yfinance as yf
        quotes = yf.Search(query, max_results=8).quotes
    except Exception:
        return None
    results = []
    for q in quotes:
        if q.get("quoteType") in ("EQUITY", "ETF", "MUTUALFUND") and q.get("symbol"):
            name = q.get("shortname") or q.get("longname") or q["symbol"]
            results.append((q["symbol"], name, q.get("exchDisp", "")))
    return results


def add_company(ticker, name):
    """Runs when the user clicks 'Add to my picks': remembers the name and selects the company."""
    st.session_state.names[ticker] = name
    if ticker not in st.session_state.picks and len(st.session_state.picks) < MAX_PICKS:
        st.session_state.picks = st.session_state.picks + [ticker]


def go_to_results():
    """Button 'See my results': save the picks and switch to page 2."""
    st.session_state.chosen = list(st.session_state.picks)
    st.session_state.page = "results"


def go_to_setup():
    """Button 'Change my picks': put the saved picks back in the box and return to page 1."""
    st.session_state.picks = list(st.session_state.chosen)
    st.session_state.page = "setup"


# =====================================================================
# PAGE 1 - Build your plan
# =====================================================================
if st.session_state.page == "setup":
    st.title("Build your plan")
    st.caption("1) Answer the questions on the left  ·  2) Choose your companies  ·  3) See your results")

    with st.container(border=True):
        st.subheader("Step 3 · Choose your companies")

        # Your picks: type to filter the popular list, click the x to remove
        st.multiselect(
            "Your picks (up to 8)",
            options=list(COMPANIES) + [t for t in st.session_state.names if t not in COMPANIES],
            format_func=label,
            max_selections=MAX_PICKS,
            key="picks",
            placeholder="Choose from popular companies and funds",
        )

        # Search ANY company by name: the website finds its stock-market ticker for you
        query = st.text_input("Don't know the ticker? Search any company by its name",
                              placeholder="e.g. Nike, Ryanair, Amazon")
        if query.strip():
            results = search_companies(query.strip())
            if results is None:
                st.error("Couldn't reach Yahoo Finance. Check your internet connection, "
                         "or run `pip install --upgrade yfinance` in the terminal.")
            elif not results:
                st.info(f"No companies or funds found for '{query}'. Try another spelling.")
            else:
                choice = st.selectbox("Results", results,
                                      format_func=lambda r: f"{r[1]}  ({r[0]})  · {r[2]}")
                st.button("Add to my picks", on_click=add_company, args=(choice[0], choice[1]))

        # The three types of investment, explained in plain words
        col1, col2, col3 = st.columns(3)
        col1.markdown("**Growth companies**  \nCan grow fast, but fall hard too.  \nAAPL · MSFT · NVDA · TSLA")
        col2.markdown("**Calm companies**  \nSteadier, smaller ups and downs.  \nKO · JNJ · PG")
        col3.markdown("**Funds**  \nHundreds of companies or bonds in one.  \nSPY · BND · GLD")

        st.caption("Tip: mix calm companies, growth companies and a fund to spread your risk.")

    # Summary of the picks
    st.dataframe(
        [{"Ticker": t,
          "Name": company_name(t),
          "Type": COMPANIES[t][1] if t in COMPANIES else "Found by search"} for t in st.session_state.picks],
        hide_index=True,
        use_container_width=True,
    )

    # Go to page 2 (only possible with at least 2 picks)
    if len(st.session_state.picks) < 2:
        st.warning("Choose at least **two** companies so we can build a portfolio.")
    else:
        st.button("See my results →", type="primary", on_click=go_to_results)


# =====================================================================
# PAGE 2 - Your results (numbers are EXAMPLES until the integration functions are connected)
# =====================================================================
else:
    picks = st.session_state.chosen

    st.button("← Change my picks", on_click=go_to_setup)
    st.title("Your results")
    st.caption(f"Built for a {profile.lower()} investor, investing for {horizon_text}  ·  "
               f"Your picks: {', '.join(label(t) for t in picks)}")

    # All the numbers for this page come from ONE function (example data for now)
    res = get_results(picks, initial, monthly, months, goal, score)
    summary = res["summary"]
    colour_of = {t: COLOURS[i % len(COLOURS)] for i, t in enumerate(picks)}   # same colour per company everywhere
    colour_of["Cash"] = CASH_COLOUR

    st.warning("Example numbers for now: they are simulated, not real market data.")

    tab_overview, tab_risk, tab_strategies, tab_future, tab_ai, tab_learn = st.tabs(
        ["Overview", "Risk check", "Strategies", "Future", "AI advisor", "Learn"])

    # ---------- Overview ----------
    with tab_overview:
        # The 4 key numbers, in plain words (help= shows a small (?) with an explanation)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Expected return", f"{summary['Expected return']:.1%} / yr",
                  help="The average yearly gain of this mix in the past.")
        k2.metric("Typical yearly swing", f"{summary['Typical yearly swing']:.1%}",
                  help="Volatility: how much the value usually goes up and down in a year.")
        k3.metric(f"Chance of reaching {CUR}{goal:,.0f}", f"{res['goal_chance']:.0%}",
                  help="Out of 2,000 simulated futures, how many reach your goal.")
        k4.metric("Return per unit of risk", f"{summary['Sharpe ratio']:.2f}",
                  help="Sharpe ratio: above 0.5 is decent, above 1 is very good.")

        # A bad year, in euros, so beginners understand the risk with their own money
        with st.container(border=True):
            st.markdown(f"**A bad year could look like:** **{summary['Bad year']:.0%}**, "
                        f"about **{CUR}{summary['Bad year'] * initial:,.0f}** on your {CUR}{initial:,.0f}.")
            st.caption("Roughly a 1-in-40 year: expected return minus two typical yearly swings.")

    # ---------- Risk check ----------
    with tab_risk:
        st.subheader("How risky is each company?")
        table = res["stats"].copy()
        table.insert(0, "Name", [company_name(t) for t in table.index])
        for col in ["Annual return", "Typical yearly swing", "Worst fall"]:
            table[col] = table[col] * 100                       # show as percentages
        st.dataframe(
            table,
            use_container_width=True,
            column_config={
                "Annual return": st.column_config.NumberColumn(format="%.1f%%",
                                                               help="Average yearly gain in the past"),
                "Typical yearly swing": st.column_config.NumberColumn(format="%.1f%%",
                                                                      help="Volatility: higher = bumpier ride"),
                "Worst fall": st.column_config.NumberColumn(format="%.1f%%",
                                                            help="Biggest drop from a peak. Could you live with it?"),
            },
        )

        # Growth of 100 invested in each company
        fig, ax = plt.subplots(figsize=(10, 3.8))
        growth = res["growth"]
        for t in growth.columns:
            ax.plot(growth.index.to_timestamp(), growth[t], color=colour_of[t], label=t)
        ax.set_title(f"What {CUR}100 became in each company", loc="left", fontsize=12)
        ax.set_ylabel(f"Value ({CUR.strip()})")
        ax.legend(ncol=min(len(picks), 8), loc="upper left")
        st.pyplot(fig)
        plt.close(fig)

        with st.expander("What do these columns mean?"):
            st.markdown("""
- **Annual return**: how much it gained per year on average in the past.
- **Typical yearly swing** (volatility): how much it usually goes up and down in a year.
- **Worst fall**: the biggest drop from a high point. Ask yourself: could I live with this?
- **Risk level**: Low (under 8% swing), Moderate (8–18%), High (18–30%), Very high (over 30%).
""")

    # ---------- Strategies ----------
    with tab_strategies:
        st.subheader("How to split your money")
        weights = {t: w for t, w in res["weights"].items() if w > 0.005}

        col_chart, col_table = st.columns([1, 1.3])
        with col_chart:
            fig, ax = plt.subplots(figsize=(4.2, 4.2))
            ax.pie(list(weights.values()),
                   labels=[f"{t}\n{w:.0%}" for t, w in weights.items()],
                   colors=[colour_of[t] for t in weights],
                   startangle=90, counterclock=False,
                   wedgeprops={"width": 0.38, "edgecolor": "#0D0C12", "linewidth": 2},
                   textprops={"color": "#F5F4FA", "fontsize": 9})
            ax.text(0, 0, f"{CUR}{initial:,.0f}", ha="center", va="center", fontsize=14, fontweight="bold")
            st.pyplot(fig)
            plt.close(fig)
        with col_table:
            st.dataframe(
                [{"Investment": "Cash / savings account" if t == "Cash" else label(t),
                  "Share": w * 100,
                  "Amount": f"{CUR}{w * initial:,.0f}"} for t, w in weights.items()],
                hide_index=True,
                use_container_width=True,
                column_config={
                    "Share": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
                },
            )
            st.caption(f"Calmer companies get more money, and because your profile is "
                       f"**{profile.lower()}**, about {res['weights']['Cash']:.0%} stays in cash.")

    # ---------- Future ----------
    with tab_future:
        st.subheader(f"Where could your money be after {horizon_text}?")
        proj = res["projection"]
        f1, f2, f3, f4 = st.columns(4)
        f1.metric("Money you put in", f"{CUR}{proj['Money you put in'].iloc[-1]:,.0f}")
        f2.metric("Most likely", f"{CUR}{proj['Likely'].iloc[-1]:,.0f}")
        f3.metric(f"Chance of reaching {CUR}{goal:,.0f}", f"{res['goal_chance']:.0%}")
        f4.metric("Chance of ending below what you put in", f"{res['loss_chance']:.0%}")

        fig, ax = plt.subplots(figsize=(10, 3.8))
        x = proj.index
        ax.fill_between(x, proj["Pessimistic"], proj["Optimistic"], color="#8B6CFF", alpha=0.16,
                        linewidth=0, label="8 in 10 outcomes")
        ax.fill_between(x, proj["Low"], proj["High"], color="#8B6CFF", alpha=0.32,
                        linewidth=0, label="5 in 10 outcomes")
        ax.plot(x, proj["Likely"], color="#B4A2FF", label="Most likely")
        ax.plot(x, proj["Money you put in"], color=CASH_COLOUR, linestyle="--", linewidth=1.5,
                label="Money you put in")
        if goal > 0:
            ax.axhline(goal, color="#F5B547", linewidth=1.2, label="Your goal")
        ax.set_xlabel("Months from today")
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{CUR}{v:,.0f}"))
        ax.set_title("Range of possible outcomes (2,000 simulated futures)", loc="left", fontsize=12)
        ax.legend(loc="upper left")
        st.pyplot(fig)
        plt.close(fig)

        st.markdown(f"- **Optimistic** (top 10%): {CUR}{proj['Optimistic'].iloc[-1]:,.0f} or more\n"
                    f"- **Most likely**: about {CUR}{proj['Likely'].iloc[-1]:,.0f}\n"
                    f"- **Pessimistic** (bottom 10%): {CUR}{proj['Pessimistic'].iloc[-1]:,.0f} or less")

    # ---------- AI advisor ----------
    with tab_ai:
        # The only data the AI receives: the user's answers and the computed results (no personal details)
        context = build_context(profile, score, horizon_text, currency, initial, monthly, goal,
                                {t: company_name(t) for t in picks}, res)
        if "chat" not in st.session_state:
            st.session_state.chat = []                  # the conversation: list of {"role", "content"}

        def send(question):
            """Add the question, ask the AI, add its answer."""
            st.session_state.chat.append({"role": "user", "content": question})
            with st.spinner("Thinking..."):
                answer, _ = ask_ai(st.session_state.chat, context)
            st.session_state.chat.append({"role": "assistant", "content": answer})

        col_chat, col_side = st.columns([2, 1])

        with col_chat:
            st.subheader("Ask about your results")
            if not has_api_key():
                st.caption("Demo mode: add your free GEMINI_API_KEY to the .env file to get real AI answers.")

            # 4 quick questions
            quick_cols = st.columns(2)
            for i, (button_label, prompt) in enumerate(QUICK_QUESTIONS.items()):
                if quick_cols[i % 2].button(button_label, use_container_width=True, key=f"quick_{i}"):
                    send(prompt)

            chat_box = st.container()                   # the messages appear here, above the input

            # Free question
            with st.form("ask_form", clear_on_submit=True):
                question = st.text_input("Your question",
                                         placeholder="e.g. Is Tesla too risky for me?")
                submitted = st.form_submit_button("Send", type="primary")
            if submitted and question.strip():
                send(question.strip())

            with chat_box:
                for message in st.session_state.chat:
                    with st.chat_message(message["role"]):
                        st.markdown(message["content"])

        with col_side:
            with st.container(border=True):
                st.markdown("**What the AI can see**")
                st.markdown(f"- Profile: **{profile}** ({score:.0f}/100)\n"
                            f"- Picks: **{', '.join(picks)}**\n"
                            f"- Invests for: **{horizon_text}**\n"
                            f"- Money: **{CUR}{initial:,.0f}** now + **{CUR}{monthly:,.0f}**/month\n"
                            f"- Goal: **{CUR}{goal:,.0f}**")
                st.caption("No name, email or account details are ever sent.")
                with st.expander("See the exact data sent"):
                    st.json(context)

            if st.session_state.chat:
                transcript = "\n\n".join(
                    f"{'You' if m['role'] == 'user' else 'RiskWisely AI'}: {m['content']}"
                    for m in st.session_state.chat)
                st.download_button("Download conversation", transcript,
                                   file_name="riskwisely_conversation.txt", use_container_width=True)
                if st.button("Clear conversation", use_container_width=True):
                    st.session_state.chat = []
                    st.rerun()

    # ---------- Learn (plain-language basics, no data needed) ----------
    with tab_learn:
        st.subheader("Investing basics in 2 minutes")
        st.markdown("""
- **Risk and return go together.** Investments that can earn more usually swing more.
- **Diversify.** Spreading money across companies, countries and bonds lowers risk.
- **Time is your friend.** Over 10+ years, short-term crashes matter less.
- **Invest regularly.** A fixed amount every month means you buy more when prices are low.
- **Don't panic-sell.** People who sold at the bottom of a crash locked in their losses.
- **Emergency fund first.** Keep 3–6 months of expenses in savings before investing.
""")
        
