"""
Pipeline API v2 — exposes each stage as an endpoint for n8n to orchestrate.
Runs on port 5001 (separate from the old Flask API on 5000).
"""
import json
import os
import sys
import logging

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pipeline"))

from flask import Flask, jsonify, request
from dotenv import load_dotenv

load_dotenv()

from pipeline.job_fetcher  import fetch_all
from pipeline.scorer       import score_jobs
from pipeline.cover_letter import generate as gen_cover
from pipeline.email_digest import send_digest
from pipeline.store        import get_seen_ids, mark_seen, today_summary, company_sent_today

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)

PROFILE_PATH = os.path.join(os.path.dirname(__file__), "resume_profile.json")


def _profile():
    with open(PROFILE_PATH) as f:
        return json.load(f)


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/v2/health")
def health():
    return jsonify({"status": "ok", "version": "v2"})


# ── Stage 1: Fetch ────────────────────────────────────────────────────────────

@app.post("/v2/fetch-jobs")
def fetch_jobs():
    """Fetch from Adzuna + RSS. Returns {jobs, count}."""
    jobs = fetch_all()
    log.info("Fetched %d jobs", len(jobs))
    return jsonify({"jobs": jobs, "count": len(jobs)})


# ── Stage 2: Score ────────────────────────────────────────────────────────────

def _filters_threshold() -> int:
    """Read threshold from filters.yaml, fallback to 40."""
    try:
        import yaml
        path = os.path.join(os.path.dirname(__file__), "config", "filters.yaml")
        if os.path.exists(path):
            with open(path) as f:
                cfg = yaml.safe_load(f) or {}
            return int(cfg.get("scoring", {}).get("threshold", 40))
    except Exception:
        pass
    return 40


@app.post("/v2/score-jobs")
def score_jobs_endpoint():
    """
    Body: {jobs: [...], threshold: int (optional)}
    If threshold is omitted or 0, reads from config/filters.yaml.
    Returns: {jobs: [...sorted by score desc, deduped by company...], count}
    """
    data = request.json or {}
    jobs = data.get("jobs", [])

    # Prefer threshold from request body; fall back to filters.yaml
    threshold = data.get("threshold")
    if threshold is None:
        threshold = _filters_threshold()
    else:
        threshold = int(threshold)

    profile  = _profile()
    seen_ids = get_seen_ids()

    scored = score_jobs(jobs, profile, seen_ids, threshold=threshold)

    # Deduplicate by company — keep only top-scoring job per company
    seen_companies: dict = {}
    for job in scored:  # already sorted desc by score
        key = job.get("company", "").lower().strip()
        if key not in seen_companies:
            seen_companies[key] = job
    deduped = list(seen_companies.values())

    if len(deduped) < len(scored):
        log.info("Company dedup: %d → %d unique companies", len(scored), len(deduped))

    log.info("%d / %d jobs above threshold %d (after dedup: %d)",
             len(scored), len(jobs), threshold, len(deduped))
    return jsonify({"jobs": deduped, "count": len(deduped)})


# ── Stage 3: Cover letter (called once per job by n8n loop) ──────────────────

@app.post("/v2/cover-letter")
def cover_letter_endpoint():
    """
    Body: {job: {...}}
    Returns: {cover_letter: str, job_id: str}
    """
    data    = request.json or {}
    job     = data.get("job", {})
    profile = _profile()
    letter  = gen_cover(profile, job)
    log.info("Cover letter generated for: %s @ %s", job.get("title"), job.get("company"))
    return jsonify({"cover_letter": letter, "job_id": job.get("id", "")})


# ── Stage 4: Send digest email ────────────────────────────────────────────────

@app.post("/v2/send-digest")
def send_digest_endpoint():
    """
    Body: {jobs_with_letters: [{job, cover_letter}, ...], stats: {scraped, scored}}
    Returns: {sent: bool, count: int}
    """
    data              = request.json or {}
    jobs_with_letters = data.get("jobs_with_letters", [])
    stats             = data.get("stats", {})

    sent = send_digest(jobs_with_letters, stats)
    log.info("Email digest sent=%s for %d jobs", sent, len(jobs_with_letters))
    return jsonify({"sent": sent, "count": len(jobs_with_letters)})


# ── Stage 5: Mark seen ────────────────────────────────────────────────────────

@app.post("/v2/mark-seen")
def mark_seen_endpoint():
    """
    Body: {jobs: [{...job with score, cover_letter...}, ...]}
    Marks jobs in the seen store so they don't appear in future digests.
    """
    data = request.json or {}
    jobs = data.get("jobs", [])
    for job in jobs:
        mark_seen(
            job,
            digest_sent=job.get("digest_sent", True),
            cover_letter=job.get("cover_letter", ""),
        )
    log.info("Marked %d jobs as seen", len(jobs))
    return jsonify({"marked": len(jobs)})


# ── Utility ───────────────────────────────────────────────────────────────────

@app.get("/v2/today-summary")
def summary():
    return jsonify(today_summary())


if __name__ == "__main__":
    log.info("Pipeline API v2 → http://localhost:5001")
    app.run(host="0.0.0.0", port=5001, debug=False)
