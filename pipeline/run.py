"""
Main pipeline entry point.
Run manually: python pipeline/run.py
Or call POST /run-pipeline-v2 from the Flask API / n8n HTTP node.
"""
import json
import logging
import logging.handlers
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

# ── Logging setup (must be before pipeline imports) ───────────────────────────
LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.handlers.RotatingFileHandler(
            os.path.join(LOG_DIR, "pipeline.log"),
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        ),
    ],
)

logger = logging.getLogger("pipeline")

from job_fetcher  import fetch_all
from scorer       import score_jobs
from cover_letter import generate as gen_cover
from email_digest import send_digest
from store        import get_seen_ids, mark_seen, today_summary, company_sent_today

ROOT         = os.path.join(os.path.dirname(__file__), "..")
PROFILE_PATH = os.path.join(ROOT, "resume_profile.json")


def _load_config() -> dict:
    try:
        import yaml
        path = os.path.join(ROOT, "config", "filters.yaml")
        if os.path.exists(path):
            with open(path) as f:
                return yaml.safe_load(f) or {}
    except Exception:
        pass
    return {}


def run():
    logger.info("=" * 55)
    logger.info("  Job Hunter Pipeline — Starting")
    logger.info("=" * 55)

    cfg = _load_config()
    scoring_cfg = cfg.get("scoring", {})

    MAX_COVER_LETTERS = int(
        scoring_cfg.get("max_cover_letters_per_day")
        or os.getenv("MAX_COVER_LETTERS_PER_DAY", "10")
    )
    SCORE_THRESHOLD = int(
        scoring_cfg.get("threshold")
        or os.getenv("SCORE_THRESHOLD", "50")
    )

    # Load profile
    if not os.path.exists(PROFILE_PATH):
        logger.error(
            "resume_profile.json not found. "
            "Run: python scripts/onboard.py"
        )
        return {"status": "error", "reason": "profile missing"}

    with open(PROFILE_PATH) as f:
        profile = json.load(f)

    # Warn if still using example profile
    if "_instructions" in profile or profile.get("personal", {}).get("name") == "Your Full Name":
        logger.warning(
            "resume_profile.json still has placeholder values. "
            "Run: python scripts/onboard.py"
        )

    logger.info(f"Profile: {profile['personal']['name']}")

    # Load seen IDs
    seen_ids = get_seen_ids()
    logger.info(f"{len(seen_ids)} jobs already seen (dedup)")

    # Fetch from all enabled sources
    raw_jobs = fetch_all()
    logger.info(f"Fetched {len(raw_jobs)} raw jobs")

    if not raw_jobs:
        logger.warning("No jobs fetched — check API keys and source settings in config/filters.yaml")
        return {"status": "no_jobs", "scraped": 0, "scored": 0, "sent_to_email": 0}

    # Score (hard filter + Groq LLM)
    scored = score_jobs(raw_jobs, profile, seen_ids, threshold=SCORE_THRESHOLD)
    logger.info(f"{len(scored)} jobs above threshold {SCORE_THRESHOLD}")

    if not scored:
        logger.info("No jobs above threshold — adjusting? Try lowering 'threshold' in config/filters.yaml")
        return {"status": "no_matches", "scraped": len(raw_jobs), "scored": 0, "sent_to_email": 0}

    # Deduplicate scored jobs by company — keep only highest-scoring job per company
    seen_companies: dict = {}
    for job in scored:
        company = job.get("company", "").lower().strip()
        if company not in seen_companies:
            seen_companies[company] = job
        # else: already have a higher-scored job from this company (list is sorted desc)

    deduped_scored = list(seen_companies.values())
    if len(deduped_scored) < len(scored):
        logger.info(
            f"Company dedup: {len(scored)} → {len(deduped_scored)} unique companies"
        )

    # Generate cover letters for top N — skip companies already emailed today
    top = deduped_scored[:MAX_COVER_LETTERS]
    jobs_with_letters = []

    for job in top:
        company = job.get("company", "")
        if company_sent_today(company):
            logger.info(f"Already emailed {company} today — skipping")
            mark_seen(job, digest_sent=False)
            continue

        logger.info(f"Generating cover letter: {job['title']} @ {company} (score {job['score']})")
        cl = gen_cover(profile, job)
        jobs_with_letters.append({"job": job, "cover_letter": cl})
        mark_seen(job, digest_sent=True, cover_letter=cl)

    # Mark all other scored jobs as seen (visible in dashboard, not in digest)
    emailed_ids = {j["job"]["id"] for j in jobs_with_letters}
    for job in scored:
        if job["id"] not in emailed_ids:
            mark_seen(job, digest_sent=False)

    stats = {
        "scraped":        len(raw_jobs),
        "scored":         len(scored),
        "sent_to_email":  len(jobs_with_letters),
    }

    if jobs_with_letters:
        sent = send_digest(jobs_with_letters, stats)
        if sent:
            logger.info(f"Email digest sent with {len(jobs_with_letters)} jobs")
        else:
            logger.info("Email not configured — digest skipped (set GMAIL_ADDRESS in .env)")
    else:
        logger.info("No cover letters generated — no digest sent")

    summary = today_summary()
    logger.info(f"Done. {summary['count']} jobs processed today.")
    logger.info("=" * 55)
    return {"status": "success", **stats}


if __name__ == "__main__":
    run()
