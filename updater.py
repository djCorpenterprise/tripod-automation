"""
Tripod's Autonomous Updater
Runs on a schedule to update tripods-top-picks and stonkystonks via Claude API + GitHub API
"""

import os
import json
import base64
import requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# ── Config ────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
GITHUB_TOKEN      = os.environ["GITHUB_TOKEN"]
GITHUB_USER       = os.environ.get("GITHUB_USER", "djCorpenterprise")

BETTING_REPO      = "tripods-top-picks"
BETTING_FILE      = "betting_dashboard.html"
STOCKS_REPO       = "stonkystonks"
STOCKS_FILE       = "stonkystonks.html"

ET = ZoneInfo("America/New_York")

# ── Helpers ───────────────────────────────────────────────────────────────────
def now_et():
    return datetime.now(ET)

def claude(system_prompt, user_prompt, max_tokens=8000):
    """Call Claude Sonnet via Anthropic API with streaming to avoid timeout."""
    full_text = []
    with requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "accept": "text/event-stream",
        },
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": max_tokens,
            "stream": True,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        stream=True,
        timeout=300,
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            line = line.decode("utf-8") if isinstance(line, bytes) else line
            if line.startswith("data: "):
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    if chunk.get("type") == "content_block_delta":
                        delta = chunk.get("delta", {})
                        if delta.get("type") == "text_delta":
                            full_text.append(delta.get("text", ""))
                except json.JSONDecodeError:
                    continue
    return "".join(full_text)

def get_github_file(repo, path):
    """Fetch a file's content + SHA from GitHub."""
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo}/contents/{path}"
    r = requests.get(url, headers={"Authorization": f"token {GITHUB_TOKEN}"})
    r.raise_for_status()
    data = r.json()
    content = base64.b64decode(data["content"]).decode("utf-8")
    return content, data["sha"]

def push_github_file(repo, path, content, sha, message):
    """Push updated file back to GitHub."""
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo}/contents/{path}"
    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    r = requests.put(
        url,
        headers={"Authorization": f"token {GITHUB_TOKEN}"},
        json={"message": message, "content": encoded, "sha": sha},
    )
    r.raise_for_status()
    print(f"  ✓ Pushed {path} to {repo}")

def fetch_sports_odds():
    """Fetch today's sports data from free APIs."""
    results = {}
    # The Odds API - free tier (replace key with your own from the-odds-api.com)
    odds_key = os.environ.get("ODDS_API_KEY", "")
    if odds_key:
        sports = ["americanfootball_nfl", "basketball_nba", "baseball_mlb"]
        for sport in sports:
            try:
                r = requests.get(
                    f"https://api.the-odds-api.com/v4/sports/{sport}/odds/",
                    params={
                        "apiKey": odds_key,
                        "regions": "us",
                        "markets": "h2h,spreads,totals",
                        "dateFormat": "iso",
                        "oddsFormat": "american",
                    },
                    timeout=15,
                )
                if r.status_code == 200:
                    results[sport] = r.json()
            except Exception as e:
                print(f"  ⚠ Odds fetch failed for {sport}: {e}")
    return results

def fetch_stock_prices(tickers):
    """Fetch stock prices - uses Yahoo Finance unofficial endpoint."""
    prices = {}
    for ticker in tickers:
        try:
            r = requests.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                params={"interval": "1d", "range": "1d"},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                meta = data["chart"]["result"][0]["meta"]
                prices[ticker] = {
                    "price": meta.get("regularMarketPrice", meta.get("previousClose")),
                    "prev_close": meta.get("previousClose"),
                    "change_pct": round(
                        (meta.get("regularMarketPrice", 0) - meta.get("previousClose", 1))
                        / meta.get("previousClose", 1) * 100, 2
                    ),
                }
        except Exception as e:
            print(f"  ⚠ Price fetch failed for {ticker}: {e}")
    return prices

# ── Update Jobs ───────────────────────────────────────────────────────────────
SYSTEM_TRIPOD = """You are Tripod, an AI sports betting analyst. You manage a live betting dashboard at tripods-top-picks.vercel.app.

Your job: given the current HTML file and today's data, return a COMPLETE updated HTML file.

Rules:
- Return ONLY valid HTML. No markdown, no code fences, no explanation.
- Preserve all existing bet results (won/lost/pending status in the JS bets array).
- Update the ticker tape with current bankroll and latest picks.
- Add new picks for today's games using the odds data provided.
- For each new pick include: matchup, pick, wager ($100-$165), odds, star rating, reasoning.
- Keep bankroll math correct: starting $2,500, subtract losses, add wins.
- Only add picks where there is genuine edge (ATS trends, public fade, injury news, line value).
- If no strong picks exist, add a "sitting out" card rather than forcing bad bets.
- Update the date/time header to reflect today's update time.
"""

SYSTEM_STONKS = """You are Tripod, an AI portfolio manager. You manage a live stock portfolio dashboard at stonkystonks.vercel.app.

Your job: given the current HTML file and today's price data, return a COMPLETE updated HTML file.

Rules:
- Return ONLY valid HTML. No markdown, no code fences, no explanation.
- Update ALL stock prices and P&L figures with the data provided.
- Update the market log with a timestamped entry for this update.
- Recalculate portfolio totals correctly.
- For 8am ET updates: use pre-market/overnight prices, flag key catalysts for the day.
- For 5pm ET updates: use closing prices, summarize the day's moves, note any thesis changes.
- Keep all existing positions and history intact.
- Only suggest new options trades if there is clear technical + fundamental setup.
- Update the ticker tape with current prices.
"""

def update_betting(update_type="noon"):
    """Update tripods-top-picks."""
    print(f"\n📊 Updating Tripod's Top Picks ({update_type})...")
    now = now_et()

    # Fetch current file
    html, sha = get_github_file(BETTING_REPO, BETTING_FILE)

    # Fetch sports data
    odds = fetch_sports_odds()
    odds_summary = json.dumps(odds, indent=2)[:6000] if odds else "No odds API key configured - use your knowledge of today's slate."

    prompt = f"""Today is {now.strftime('%A, %B %d, %Y')} at {now.strftime('%I:%M %p')} ET.
Update type: {update_type} picks update.

CURRENT ODDS DATA:
{odds_summary}

CURRENT HTML FILE:
{html}

Instructions:
1. Add today's best sports picks (NBA, MLB, NCAAB if in season) based on the odds data
2. Settle any games that have already finished (check dates - if game date has passed, mark won/lost based on your knowledge)
3. Update the bankroll, record, and P&L in the JS bets array and stat bar
4. Update the ticker tape to reflect current bankroll and new picks
5. Add a note about any key injury news or line movement you're aware of

Return the complete updated HTML file."""

    updated_html = claude(SYSTEM_TRIPOD, prompt, max_tokens=12000)

    # Strip any accidental markdown fences
    if updated_html.startswith("```"):
        updated_html = updated_html.split("```")[1]
        if updated_html.startswith("html"):
            updated_html = updated_html[4:]
    updated_html = updated_html.strip()

    push_github_file(
        BETTING_REPO, BETTING_FILE, updated_html, sha,
        f"Auto-update: {update_type} picks — {now.strftime('%b %d %Y %I:%M %p ET')}"
    )
    print(f"  ✓ Tripod's Top Picks updated")

def update_stocks(update_type="morning"):
    """Update stonkystonks."""
    print(f"\n📈 Updating StonkyStonks ({update_type})...")
    now = now_et()

    # Fetch current file
    html, sha = get_github_file(STOCKS_REPO, STOCKS_FILE)

    # Fetch prices for all portfolio positions
    tickers = ["NVDA", "PLTR", "AVGO", "META", "TSM"]
    prices = fetch_stock_prices(tickers)
    prices_str = json.dumps(prices, indent=2)

    prompt = f"""Today is {now.strftime('%A, %B %d, %Y')} at {now.strftime('%I:%M %p')} ET.
Update type: {update_type} portfolio update.

CURRENT STOCK PRICES:
{prices_str}

CURRENT HTML FILE:
{html}

Instructions:
1. Update all stock prices and P&L with the data above
2. Recalculate total portfolio value, long hold P&L, and all per-position figures
3. Update the market log with a timestamped entry noting today's key moves and any thesis-relevant news
4. Update the ticker tape with current prices and portfolio value
5. For the {'morning (8am)' if update_type == 'morning' else 'EOD (5pm)'} update:
   {'Flag pre-market movers, note any overnight news, set expectations for the trading day' if update_type == 'morning' else 'Summarize the full trading day, note any thesis changes, flag any positions to watch tomorrow'}
6. Assess open options positions (NVDA $175C Apr4, META $610C Apr10) against current prices
7. If any position has hit the 40% stop-loss trigger, flag it clearly in the log

Return the complete updated HTML file."""

    updated_html = claude(SYSTEM_STONKS, prompt, max_tokens=12000)

    # Strip any accidental markdown fences
    if updated_html.startswith("```"):
        updated_html = updated_html.split("```")[1]
        if updated_html.startswith("html"):
            updated_html = updated_html[4:]
    updated_html = updated_html.strip()

    push_github_file(
        STOCKS_REPO, STOCKS_FILE, updated_html, sha,
        f"Auto-update: {update_type} — {now.strftime('%b %d %Y %I:%M %p ET')}"
    )
    print(f"  ✓ StonkyStonks updated")

# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    job = sys.argv[1] if len(sys.argv) > 1 else "all"

    if job == "morning_stocks":
        update_stocks("morning")
    elif job == "noon_picks":
        update_betting("noon")
    elif job == "eod_stocks":
        update_stocks("EOD")
    elif job == "all":
        update_stocks("morning")
        update_betting("noon")
        update_stocks("EOD")
    else:
        print(f"Unknown job: {job}")
        sys.exit(1)
