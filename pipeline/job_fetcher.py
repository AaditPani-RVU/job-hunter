"""
Job fetcher — pulls listings from all enabled sources.

Sources:
  - Adzuna API (improved filtering)
  - RSS: Remotive, WWR, Jobicy, Working Nomads
  - RemoteOK (public JSON feed)
  - HN Who's Hiring (Algolia API)
  - Greenhouse company boards (curated list)
  - Lever company boards (curated list)

Each returns normalized job dicts. Sources are toggled in config/filters.yaml.
"""
import os
import re
import hashlib
import logging
import requests
import feedparser
from datetime import datetime, timedelta
from typing import List
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

ADZUNA_APP_ID  = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Config loading ─────────────────────────────────────────────────────────────

def _load_filters() -> dict:
    try:
        import yaml
        path = os.path.join(ROOT, "config", "filters.yaml")
        if os.path.exists(path):
            with open(path) as f:
                return yaml.safe_load(f) or {}
    except Exception as e:
        logger.warning(f"Could not load filters.yaml: {e}")
    return {}

_FILTERS = _load_filters()
_SOURCES  = _FILTERS.get("sources", {})
_SEARCH   = _FILTERS.get("search", {})
MAX_AGE_DAYS = _SEARCH.get("max_age_days", 7)

# Adzuna search queries — pulled from filters.yaml keywords, with fallback defaults
_RAW_KEYWORDS = _SEARCH.get("keywords", [
    "machine learning intern", "AI intern", "python developer intern",
    "data science intern", "software engineering intern",
    "LLM engineer", "deep learning intern", "NLP intern",
])
# Use every other keyword as a query (avoid over-calling API)
ADZUNA_QUERIES = _RAW_KEYWORDS[:8]

RSS_FEEDS = {}
if _SOURCES.get("rss_remotive", True):
    RSS_FEEDS["remotive"] = "https://remotive.com/remote-jobs/feed/software-dev"
if _SOURCES.get("rss_weworkremotely", True):
    RSS_FEEDS["wwr"] = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
if _SOURCES.get("rss_jobicy", True):
    RSS_FEEDS["jobicy_ai"]  = "https://jobicy.com/?feed=job_feed&job_categories=data-science"
    RSS_FEEDS["jobicy_eng"] = "https://jobicy.com/?feed=job_feed&job_categories=engineering"
if _SOURCES.get("working_nomads", True):
    RSS_FEEDS["wn_dev"]  = "https://www.workingnomads.com/feed?category=development"
    RSS_FEEDS["wn_data"] = "https://www.workingnomads.com/feed?category=data-science"

# Company slugs for ATS board scrapers (add companies here if you enable these sources)
GREENHOUSE_COMPANIES = [
    "openai", "anthropic", "cohere", "inflection-ai", "together-computer",
    "weights-biases", "huggingface", "databricks", "scale-ai",
    "sarvam-ai", "krutrim", "ideaforge-technology",
]
LEVER_COMPANIES = [
    "openai", "scale-ai", "midjourney", "runway",
    "perplexity", "mistral-ai",
]

# ── Helpers ────────────────────────────────────────────────────────────────────

def _job_id(title: str, company: str, source: str) -> str:
    return hashlib.md5(f"{company}-{title}-{source}".lower().encode()).hexdigest()


def _is_fresh(date_str) -> bool:
    if not date_str:
        return True
    try:
        if hasattr(date_str, "year"):
            pub = date_str
        elif isinstance(date_str, str) and "T" in date_str:
            pub = datetime.fromisoformat(date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        else:
            parsed = feedparser._parse_date(date_str)
            if parsed is None:
                return True
            pub = datetime(*parsed[:6])
        return (datetime.utcnow() - pub).days <= MAX_AGE_DAYS
    except Exception:
        return True


def _is_intern_title(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in [
        "intern", "apprentice", "trainee", "fellowship",
        "junior", "entry", "graduate", "fresher",
    ])


def _has_excessive_experience(text: str) -> bool:
    """Returns True if the posting demands 3+ years of experience."""
    filters = _FILTERS.get("filters", {})
    if not filters.get("reject_excessive_experience", True):
        return False
    max_yrs = filters.get("max_acceptable_years_experience", 2)
    threshold = max_yrs + 1  # reject if they ask for more than this
    patterns = [
        rf'\b([{threshold}-9]|\d{{2,}})\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)\b',
        rf'\b(?:minimum|min|at\s+least)\s+([{threshold}-9]|\d{{2,}})\s+years?\b',
        rf'\b([{threshold}-9]|\d{{2,}})\s*[-–]\s*\d+\s*years?\s*(?:of\s+)?experience\b',
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def _is_company_blacklisted(company: str) -> bool:
    blacklist = _FILTERS.get("filters", {}).get("company_blacklist", [])
    company_lower = company.lower()
    return any(b.lower() in company_lower for b in blacklist)


def _normalize(title, company, location, description, apply_url, stipend_str,
               stipend_amount, board, posted_date) -> dict:
    jid = _job_id(title, company, board)
    return {
        "id":             jid,
        "title":          title.strip()[:150],
        "company":        company.strip()[:100],
        "location":       location.strip()[:100],
        "description":    re.sub(r"<[^>]+>", " ", description or "")[:1500].strip(),
        "apply_url":      apply_url,
        "stipend":        stipend_str,
        "stipend_amount": stipend_amount,
        "board":          board,
        "easy_apply":     False,
        "posted_date":    posted_date or datetime.utcnow().isoformat(),
    }


# ── Adzuna ─────────────────────────────────────────────────────────────────────

def fetch_adzuna(country: str = "in") -> List[dict]:
    if not _SOURCES.get("adzuna", True):
        return []
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        logger.info("[adzuna] API keys not set — skipping")
        return []

    jobs, seen = [], set()
    min_stip = _FILTERS.get("filters", {}).get("min_stipend_inr", 0)

    for query in ADZUNA_QUERIES:
        try:
            url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
            params = {
                "app_id":                ADZUNA_APP_ID,
                "app_key":               ADZUNA_APP_KEY,
                "results_per_page":      50,
                # Core query — broad OR search then post-filter
                "what_or":               query,
                # Exclude senior/lead/manager from ALL results
                "what_exclude":          "senior lead principal director manager head vp",
                "content-type":          "application/json",
                "sort_by":               "date",
                "max_days_old":          MAX_AGE_DAYS,
                # Internships are contract/temporary roles
                "contract":              1,
                # Include jobs with no listed salary (many internships don't list stipend)
                "salary_include_unknown": 1,
            }
            # Add salary floor only when meaningful (Adzuna uses annual salary, not monthly stipend)
            # India annual: min_stip * 12 — but Adzuna India data is inconsistent, so keep low floor
            if min_stip > 0:
                params["salary_min"] = min_stip * 6  # conservative annual estimate

            resp = requests.get(url, params=params, timeout=20)
            if resp.status_code == 401:
                logger.warning("[adzuna] Invalid API credentials")
                break
            if resp.status_code != 200:
                logger.warning(f"[adzuna] HTTP {resp.status_code} for '{query}'")
                continue

            for item in resp.json().get("results", []):
                title   = item.get("title", "").strip()
                company = item.get("company", {}).get("display_name", "Unknown")
                desc    = item.get("description", "")
                jid     = item.get("id") or _job_id(title, company, "adzuna")

                if jid in seen:
                    continue
                seen.add(jid)

                # Post-fetch filters
                if _is_company_blacklisted(company):
                    continue
                if _has_excessive_experience(title + " " + desc):
                    logger.debug(f"[adzuna] Rejected (experience): {title}")
                    continue

                sal_min = item.get("salary_min") or 0
                sal_max = item.get("salary_max") or 0
                stipend = f"₹{int(sal_min):,}–{int(sal_max):,}" if sal_min else ""

                jobs.append(_normalize(
                    title=title,
                    company=company,
                    location=item.get("location", {}).get("display_name", "India"),
                    description=desc,
                    apply_url=item.get("redirect_url", ""),
                    stipend_str=stipend,
                    stipend_amount=int(sal_min),
                    board="adzuna",
                    posted_date=item.get("created", ""),
                ))

        except requests.Timeout:
            logger.warning(f"[adzuna] Timeout on '{query}'")
        except Exception as e:
            logger.error(f"[adzuna] Error on '{query}': {e}")

    logger.info(f"[adzuna] {len(jobs)} jobs fetched")
    return jobs


# ── RSS feeds ──────────────────────────────────────────────────────────────────

def fetch_rss() -> List[dict]:
    if not RSS_FEEDS:
        return []

    jobs, seen = [], set()

    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            count_before = len(jobs)

            for entry in feed.entries:
                title   = entry.get("title", "").strip()
                company = (entry.get("author", "")
                           or (entry.get("tags") or [{}])[0].get("term", "")
                           or "Unknown")
                desc    = (entry.get("summary", "")
                           or (entry.get("content") or [{}])[0].get("value", ""))
                link    = entry.get("link", "")
                pub     = entry.get("published", "")

                if not _is_fresh(pub):
                    continue
                if not _is_intern_title(title):
                    continue
                if _is_company_blacklisted(company):
                    continue
                if _has_excessive_experience(title + " " + desc):
                    continue

                jid = _job_id(title, company, source)
                if jid in seen:
                    continue
                seen.add(jid)

                jobs.append(_normalize(
                    title=title,
                    company=company[:80],
                    location="Remote",
                    description=desc,
                    apply_url=link,
                    stipend_str="",
                    stipend_amount=0,
                    board=source,
                    posted_date=pub,
                ))

            logger.info(f"[rss:{source}] {len(jobs) - count_before} jobs")
        except Exception as e:
            logger.error(f"[rss:{source}] Error: {e}")

    return jobs


# ── RemoteOK ──────────────────────────────────────────────────────────────────

def fetch_remoteok() -> List[dict]:
    if not _SOURCES.get("remoteok", True):
        return []

    jobs, seen = [], set()
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; JobHunter/1.0; +github.com/jobhunter)"}
        resp = requests.get("https://remoteok.com/remote-jobs.json",
                            headers=headers, timeout=20)
        if resp.status_code != 200:
            logger.warning(f"[remoteok] HTTP {resp.status_code}")
            return []

        items = resp.json()
        # First element is metadata
        for item in items[1:] if items else []:
            title   = item.get("position", "").strip()
            company = item.get("company", "Unknown").strip()
            desc    = item.get("description", "")
            tags    = item.get("tags", [])
            slug    = item.get("slug", "")

            if not _is_intern_title(title):
                continue
            if _is_company_blacklisted(company):
                continue
            if _has_excessive_experience(title + " " + desc):
                continue

            jid = item.get("id") or _job_id(title, company, "remoteok")
            if jid in seen:
                continue
            seen.add(str(jid))

            # Parse date (Unix timestamp)
            ts = item.get("date")
            posted = datetime.utcfromtimestamp(int(ts)).isoformat() if ts else ""
            if posted and not _is_fresh(posted):
                continue

            jobs.append(_normalize(
                title=title,
                company=company,
                location="Remote",
                description=desc,
                apply_url=f"https://remoteok.com/remote-jobs/{slug}" if slug else item.get("url", ""),
                stipend_str="",
                stipend_amount=0,
                board="remoteok",
                posted_date=posted,
            ))

    except Exception as e:
        logger.error(f"[remoteok] Error: {e}")

    logger.info(f"[remoteok] {len(jobs)} jobs fetched")
    return jobs


# ── HN Who's Hiring ────────────────────────────────────────────────────────────

def fetch_hn_hiring() -> List[dict]:
    if not _SOURCES.get("hn_who_is_hiring", True):
        return []

    jobs = []
    try:
        # Find latest "Ask HN: Who is hiring?" thread via Algolia
        search = requests.get(
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": "Ask HN: Who is hiring?",
                "tags": "ask_hn",
                "hitsPerPage": 1,
            },
            timeout=15,
        )
        hits = search.json().get("hits", [])
        if not hits:
            logger.warning("[hn] No 'Who is hiring?' thread found")
            return []

        thread_id = hits[0]["objectID"]
        thread_resp = requests.get(
            f"https://hn.algolia.com/api/v1/items/{thread_id}",
            timeout=20,
        )
        thread = thread_resp.json()
        seen = set()

        for comment in (thread.get("children") or []):
            text = comment.get("text") or ""
            if not text or len(text) < 30:
                continue

            # Strip HTML tags for processing
            clean = re.sub(r"<[^>]+>", " ", text).strip()

            # Only keep comments that mention internship/junior/entry
            if not any(kw in clean.lower() for kw in [
                "intern", "junior", "entry level", "new grad", "fresher", "trainee"
            ]):
                continue

            # Try to extract company name from first line (common HN format: "Company | Title | Location")
            first_line = clean.split("\n")[0].split("|")[0].split("-")[0].strip()[:80]
            company    = first_line if first_line else "Unknown"
            title_line = clean[:100]

            jid = comment.get("objectID") or _job_id(title_line, company, "hn")
            if jid in seen:
                continue
            seen.add(str(jid))

            jobs.append(_normalize(
                title="Intern/Junior Role",
                company=company,
                location="Remote / Various",
                description=clean[:1500],
                apply_url=f"https://news.ycombinator.com/item?id={comment.get('objectID', '')}",
                stipend_str="",
                stipend_amount=0,
                board="hn_hiring",
                posted_date="",
            ))

    except Exception as e:
        logger.error(f"[hn] Error: {e}")

    logger.info(f"[hn] {len(jobs)} posts found")
    return jobs


# ── Greenhouse ATS boards ──────────────────────────────────────────────────────

def fetch_greenhouse() -> List[dict]:
    if not _SOURCES.get("greenhouse_boards", False):
        return []

    jobs, seen = [], set()
    intern_terms = ["intern", "apprentice", "trainee", "junior", "entry", "graduate", "new grad"]

    for slug in GREENHOUSE_COMPANIES:
        try:
            url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
            resp = requests.get(url, params={"content": "true"}, timeout=15)
            if resp.status_code != 200:
                logger.debug(f"[greenhouse:{slug}] HTTP {resp.status_code}")
                continue

            for item in resp.json().get("jobs", []):
                title  = item.get("title", "").strip()
                dept   = (item.get("departments") or [{}])[0].get("name", "")
                loc_   = (item.get("location") or {}).get("name", "Remote")
                desc   = (item.get("content") or "")[:1500]
                link   = item.get("absolute_url", "")

                if not any(t in title.lower() for t in intern_terms):
                    continue
                if _has_excessive_experience(title + " " + desc):
                    continue

                jid = str(item.get("id", _job_id(title, slug, "greenhouse")))
                if jid in seen:
                    continue
                seen.add(jid)

                jobs.append(_normalize(
                    title=title,
                    company=slug.replace("-", " ").title(),
                    location=loc_,
                    description=desc,
                    apply_url=link,
                    stipend_str="",
                    stipend_amount=0,
                    board="greenhouse",
                    posted_date=item.get("updated_at", ""),
                ))

        except Exception as e:
            logger.debug(f"[greenhouse:{slug}] Error: {e}")

    logger.info(f"[greenhouse] {len(jobs)} jobs from {len(GREENHOUSE_COMPANIES)} companies")
    return jobs


# ── Lever ATS boards ───────────────────────────────────────────────────────────

def fetch_lever() -> List[dict]:
    if not _SOURCES.get("lever_boards", False):
        return []

    jobs, seen = [], set()
    intern_terms = ["intern", "apprentice", "trainee", "junior", "entry", "graduate"]

    for slug in LEVER_COMPANIES:
        try:
            url = f"https://api.lever.co/v0/postings/{slug}"
            resp = requests.get(url, params={"mode": "json"}, timeout=15)
            if resp.status_code != 200:
                logger.debug(f"[lever:{slug}] HTTP {resp.status_code}")
                continue

            for item in resp.json():
                title = item.get("text", "").strip()
                desc  = (item.get("descriptionBody") or item.get("description") or "")[:1500]
                link  = item.get("hostedUrl", "")
                loc_  = item.get("categories", {}).get("location", "Remote")

                if not any(t in title.lower() for t in intern_terms):
                    continue
                if _has_excessive_experience(title + " " + desc):
                    continue

                jid = item.get("id") or _job_id(title, slug, "lever")
                if jid in seen:
                    continue
                seen.add(str(jid))

                jobs.append(_normalize(
                    title=title,
                    company=slug.replace("-", " ").title(),
                    location=loc_,
                    description=re.sub(r"<[^>]+>", " ", desc),
                    apply_url=link,
                    stipend_str="",
                    stipend_amount=0,
                    board="lever",
                    posted_date="",
                ))

        except Exception as e:
            logger.debug(f"[lever:{slug}] Error: {e}")

    logger.info(f"[lever] {len(jobs)} jobs from {len(LEVER_COMPANIES)} companies")
    return jobs


# ── Aggregate ──────────────────────────────────────────────────────────────────

def fetch_all() -> List[dict]:
    all_jobs: List[dict] = []

    # Each fetch is independent — log failures but don't abort
    fetchers = [
        ("adzuna",          fetch_adzuna),
        ("rss",             fetch_rss),
        ("remoteok",        fetch_remoteok),
        ("hn_hiring",       fetch_hn_hiring),
        ("greenhouse",      fetch_greenhouse),
        ("lever",           fetch_lever),
    ]

    for name, fn in fetchers:
        try:
            results = fn()
            all_jobs.extend(results)
        except Exception as e:
            logger.error(f"[fetcher] Source '{name}' crashed: {e}")

    # Global dedup by ID
    seen, deduped = set(), []
    for job in all_jobs:
        jid = job.get("id", "")
        if jid and jid not in seen:
            seen.add(jid)
            deduped.append(job)

    logger.info(f"[fetcher] Total: {len(deduped)} unique jobs from {len(all_jobs)} raw")
    return deduped
