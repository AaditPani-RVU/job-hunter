# 🎯 Job Hunter

> **AI-powered internship automation.** Finds, scores, and writes cover letters — so you apply to the right roles without the grind.

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue?style=flat-square&logo=python)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)
[![Powered by Groq](https://img.shields.io/badge/AI-Groq%20LLaMA-orange?style=flat-square)](https://console.groq.com)

---

## What it does

Job Hunter runs daily and handles the full pipeline — from discovering job listings to putting a ready-to-paste cover letter in your inbox.

```
Your Resume + Preferences
        ↓
  ┌─────────────────────────────────────────────┐
  │  Fetch jobs from 8+ sources                 │
  │  ├── Adzuna API        ├── RemoteOK          │
  │  ├── Remotive RSS      ├── Working Nomads    │
  │  ├── WWR RSS           ├── HN Who's Hiring   │
  │  ├── Greenhouse boards └── Lever boards      │
  └─────────────────────────────────────────────┘
        ↓
  ┌─────────────────────────────────────────────┐
  │  Hard filter (instant, no AI)               │
  │  ✕ Dealbreaker keywords  ✕ Title blacklist  │
  │  ✕ Experience > 2 yrs    ✕ Company blacklist│
  └─────────────────────────────────────────────┘
        ↓
  ┌─────────────────────────────────────────────┐
  │  AI Scoring (Groq LLaMA 70B)                │
  │  → 0–100 score + reasoning                  │
  │  → Best matching project                    │
  │  → Skill gap noted                          │
  └─────────────────────────────────────────────┘
        ↓
  ┌─────────────────────────────────────────────┐
  │  Cover Letter Generation                    │
  │  → 130-word personalized letter             │
  │  → Grounded in YOUR resume (no hallucination│
  └─────────────────────────────────────────────┘
        ↓
   📧 Email Digest     📱 Telegram Alert     🖥️ Dashboard
```

---

## Features

| Feature | Details |
|---|---|
| **8 job sources** | Adzuna, RSS feeds, RemoteOK, Working Nomads, HN Hiring, Greenhouse, Lever |
| **Smart filtering** | Hard rejects for dealbreakers + LLM scoring with fallback |
| **Custom cover letters** | 130-word letters grounded in your resume, no filler |
| **Web dashboard** | Dark-mode UI to review jobs, copy letters, mark applied |
| **Email digest** | Daily summary with letters ready to paste |
| **Telegram alerts** | Instant ping for high-scoring jobs |
| **Duplicate prevention** | SQLite dedup — never see the same job twice |
| **Profile wizard** | Upload your resume PDF → auto-generate your profile |
| **Easy filters** | One YAML file, no Python needed |

---

## Prerequisites

Before you start, make sure you have:

- **Python 3.11+** — [download](https://python.org/downloads)
- **Git** — [download](https://git-scm.com)
- **A Groq API key** (free) — [get one here](https://console.groq.com) ← *the only required key*
- **Docker** (optional) — only needed for the n8n scheduler

Check your Python version:
```bash
python --version   # should say 3.11 or higher
```

---

## Quick Start (5 minutes)

### Step 1 — Clone and install

```bash
git clone https://github.com/yourusername/job-hunter.git
cd job-hunter

# Create a virtual environment (keeps your system Python clean)
python -m venv venv

# Activate it:
# Windows:
venv\Scripts\activate
# Mac / Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2 — Run the setup script

```bash
python scripts/setup.py
```

This will:
- Create the `data/` folder
- Copy `.env.example` → `.env`
- Copy `resume_profile.example.json` → `resume_profile.json`
- Install the Playwright browser (used for auto-apply)
- Check your API keys

### Step 3 — Add your Groq API key

Open the `.env` file and fill in your key:

```bash
# Open .env in any text editor and set:
GROQ_API_KEY=gsk_your_actual_key_here
```

> Get a free key at [console.groq.com](https://console.groq.com) — no credit card required.

### Step 4 — Set up your profile

This is the most important step. Run the interactive wizard:

```bash
python scripts/onboard.py
```

**Have a resume PDF?** Pass it directly:
```bash
python scripts/onboard.py --resume path/to/YourResume.pdf
```

The wizard will:
1. Extract your info from the PDF using AI
2. Ask you to confirm/fill any gaps
3. Set up your search preferences
4. Generate `resume_profile.json` and `config/filters.yaml`

### Step 5 — Run the pipeline

```bash
python pipeline/run.py
```

You'll see output like:
```
2024-01-15  INFO      pipeline  Job Hunter Pipeline — Starting
2024-01-15  INFO      pipeline  Profile: Your Name
2024-01-15  INFO      pipeline  47 jobs already seen (dedup)
2024-01-15  INFO      fetcher   [adzuna] 23 jobs fetched
2024-01-15  INFO      fetcher   [remoteok] 8 jobs fetched
...
2024-01-15  INFO      pipeline  12 jobs above threshold 50
2024-01-15  INFO      pipeline  Generating cover letter: ML Intern @ Acme Corp (score 87)
2024-01-15  INFO      pipeline  Done. 12 jobs processed today.
```

### Step 6 — Open the dashboard

```bash
python dashboard.py
```

Then open **http://localhost:5002** in your browser.

---

## Dashboard

The web dashboard lets you:

- Browse all discovered jobs by score
- View the AI-generated cover letter for each job
- Copy the letter to clipboard with one click
- Mark jobs as applied
- Filter by: All / Today / Pending / Applied
- Search by title or company

---

## Configuration

### Your profile — `resume_profile.json`

This tells the AI *who you are* so cover letters are personalized and scoring is accurate.

| Field | What to put |
|---|---|
| `personal.name` | Your full name |
| `personal.email` | Your email |
| `education.degree` | Your degree and major |
| `target.priority_domains` | Roles you want (e.g. "ML Engineering") |
| `skills.*` | Your technical skills |
| `projects[]` | Your projects with keywords and impact |
| `scoring_hints.strong_match_signals` | Technologies you want to appear in jobs |
| `scoring_hints.dealbreakers` | Things that should instantly reject a job |

**To update your profile at any time:**
```bash
python scripts/onboard.py
```

---

### Search filters — `config/filters.yaml`

This is the main file to tune. **No Python needed** — just edit the values.

```yaml
# How scored a job needs to be to appear in your digest
scoring:
  threshold: 50        # raise to 70 for only strong matches

# What instantly rejects a job (before any AI scoring)
filters:
  min_stipend_inr: 5000
  dealbreaker_keywords:
    - "5+ years"
    - "unpaid"
    # add your own here

  title_blacklist:
    - "wordpress"
    # add roles you'll never take

  company_blacklist:
    - "ShadyStartup Inc"   # never want to see this company

# Toggle sources on/off
sources:
  adzuna: true
  remoteok: true
  hn_who_is_hiring: false   # set true to enable
```

---

### API Keys — `.env`

| Key | Where to get it | Required? |
|---|---|---|
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) | **Yes** |
| `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` | [developer.adzuna.com](https://developer.adzuna.com) | No (skips Adzuna) |
| `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` | [@BotFather](https://t.me/BotFather) on Telegram | No |
| `GMAIL_ADDRESS` + `GMAIL_APP_PASSWORD` | [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) | No (skips email) |

---

## Job Sources

| Source | Type | Auth needed | Notes |
|---|---|---|---|
| **Adzuna** | API | Free key | Best for India internships |
| **Remotive** | RSS | None | Remote tech roles |
| **We Work Remotely** | RSS | None | Remote jobs |
| **Jobicy** | RSS | None | Data / engineering |
| **RemoteOK** | JSON feed | None | No auth, public API |
| **Working Nomads** | RSS | None | Remote-first |
| **HN Who's Hiring** | Algolia API | None | Startup / remote |
| **Greenhouse** | Company boards | None | Curated company list |
| **Lever** | Company boards | None | Curated company list |

### Adding Greenhouse / Lever companies

To enable company-specific boards, edit `config/config.yaml` and set `greenhouse_boards: true` in `config/filters.yaml`:

```python
# pipeline/job_fetcher.py — find GREENHOUSE_COMPANIES and add to the list:
GREENHOUSE_COMPANIES = [
    "your-company-slug",   # from boards.greenhouse.io/your-company-slug
    ...
]
```

---

## Adapting for Yourself

Job Hunter was built for one person but designed to be fully personalized. Here's what to change:

### 1. Your profile
Run `python scripts/onboard.py` — it guides you through everything.

### 2. Your search keywords
Edit `config/filters.yaml` → `search.keywords`. Add roles you're targeting.

### 3. Your scoring domains
Edit `resume_profile.json` → `scoring_hints.strong_match_signals`. These boost the score when they appear in a job description.

### 4. Dealbreakers
Edit `config/filters.yaml` → `filters.dealbreaker_keywords`. Add anything that's an instant no for you.

### 5. Minimum stipend
Edit `config/filters.yaml` → `filters.min_stipend_inr`. Set to `0` to include unpaid roles.

---

## Running Automatically (Daily)

### Option A — Windows Task Scheduler

1. Press `Win + R`, type `taskschd.msc`
2. Create Basic Task → Daily → at a time you choose
3. Action: `python C:\path\to\job-hunter\pipeline\run.py`

### Option B — n8n (Docker, any OS)

```bash
docker-compose up -d
```

Then open [http://localhost:5678](http://localhost:5678) and import `n8n/workflow_v2.json`.

### Option C — cron (Mac / Linux)

```bash
crontab -e
# Add (runs at 8am daily):
0 8 * * * cd /path/to/job-hunter && /path/to/venv/bin/python pipeline/run.py
```

---

## Troubleshooting

### "No jobs fetched"
- Check your `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` in `.env`
- Try enabling more sources in `config/filters.yaml`
- Lower `scoring.threshold` to 30 to see more results

### "resume_profile.json not found"
```bash
python scripts/setup.py      # creates files from templates
python scripts/onboard.py    # fills in your actual data
```

### "Playwright browser missing" error
```bash
python -m playwright install chromium
```

### "GROQ_API_KEY not set"
Open `.env` and make sure the line reads:
```
GROQ_API_KEY=gsk_your_actual_key_here   # no spaces around =
```

### Jobs scoring too low / too high
Edit `config/filters.yaml`:
```yaml
scoring:
  threshold: 40   # lower = more results, higher = fewer, better matches
```

### Email digest not arriving
1. Make sure `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD` are set in `.env`
2. The password must be a **Gmail App Password** (16 chars), not your regular password
3. Create one at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)

### Dashboard shows no jobs
The dashboard only shows jobs that have been through the pipeline at least once. Run:
```bash
python pipeline/run.py
```
Then refresh the dashboard.

---

## Architecture

```
job-hunter/
├── pipeline/               ← Core logic
│   ├── run.py              ← Entry point: orchestrates the full pipeline
│   ├── job_fetcher.py      ← Pulls from all job sources
│   ├── scorer.py           ← Hard filter + Groq LLM scoring
│   ├── cover_letter.py     ← Generates personalized cover letters
│   ├── store.py            ← SQLite: dedup, tracking, dashboard data
│   └── email_digest.py     ← Sends Gmail digest
│
├── scripts/
│   ├── setup.py            ← First-time setup (run once)
│   └── onboard.py          ← Profile + filter wizard (run to personalize)
│
├── dashboard.py            ← FastAPI web UI on port 5002
├── config/
│   ├── filters.yaml        ← ★ MAIN CONFIG — edit this to tune your search
│   └── config.yaml         ← Scoring weights and advanced settings
│
├── data/                   ← Auto-created; contains SQLite + logs
│   ├── seen_jobs.db        ← Job tracking + dedup database
│   └── pipeline.log        ← Rotating log file
│
├── resume_profile.json     ← Your personal profile (generated by onboard.py)
├── .env                    ← Your API keys (never commit this)
└── .env.example            ← Template for .env
```

---

## Privacy & Safety

- **Your `.env` is gitignored** — API keys never leave your machine
- **`resume_profile.json` is gitignored** — your personal data stays local
- **DRY_RUN=true by default** — the auto-apply bot won't submit anything until you explicitly set `DRY_RUN=false` in `.env`
- **No data leaves your machine** except: Groq API calls (job descriptions + your profile summary) and email/Telegram notifications you configure

---

## Contributing

This tool was built to be shared. If you adapt it for your use case:
1. Run `python scripts/onboard.py` to generate your own profile
2. Edit `config/filters.yaml` for your preferences
3. Keep your `.env` and `resume_profile.json` out of version control

---

*Built with Python, FastAPI, Groq, and too much coffee.*
