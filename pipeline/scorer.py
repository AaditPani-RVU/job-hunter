"""
Two-stage scoring:
1. Hard filter  — dealbreakers, blacklist, experience check, duplicates
2. Groq score   — structured LLM call returns 0-100 + sub-scores + reasoning

Filters are loaded from config/filters.yaml; hardcoded lists are fallbacks.
"""
import os
import json
import re
import logging
from typing import List
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_groq_client = None


def _get_groq() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=os.getenv("GROQ_API_KEY", ""))
    return _groq_client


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
_FILTER_CFG = _FILTERS.get("filters", {})

DEALBREAKERS = _FILTER_CFG.get("dealbreaker_keywords") or [
    "us work authorization", "us citizen", "green card", "security clearance",
    "5+ years", "5 years experience", "senior", "lead engineer", "manager",
    "unpaid", "no stipend",
]

TITLE_BLACKLIST = _FILTER_CFG.get("title_blacklist") or [
    "html", "css", "wordpress", "c#", ".net", "angular", "react native",
    "flutter", "ios developer", "android developer", "graphic design",
    "ui/ux designer", "video edit", "content writ", "social media manager",
    "seo specialist", "sales intern", "hr intern", "accounting", "law intern",
]

COMPANY_BLACKLIST = [c.lower() for c in _FILTER_CFG.get("company_blacklist", [])]

MIN_STIPEND = _FILTER_CFG.get("min_stipend_inr", 0)
REJECT_OVEREXP = _FILTER_CFG.get("reject_excessive_experience", True)
MAX_EXP_YEARS  = _FILTER_CFG.get("max_acceptable_years_experience", 2)


SCORE_PROMPT = """You are scoring an internship listing against a candidate profile.
Return ONLY valid JSON — no markdown, no explanation outside the JSON.

Candidate profile:
{profile_summary}

Job:
Title: {title}
Company: {company}
Location: {location}
Description: {description}

Score this job 0-100 where:
- 80-100: Excellent match (core domain, right seniority, relevant tech stack)
- 60-79:  Good match (adjacent domain, transferable skills)
- 40-59:  Weak match (some skill overlap but different focus)
- 0-39:   Poor match (wrong domain, wrong seniority, dealbreaker present)

Return JSON:
{{
  "score": <integer 0-100>,
  "reason": "<one sentence why>",
  "best_project": "<which of the candidate's projects is most relevant, or 'none'>",
  "missing": "<key skill or requirement the candidate lacks, or 'none'>",
  "skill_fit": <integer 0-100>,
  "location_fit": <integer 0-100>,
  "seniority_fit": <integer 0-100>
}}"""


def _hard_filter(job: dict, seen_ids: set) -> tuple:
    """Returns (passes: bool, reason: str)."""
    jid = job.get("id", "")
    if jid in seen_ids:
        return False, "duplicate"

    title   = job.get("title", "").lower()
    company = job.get("company", "").lower()
    desc    = (job.get("description", "") or "").lower()
    text    = title + " " + desc

    # Company blacklist
    if any(b in company for b in COMPANY_BLACKLIST):
        return False, f"company blacklisted"

    # Title blacklist
    for kw in TITLE_BLACKLIST:
        if kw in title:
            return False, f"blacklisted title: {kw}"

    # Dealbreaker keywords in full text
    for kw in DEALBREAKERS:
        if kw in text:
            return False, f"dealbreaker: {kw}"

    # Stipend check (only when amount is known AND non-zero)
    stip = job.get("stipend_amount", 0)
    if stip and stip > 0 and MIN_STIPEND > 0 and stip < MIN_STIPEND:
        return False, f"stipend ₹{stip:,} below minimum ₹{MIN_STIPEND:,}"

    # Experience year check
    if REJECT_OVEREXP:
        threshold = MAX_EXP_YEARS + 1
        patterns = [
            rf'\b([{threshold}-9]|\d{{2,}})\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)\b',
            rf'\b(?:minimum|min|at\s+least)\s+([{threshold}-9]|\d{{2,}})\s+years?\b',
        ]
        for pat in patterns:
            if re.search(pat, text):
                return False, f"requires {threshold}+ years experience"

    return True, ""


def _profile_summary(profile: dict) -> str:
    skills_sections = profile.get("skills", {})
    all_skills = []
    for v in skills_sections.values():
        if isinstance(v, list):
            all_skills.extend(v)

    projects = "; ".join(
        f"{p['name']} ({p.get('tagline', '')})"
        for p in profile.get("projects", [])[:5]
    )
    targets = ", ".join(profile.get("target", {}).get("priority_domains", [])[:4])
    edu = profile.get("education", {})
    name = profile.get("personal", {}).get("name", "Candidate")

    return (
        f"{name} — {edu.get('degree', 'CS student')}, {edu.get('institution', '')}, "
        f"Year {edu.get('current_year', 3)}. "
        f"Target roles: {targets}. "
        f"Key skills: {', '.join(all_skills[:15])}. "
        f"Projects: {projects}."
    )


def _deterministic_score(job: dict, profile: dict) -> int:
    """Fast keyword-match score used when Groq is unavailable or as pre-filter."""
    skills_sections = profile.get("skills", {})
    all_skills = []
    for v in skills_sections.values():
        if isinstance(v, list):
            all_skills.extend(v)

    strong = profile.get("scoring_hints", {}).get("strong_match_signals", [])
    weak   = profile.get("scoring_hints", {}).get("weak_match_signals", [])

    text  = (job.get("title", "") + " " + (job.get("description", "") or "")).lower()
    score = 30  # base

    skill_hits = sum(1 for s in all_skills if s.lower() in text)
    score += min(skill_hits * 4, 30)

    strong_hits = sum(1 for s in strong if s.lower() in text)
    score += min(strong_hits * 5, 25)

    weak_hits = sum(1 for s in weak if s.lower() in text)
    score -= min(weak_hits * 5, 15)

    return max(0, min(100, score))


def score_jobs(jobs: List[dict], profile: dict, seen_ids: set,
               threshold: int = 50) -> List[dict]:
    summary = _profile_summary(profile)
    scored  = []
    hard_rejected = 0

    for job in jobs:
        passes, reason = _hard_filter(job, seen_ids)
        if not passes:
            logger.debug(f"[scorer] REJECT '{job.get('title','?')}' — {reason}")
            hard_rejected += 1
            continue

        # Try Groq LLM scoring; fall back to deterministic on failure
        try:
            resp = _get_groq().chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{
                    "role": "user",
                    "content": SCORE_PROMPT.format(
                        profile_summary=summary,
                        title=job["title"],
                        company=job["company"],
                        location=job.get("location", ""),
                        description=(job.get("description", "") or "")[:800],
                    )
                }],
                max_tokens=250,
                temperature=0.1,
            )
            raw = resp.choices[0].message.content.strip()
            raw = re.sub(r"^```[a-z]*\n?", "", raw).rstrip("```").strip()
            result = json.loads(raw)

            job["score"]        = result.get("score", 0)
            job["score_reason"] = result.get("reason", "")
            job["best_project"] = result.get("best_project", "")
            job["missing"]      = result.get("missing", "")
            job["skill_fit"]    = result.get("skill_fit", 0)
            job["location_fit"] = result.get("location_fit", 0)
            job["seniority_fit"] = result.get("seniority_fit", 0)
            job["score_source"] = "llm"

        except json.JSONDecodeError as e:
            logger.warning(f"[scorer] JSON parse error for '{job['title']}': {e} — using deterministic")
            job["score"] = _deterministic_score(job, profile)
            job["score_reason"] = "deterministic fallback (LLM returned invalid JSON)"
            job["score_source"] = "deterministic"
        except Exception as e:
            logger.warning(f"[scorer] LLM error for '{job['title']}': {e} — using deterministic")
            job["score"] = _deterministic_score(job, profile)
            job["score_reason"] = "deterministic fallback (LLM unavailable)"
            job["score_source"] = "deterministic"

        if job["score"] >= threshold:
            scored.append(job)
        else:
            logger.debug(f"[scorer] BELOW threshold ({job['score']}) '{job['title']}'")

    scored.sort(key=lambda x: x["score"], reverse=True)
    logger.info(
        f"[scorer] {len(scored)} above threshold {threshold} "
        f"(hard-rejected: {hard_rejected}, below-threshold: {len(jobs) - hard_rejected - len(scored)})"
    )
    return scored
