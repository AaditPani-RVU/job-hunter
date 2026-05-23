import re
import os
import time
import random
import hashlib
import yaml
import requests
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from typing import List

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "config.yaml")
with open(CONFIG_PATH) as f:
    CONFIG = yaml.safe_load(f)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _make_id(title: str, company: str, board: str) -> str:
    key = f"{company}-{title}-{board}".lower().strip()
    return hashlib.md5(key.encode()).hexdigest()


def _parse_stipend_amount(text: str) -> int:
    if not text:
        return 0
    text = text.replace(",", "").replace(" ", "")
    nums = re.findall(r"\d+", text)
    return int(nums[0]) if nums else 0


def _relative_to_iso(text: str) -> str:
    text = text.lower().strip()
    now = datetime.now()
    if not text or "just now" in text or "today" in text or "hour" in text:
        return now.isoformat()
    if "yesterday" in text:
        return (now - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)\s*day", text)
    if m:
        return (now - timedelta(days=int(m.group(1)))).isoformat()
    m = re.search(r"(\d+)\s*week", text)
    if m:
        return (now - timedelta(weeks=int(m.group(1)))).isoformat()
    m = re.search(r"(\d+)\s*month", text)
    if m:
        return (now - timedelta(days=int(m.group(1)) * 30)).isoformat()
    return now.isoformat()


# ---------------------------------------------------------------------------
# Internshala scraper
# ---------------------------------------------------------------------------

INTERNSHALA_SLUGS = [
    "machine-learning",
    "artificial-intelligence",
    "python",
    "data-science",
    "deep-learning",
    "backend-development",
    "computer-vision",
]


def _scrape_internshala() -> List[dict]:
    jobs, seen = [], set()
    base = "https://internshala.com"

    for slug in INTERNSHALA_SLUGS:
        url = f"{base}/internships/{slug}-internship/"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "lxml")

            cards = (
                soup.select(".individual_internship")
                or soup.select("[data-internship-id]")
            )

            for card in cards:
                try:
                    title_el = card.select_one(".profile a, h3 a, .job-internship-name")
                    if not title_el:
                        continue
                    title = title_el.get_text(strip=True)
                    # Internshala sometimes prefixes cards with "Hiring: "
                    title = re.sub(r"^hiring:\s*", "", title, flags=re.IGNORECASE).strip()

                    company_el = card.select_one(".company_name a, .company_name")
                    company = company_el.get_text(strip=True) if company_el else "Unknown"
                    # Strip junk that sometimes bleeds in
                    company = re.sub(r"actively hiring.*", "", company, flags=re.IGNORECASE).strip()
                    if title.lower() in company.lower():
                        company = company.lower().replace(title.lower(), "").strip(" -|/").title()
                    company = company[:60]

                    loc_el = card.select_one(".location_link, [class*='location']")
                    location = loc_el.get_text(strip=True) if loc_el else "India"

                    stip_el = card.select_one(".stipend, [class*='stipend']")
                    stipend_text = stip_el.get_text(strip=True) if stip_el else ""

                    # Get internship ID and build the detail URL
                    iid = card.get("data-internship-id", "")
                    href = (
                        (card.select_one("a[href*='/internship/detail']") or {}).get("href", "")
                        or title_el.get("href", "")
                        or (card.select_one(".view_detail_button") or {}).get("href", "")
                    )
                    if iid and not href:
                        href = f"/internship/detail/{iid}"
                    apply_url = href if href.startswith("http") else (base + href if href else base)

                    date_el = card.select_one(".status-inactive, [class*='date'], [class*='posted']")
                    posted_date = _relative_to_iso(date_el.get_text(strip=True) if date_el else "")

                    job_id = _make_id(title, company, "internshala")
                    if job_id in seen:
                        continue
                    seen.add(job_id)

                    jobs.append({
                        "id": job_id,
                        "title": title,
                        "company": company,
                        "location": location,
                        "stipend": stipend_text,
                        "stipend_amount": _parse_stipend_amount(stipend_text),
                        "apply_url": apply_url,
                        "board": "internshala",
                        "easy_apply": True,
                        "posted_date": posted_date,
                        "description": f"{title} internship at {company}. Location: {location}. Stipend: {stipend_text}.",
                    })
                except Exception:
                    continue

            time.sleep(random.uniform(2.0, 4.0))

        except Exception as e:
            print(f"[internshala] Error on slug '{slug}': {e}")

    return jobs


# ---------------------------------------------------------------------------
# LinkedIn guest API scraper (no auth needed for listing)
# ---------------------------------------------------------------------------

LI_GUEST = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
LI_KEYWORDS = [
    "machine learning intern",
    "AI ML intern India",
    "python developer intern",
    "deep learning intern",
    "AI research intern",
]


def _scrape_linkedin() -> List[dict]:
    jobs, seen = [], set()

    for keyword in LI_KEYWORDS:
        try:
            params = {
                "keywords": keyword,
                "location": "India",
                "start": 0,
                "count": 25,
                "sortBy": "DD",
                "f_JT": "I",    # Internship job type
                "f_TP": "1,2",  # Past 24h + past week
            }
            resp = requests.get(
                LI_GUEST,
                params=params,
                headers={**HEADERS, "Referer": "https://www.linkedin.com/"},
                timeout=15,
            )
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            cards = soup.select(".base-search-card, .job-search-card")

            for card in cards:
                try:
                    title_el = card.select_one(".base-search-card__title, h3")
                    if not title_el:
                        continue
                    title = title_el.get_text(strip=True)

                    co_el = card.select_one(".base-search-card__subtitle, h4")
                    company = co_el.get_text(strip=True) if co_el else "Unknown"

                    loc_el = card.select_one(
                        ".job-search-card__location, .base-search-card__metadata span"
                    )
                    location = loc_el.get_text(strip=True) if loc_el else "India"

                    # Posted date
                    posted_date = datetime.now().isoformat()
                    time_el = card.select_one("time, .job-search-card__listdate")
                    if time_el:
                        dt = time_el.get("datetime")
                        if dt:
                            try:
                                posted_date = datetime.fromisoformat(dt.replace("Z", "+00:00")).isoformat()
                            except Exception:
                                posted_date = _relative_to_iso(time_el.get_text(strip=True))
                        else:
                            posted_date = _relative_to_iso(time_el.get_text(strip=True))

                    link_el = card.select_one("a.base-card__full-link, a[href*='/jobs/view/']")
                    apply_url = link_el.get("href", "").split("?")[0] if link_el else ""

                    # Job ID from URN attribute
                    urn = card.get("data-entity-urn", "")
                    job_id = f"li_{urn.split(':')[-1]}" if urn else _make_id(title, company, "linkedin")

                    easy_apply = bool(
                        card.select_one(".job-search-card__easy-apply-icon, [class*='easy-apply']")
                    )

                    if job_id in seen:
                        continue
                    seen.add(job_id)

                    jobs.append({
                        "id": job_id,
                        "title": title,
                        "company": company,
                        "location": location,
                        "stipend": "",
                        "stipend_amount": 0,
                        "apply_url": apply_url,
                        "board": "linkedin",
                        "easy_apply": easy_apply,
                        "posted_date": posted_date,
                        "description": f"{title} at {company}. Location: {location}.",
                    })
                except Exception:
                    continue

            time.sleep(random.uniform(3.0, 6.0))

        except Exception as e:
            print(f"[linkedin] Error on keyword '{keyword}': {e}")

    return jobs


# ---------------------------------------------------------------------------
# Unified scraper
# ---------------------------------------------------------------------------

class JobScraper:
    def scrape(self, keywords: list = None) -> List[dict]:
        print("[scraper] Scraping Internshala...")
        is_jobs = _scrape_internshala()
        print(f"[scraper]   → {len(is_jobs)} jobs from Internshala")

        print("[scraper] Scraping LinkedIn...")
        li_jobs = _scrape_linkedin()
        print(f"[scraper]   → {len(li_jobs)} jobs from LinkedIn")

        all_jobs = is_jobs + li_jobs
        print(f"[scraper] Total: {len(all_jobs)} jobs scraped")
        return all_jobs
