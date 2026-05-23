import os
import sys
import logging
import requests as req
from flask import Flask, jsonify, request
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(__file__))

from resume_parser import ResumeParser
from job_scraper import JobScraper
from scorer import JobScorer
from cover_letter import CoverLetterGenerator
from apply_bot import ApplyBot
from tracker import ApplicationTracker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

app = Flask(__name__)

RESUME_PATH = os.getenv(
    "RESUME_PATH",
    os.path.join(os.path.dirname(__file__), "..", "resume", "AaditPani_Resume-1.pdf"),
)
TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.getenv("TELEGRAM_CHAT_ID", "")
DAILY_LIMIT = int(os.getenv("DAILY_APPLY_LIMIT", "15"))

# Initialise once at startup
_parser = ResumeParser()
_scraper = JobScraper()
_scorer = JobScorer()
_cover = CoverLetterGenerator()
_tracker = ApplicationTracker()


def _telegram(msg: str):
    if not TG_TOKEN or not TG_CHAT:
        return
    try:
        req.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT, "text": msg, "parse_mode": "HTML"},
            timeout=10,
        )
    except Exception as e:
        log.warning("Telegram send failed: %s", e)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return jsonify({"status": "ok", "dry_run": os.getenv("DRY_RUN", "true")})


@app.post("/parse-resume")
def parse_resume():
    force = (request.json or {}).get("force", False)
    profile = _parser.parse(RESUME_PATH) if force else _parser.get_cached_profile()
    return jsonify(profile)


@app.post("/scrape-jobs")
def scrape_jobs():
    jobs = _scraper.scrape()
    return jsonify({"jobs": jobs, "count": len(jobs)})


@app.post("/score-jobs")
def score_jobs():
    data = request.json or {}
    profile = _parser.get_cached_profile()
    scored = _scorer.score(data.get("jobs", []), profile)
    return jsonify({"jobs": scored, "count": len(scored)})


@app.post("/generate-cover-letter")
def gen_cover():
    data = request.json or {}
    letter = _cover.generate(_parser.get_cached_profile(), data.get("job", {}))
    return jsonify({"cover_letter": letter})


@app.post("/apply")
def apply_endpoint():
    data = request.json or {}
    job = data.get("job", {})
    cl = data.get("cover_letter", "")

    if _tracker.is_applied(job.get("id", "")):
        return jsonify({"status": "skipped", "reason": "already_applied"})

    bot = ApplyBot()
    result = bot.apply(job, cl)

    if result.get("success"):
        _tracker.mark_applied(job, cl, dry_run=result.get("dry_run", False))

    return jsonify(result)


@app.get("/daily-summary")
def daily_summary():
    return jsonify(_tracker.get_today_summary())


@app.post("/run-pipeline")
def run_pipeline():
    """Full daily pipeline — called by n8n once per day."""
    log.info("=== Daily job hunt pipeline starting ===")
    try:
        profile = _parser.get_cached_profile()
        log.info("Profile: %s", profile.get("name"))

        raw = _scraper.scrape()
        log.info("Scraped %d raw jobs", len(raw))

        scored = _scorer.score(raw, profile)
        log.info("%d jobs above threshold", len(scored))

        applied, skipped, failed, manual = [], [], [], []
        bot = ApplyBot()

        for job in scored[:DAILY_LIMIT]:
            if _tracker.is_applied(job["id"]):
                skipped.append(job["title"])
                continue

            cl = _cover.generate(profile, job)
            result = bot.apply(job, cl)
            dry = result.get("dry_run", False)
            tag = "[DRY]" if dry else "[LIVE]"

            if result.get("success"):
                _tracker.mark_applied(job, cl, dry_run=dry)
                applied.append(f"{tag} {job['title']} @ {job['company']} (score {job['score']})")
                log.info("%s Applied: %s @ %s", tag, job["title"], job["company"])
            elif result.get("manual_url") or "no automated apply" in result.get("error", "").lower():
                # Good match but needs manual apply — send URL instead of marking as failure
                url = result.get("manual_url") or job.get("apply_url", "")
                manual.append({"title": job["title"], "company": job["company"],
                               "score": job["score"], "url": url, "cover_letter": cl})
                _tracker.mark_applied(job, cl, dry_run=True)  # track to avoid re-processing
                log.info("Manual apply needed: %s @ %s → %s", job["title"], job["company"], url)
            else:
                err = result.get("error", "unknown")
                failed.append(f"{job['title']} @ {job['company']}: {err}")
                log.warning("Failed: %s — %s", job["title"], err)

        dry_mode = os.getenv("DRY_RUN", "true").lower() == "true"
        mode = "DRY RUN" if dry_mode else "LIVE"

        tg = (
            f"<b>Job Hunter [{mode}]</b>\n\n"
            f"Scraped: {len(raw)}  |  Above threshold: {len(scored)}\n"
            f"Applied: {len(applied)}  |  Manual needed: {len(manual)}  |  Skipped: {len(skipped)}  |  Failed: {len(failed)}\n"
        )
        if applied:
            tg += "\n<b>Applied:</b>\n" + "\n".join(f"  • {a}" for a in applied[:10])
            if len(applied) > 10:
                tg += f"\n  ...and {len(applied) - 10} more"
        if manual:
            tg += "\n\n<b>Apply manually — tap link, cover letter below:</b>\n"
            for m in manual[:5]:
                tg += f"\n  <b>{m['title']} @ {m['company']}</b> (score {m['score']})\n"
                tg += f"  {m['url']}\n"
                tg += f"  <i>{m['cover_letter'][:200]}...</i>\n"
        if failed:
            tg += "\n\n<b>Failed:</b>\n" + "\n".join(f"  • {f}" for f in failed[:5])

        _telegram(tg)
        log.info("=== Pipeline done: %d applied, %d failed ===", len(applied), len(failed))

        return jsonify({
            "status": "success",
            "scraped": len(raw),
            "above_threshold": len(scored),
            "applied": len(applied),
            "manual_apply": len(manual),
            "skipped_duplicates": len(skipped),
            "failed": len(failed),
            "applied_list": applied,
            "manual_list": [f"{m['title']} @ {m['company']}: {m['url']}" for m in manual],
            "failed_list": failed,
        })

    except Exception as e:
        log.error("Pipeline error: %s", e, exc_info=True)
        _telegram(f"Job Hunter pipeline error: {e}")
        return jsonify({"status": "error", "error": str(e)}), 500


if __name__ == "__main__":
    log.info("Parsing/caching resume on startup...")
    _parser.parse(RESUME_PATH)
    log.info("API ready → http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
