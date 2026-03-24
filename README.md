# Tripod's Autonomous Updater

Automatically updates `tripods-top-picks` and `stonkystonks` on a schedule:
- **8:00 AM ET** — Morning stocks update (pre-market prices, overnight catalysts)
- **12:00 PM ET** — Noon sports picks (today's games, best bets added)
- **5:00 PM ET** — EOD stocks update (closing prices, full day recap)

---

## Setup (One Time — ~15 minutes)

### Step 1 — Get your API keys

**Claude API key:**
1. Go to console.anthropic.com
2. Click "API Keys" → "Create Key"
3. Copy it — you'll need it in Step 3

**GitHub Personal Access Token:**
1. Go to github.com → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Click "Generate new token (classic)"
3. Give it a name like "tripod-updater"
4. Check the `repo` scope (full repo access)
5. Click "Generate token" — copy it immediately

**Odds API key (optional but recommended for live lines):**
1. Go to the-odds-api.com
2. Sign up for free — get 500 requests/month free
3. Copy your API key

---

### Step 2 — Create a new GitHub repo for this automation

1. Go to github.com/new
2. Name it `tripod-automation`
3. Set to **Private** (keeps your keys safe)
4. Create the repo
5. Upload these 4 files: `updater.py`, `scheduler.py`, `requirements.txt`, `render.yaml`

---

### Step 3 — Deploy to Render (free)

1. Go to render.com and sign up with your GitHub account
2. Click **New** → **Blueprint**
3. Connect your `tripod-automation` repo
4. Render will detect `render.yaml` automatically
5. Before deploying, set your environment variables:
   - Click the service → **Environment**
   - Add `ANTHROPIC_API_KEY` = your Claude API key
   - Add `GITHUB_TOKEN` = your GitHub token
   - Add `ODDS_API_KEY` = your Odds API key (optional)
6. Click **Deploy**

That's it. The scheduler starts running and your sites update automatically.

---

## How it works

```
Render (free server, always on)
    └── scheduler.py  (cron-like schedule)
            ├── 8:00 AM ET  →  updater.py morning_stocks
            ├── 12:00 PM ET →  updater.py noon_picks
            └── 5:00 PM ET  →  updater.py eod_stocks
                    │
                    ├── Fetches current HTML from GitHub
                    ├── Fetches live prices / odds data
                    ├── Calls Claude API to generate updated HTML
                    └── Pushes updated HTML back to GitHub
                                │
                                └── Vercel auto-redeploys in ~30 seconds
```

---

## Cost estimate

| Service | Cost |
|---------|------|
| Render Worker | Free (750 hrs/month) |
| Claude API | ~$2-5/month (3 calls/day × 30 days) |
| GitHub | Free |
| Vercel | Free |
| Odds API | Free (500 req/month) |
| **Total** | **~$2-5/month** |

---

## Manual override

You can trigger any job manually from Render's dashboard, or run locally:

```bash
# Set env vars first
export ANTHROPIC_API_KEY=your_key
export GITHUB_TOKEN=your_token
export GITHUB_USER=djCorpenterprise

# Run specific jobs
python updater.py morning_stocks
python updater.py noon_picks
python updater.py eod_stocks
python updater.py all
```

---

## Troubleshooting

- **"403 Forbidden" from GitHub** → Check your token has `repo` scope
- **"401 Unauthorized" from Anthropic** → Check your API key is correct
- **HTML not updating on site** → Check Vercel is connected to the right GitHub repo
- **Scheduler not running** → Check Render logs — free tier may sleep after inactivity

---

## Files

| File | Purpose |
|------|---------|
| `updater.py` | Core logic — fetches data, calls Claude, pushes to GitHub |
| `scheduler.py` | Runs jobs on ET schedule using APScheduler |
| `requirements.txt` | Python dependencies |
| `render.yaml` | Render deployment config |
