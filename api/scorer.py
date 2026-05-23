import re
import os
import yaml
from datetime import datetime, timedelta
from typing import List

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "config.yaml")
with open(CONFIG_PATH) as f:
    CONFIG = yaml.safe_load(f)


def _tokenize(text: str) -> str:
    return text.lower()


def _skill_matches(skill: str, text: str) -> bool:
    # Use word-boundary matching for short tokens (e.g. "c", "ml", "ai")
    # to avoid "c" matching inside "machine", "location" etc.
    if len(skill) <= 2:
        return bool(re.search(r"\b" + re.escape(skill) + r"\b", text))
    return skill in text


def score_job(job: dict, profile: dict) -> float:
    jd = _tokenize(f"{job.get('title', '')} {job.get('description', '')}")

    # 1. Skill match (40%)
    # Normalise by 5: 5+ skill hits = perfect. Uses word-boundary match for short tokens.
    skills = [s.lower() for s in profile.get("skills", [])]
    matched = sum(1 for s in skills if _skill_matches(s, jd))
    skill_score = min(matched / 5 * 100, 100)

    # 2. Project domain boost (30%)
    # Normalise by 3: if 3+ project-domain keywords appear in the JD, full boost.
    project_score = 0.0
    for project in profile.get("projects", []):
        kws = [k.lower() for k in project.get("keywords", [])]
        hits = sum(1 for k in kws if k in jd)
        if hits > 0:
            project_score = max(project_score, min(hits / 3 * 100, 100))

    # 3. Title relevance (20%)
    # Normalise by 2: matching 2+ title keywords is excellent.
    title = job.get("title", "").lower()
    title_kws = ["intern", "machine learning", "ai", "ml", "python", "deep learning",
                 "data science", "research", "backend", "llm", "generative", "agentic"]
    title_hits = sum(1 for kw in title_kws if kw in title)
    title_score = min(title_hits / 2 * 100, 100)

    # 4. Freshness (10%)
    freshness = 100.0
    posted = job.get("posted_date")
    if posted:
        try:
            days_old = (datetime.now() - datetime.fromisoformat(posted)).days
            if days_old > 7:
                freshness = max(0.0, 100 - (days_old - 7) * 15)
        except Exception:
            pass

    total = (
        skill_score * 0.40
        + project_score * 0.30
        + title_score * 0.20
        + freshness * 0.10
    )
    return round(total, 1)


class JobScorer:
    def __init__(self):
        self.threshold = CONFIG["scoring"]["threshold"]
        self.max_age_days = CONFIG["search"]["max_age_days"]
        self.min_stipend = int(os.getenv("MIN_STIPEND_INR", str(CONFIG["filters"]["min_stipend_inr"])))

    def score(self, jobs: List[dict], profile: dict) -> List[dict]:
        scored = []
        for job in jobs:
            if not self._passes_filters(job):
                continue
            job["score"] = score_job(job, profile)
            if job["score"] >= self.threshold:
                scored.append(job)

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored

    # Roles that are definitively outside Aadit's domain — block regardless of score
    TITLE_BLACKLIST = [
        "html", "css", "wordpress", "c#", "django", "angular", "react native",
        "flutter", "ios", "android", "graphic design", "ui/ux", "video edit",
        "content writ", "social media", "seo", "marketing", "sales", "hr ",
        "human resource", "accounting", "finance intern", "law intern",
    ]

    def _passes_filters(self, job: dict) -> bool:
        title = job.get("title", "").lower()
        desc = job.get("description", "").lower()

        # Hard block: roles outside Aadit's domain
        if any(kw in title for kw in self.TITLE_BLACKLIST):
            return False

        # Freshness
        posted = job.get("posted_date")
        if posted:
            try:
                if (datetime.now() - datetime.fromisoformat(posted)).days > self.max_age_days:
                    return False
            except Exception:
                pass

        # Stipend floor (only if stipend info is available and > 0)
        stipend_amt = job.get("stipend_amount", 0)
        if stipend_amt and 0 < stipend_amt < self.min_stipend:
            return False

        # Internship-only: Internshala is always internships; for LinkedIn check title
        if job.get("board") != "internshala":
            if not any(kw in title for kw in ["intern", "apprentice", "trainee", "fellowship", "co-op"]):
                return False

        return True
