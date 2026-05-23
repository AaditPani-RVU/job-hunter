"""
Job Hunter — Onboarding Wizard
Builds your resume_profile.json and config/filters.yaml interactively.

Usage:
  python scripts/onboard.py                    # manual setup
  python scripts/onboard.py --resume path.pdf  # parse PDF first, then fill gaps
"""
import os
import sys
import json
import argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT, ".env"))

GREEN  = "\033[92m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
RESET  = "\033[0m"


def header(title, step=None):
    bar = "─" * 55
    print(f"\n{bar}")
    if step:
        print(f"{BOLD} {step}{RESET}")
    print(f"{BOLD} {title}{RESET}")
    print(bar)


def ask(prompt, default=None, required=False):
    hint = f" {DIM}[{default}]{RESET}" if default else ""
    while True:
        val = input(f"  {CYAN}?{RESET}  {prompt}{hint}: ").strip()
        if not val and default is not None:
            return default
        if not val and required:
            print(f"  {YELLOW}This field is required.{RESET}")
            continue
        return val


def ask_list(prompt, default=None):
    hint = f" {DIM}[{', '.join(default)}]{RESET}" if default else " (comma-separated)"
    val = input(f"  {CYAN}?{RESET}  {prompt}{hint}: ").strip()
    if not val and default:
        return default
    if not val:
        return []
    return [x.strip() for x in val.split(",") if x.strip()]


def ask_yn(prompt, default=True):
    hint = "Y/n" if default else "y/N"
    val = input(f"  {CYAN}?{RESET}  {prompt} [{hint}]: ").strip().lower()
    if not val:
        return default
    return val in ("y", "yes")


def ok(msg): print(f"  {GREEN}✓{RESET}  {msg}")
def info(msg): print(f"  {CYAN}→{RESET}  {msg}")
def warn(msg): print(f"  {YELLOW}!{RESET}  {msg}")


# ── PDF Parsing ───────────────────────────────────────────────────────────────

def extract_resume_text(pdf_path: str) -> str:
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        return "\n".join(text_parts)
    except ImportError:
        warn("pdfplumber not installed — run: pip install pdfplumber")
        return ""
    except Exception as e:
        warn(f"Could not read PDF: {e}")
        return ""


def parse_resume_with_groq(text: str) -> dict:
    groq_key = os.getenv("GROQ_API_KEY", "")
    if not groq_key or "your_" in groq_key:
        warn("GROQ_API_KEY not set — skipping AI extraction. Fill in manually.")
        return {}

    info("Sending resume to Groq for extraction...")
    try:
        from groq import Groq
        client = Groq(api_key=groq_key)

        prompt = f"""Extract structured information from this resume. Return ONLY valid JSON, no markdown.

JSON schema:
{{
  "name": "string",
  "email": "string",
  "phone": "string",
  "location": "string (city, country)",
  "linkedin": "string (url or username)",
  "github": "string (url or username)",
  "degree": "string",
  "institution": "string",
  "gpa": "string",
  "graduation_year": "string (YYYY-MM format)",
  "current_year": "integer (year of study, e.g. 3)",
  "skills_languages": ["list", "of", "programming", "languages"],
  "skills_frameworks": ["frameworks", "and", "tools"],
  "skills_ml": ["ml", "and", "ai", "skills"],
  "projects": [
    {{
      "name": "string",
      "tagline": "one-line description",
      "description": "detailed description",
      "keywords": ["relevant", "keywords"],
      "impact": "concrete result or achievement"
    }}
  ],
  "experience": [
    {{
      "company": "string",
      "role": "string",
      "start": "YYYY-MM",
      "end": "YYYY-MM or present",
      "highlights": ["list of achievements"]
    }}
  ],
  "publications": [
    {{"title": "string", "venue": "string", "status": "accepted/published/submitted"}}
  ]
}}

Resume text:
{text[:4000]}

Return only the JSON object."""

        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.1,
        )
        raw = resp.choices[0].message.content.strip()
        # Strip markdown fences
        import re
        raw = re.sub(r"^```[a-z]*\n?", "", raw).rstrip("```").strip()
        return json.loads(raw)
    except Exception as e:
        warn(f"Groq extraction failed: {e}")
        return {}


# ── Profile Builder ───────────────────────────────────────────────────────────

def build_profile(extracted: dict) -> dict:
    header("Personal Information", "Step 1/4")
    info("Press Enter to keep the suggested value in [brackets].\n")

    name  = ask("Full name", extracted.get("name", ""))
    email = ask("Email address", extracted.get("email", ""))
    phone = ask("Phone number (with country code)", extracted.get("phone", ""))
    loc   = ask("Location (city, country)", extracted.get("location", ""))
    li    = ask("LinkedIn URL or username", extracted.get("linkedin", ""))
    gh    = ask("GitHub URL or username", extracted.get("github", ""))

    header("Education", "Step 2/4")
    degree  = ask("Degree & major", extracted.get("degree", ""))
    school  = ask("Institution", extracted.get("institution", ""))
    gpa     = ask("GPA", extracted.get("gpa", ""))
    grad    = ask("Graduation date (YYYY-MM)", extracted.get("graduation_year", ""))
    yr_str  = ask("Current year of study (e.g. 3)", str(extracted.get("current_year", "")))
    try:
        current_year = int(yr_str) if yr_str else 3
    except ValueError:
        current_year = 3

    header("Skills", "Step 3/4")
    info("Review the extracted skills or add your own.")

    langs      = ask_list("Programming languages", extracted.get("skills_languages") or ["Python"])
    frameworks = ask_list("Frameworks & tools", extracted.get("skills_frameworks") or ["Flask", "Docker", "Git"])
    ml_skills  = ask_list("ML/AI skills", extracted.get("skills_ml") or ["PyTorch", "LLM pipelines"])

    header("Target Roles & Preferences", "Step 4/4")
    min_stip = ask("Minimum monthly stipend (INR, 0 = any)", "5000")
    try:
        min_stip_int = int(min_stip)
    except ValueError:
        min_stip_int = 5000

    domains_default = ["Python Backend", "Machine Learning", "AI/ML Engineering", "Data Science"]
    domains = ask_list("Priority domains (what kind of roles do you want?)", domains_default)

    # Projects from extracted data
    projects = extracted.get("projects", [])
    if projects:
        ok(f"Extracted {len(projects)} project(s) from resume")
        for p in projects:
            print(f"      • {p.get('name')}: {p.get('tagline','')}")
        if not ask_yn("Keep these projects?"):
            projects = []

    if not projects:
        info("Add your projects (press Enter with empty name when done).")
        projects = []
        while True:
            pname = ask("Project name (or press Enter to finish)", "")
            if not pname:
                break
            tagline = ask("One-line description", "")
            impact  = ask("Impact / achievement", "")
            kws     = ask_list("Keywords (technologies, domain)")
            projects.append({
                "name": pname,
                "tagline": tagline,
                "description": tagline,
                "keywords": kws,
                "impact": impact,
            })

    experience = extracted.get("experience", [])
    if experience:
        ok(f"Extracted {len(experience)} experience entry(ies)")

    publications = extracted.get("publications", [])

    # Build profile dict
    profile = {
        "personal": {
            "name": name,
            "email": email,
            "phone": phone,
            "location": loc,
            "work_authorization": "Indian citizen — authorized to work in India only. Not eligible for US/EU roles requiring local authorization.",
            "linkedin": li,
            "github": gh,
        },
        "education": {
            "degree": degree,
            "institution": school,
            "gpa": gpa,
            "start": "",
            "graduation": grad,
            "current_year": current_year,
            "entering_year": current_year + 1,
        },
        "target": {
            "role_types": ["internship"],
            "duration_months": [2, 3, 6],
            "locations": ["remote", loc.split(",")[0].strip() if "," in loc else loc, "India"],
            "exclude_locations": ["United States", "USAJOBS", "requires US work authorization"],
            "priority_domains": domains,
            "avoid_domains": [
                "web frontend (HTML/CSS/React only)", "mobile (iOS/Android/Flutter)",
                "C# / .NET", "WordPress / CMS", "graphic design", "content writing",
                "marketing", "sales",
            ],
            "min_stipend_inr": min_stip_int,
            "unpaid_acceptable": False,
        },
        "skills": {
            "languages": langs,
            "frameworks": frameworks,
            "ml_frameworks": ml_skills,
            "ai_systems": [s for s in ml_skills if any(kw in s.lower() for kw in ["llm", "rag", "ai", "gpt", "groq"])],
        },
        "projects": projects,
        "experience": experience,
        "publications": publications,
        "scoring_hints": {
            "strong_match_signals": langs[:3] + ml_skills[:5] + ["python", "backend", "api"],
            "weak_match_signals": ["wordpress", "react native", "flutter", "graphic design"],
            "dealbreakers": [
                "US work authorization required", "unpaid", "full-time only", "5+ years experience"
            ],
        },
    }
    return profile


# ── Filter Config Builder ──────────────────────────────────────────────────────

def build_filters(profile: dict):
    header("Search Preferences — config/filters.yaml")
    info("This controls what jobs the pipeline finds. Easy to change later.\n")

    threshold = ask("Minimum score to include in digest (0-100)", "50")
    max_cl    = ask("Max cover letters per day (uses Groq API calls)", "10")
    min_stip  = ask("Min monthly stipend INR", str(profile.get("target", {}).get("min_stipend_inr", 5000)))

    print()
    info("Which job sources do you want enabled?")
    use_adzuna  = ask_yn("  Adzuna API (needs free key at developer.adzuna.com)", True)
    use_rss     = ask_yn("  RSS feeds (Remotive, We Work Remotely, Jobicy)", True)
    use_rok     = ask_yn("  RemoteOK (public feed, no auth)", True)
    use_wn      = ask_yn("  Working Nomads (remote jobs RSS)", True)
    use_hn      = ask_yn("  HN Who's Hiring (startup/remote roles)", True)
    use_gh      = ask_yn("  Greenhouse company boards (requires company list in config.yaml)", False)
    use_lever   = ask_yn("  Lever company boards (requires company list in config.yaml)", False)

    tg_threshold = ask("Telegram alert threshold (score above this = instant ping, 101 = off)", "80")

    custom_kws  = ask_list("Any custom keywords to add?", [])
    blacklisted = ask_list("Any companies to blacklist?", [])

    # Get keywords from existing config if present
    default_keywords = [
        "machine learning intern", "AI intern", "python developer intern",
        "data science intern", "software engineering intern", "backend python intern",
        "LLM engineer", "deep learning intern", "NLP intern",
    ]
    # Add domain-specific keywords based on profile
    for domain in profile.get("target", {}).get("priority_domains", []):
        if "ml" in domain.lower() or "ai" in domain.lower():
            default_keywords.append("generative AI intern")
        if "security" in domain.lower():
            default_keywords.append("cybersecurity intern")

    keywords = default_keywords + custom_kws

    # Read existing filters.yaml to preserve advanced sections
    filters_path = os.path.join(ROOT, "config", "filters.yaml")

    try:
        import yaml
    except ImportError:
        warn("PyYAML not found. Saving as a basic YAML file.")
        yaml = None

    content = f"""# ============================================================
#  Job Hunter — Search Filters (generated by onboard.py)
#  Edit this file any time — no Python needed.
# ============================================================

search:
  keywords:
{chr(10).join(f'    - "{kw}"' for kw in keywords)}
  location: "India"
  include_remote: true
  max_age_days: 7

scoring:
  threshold: {threshold}
  max_cover_letters_per_day: {max_cl}
  weights:
    skill_match: 0.40
    project_domain_boost: 0.30
    title_relevance: 0.20
    freshness: 0.10

filters:
  min_stipend_inr: {min_stip}
  internship_only: true
  dealbreaker_keywords:
    - "us work authorization"
    - "us citizen"
    - "green card"
    - "5+ years"
    - "7+ years"
    - "10 years"
    - "unpaid"
    - "no stipend"
    - "full-time only"
  title_blacklist:
    - "html"
    - "css"
    - "wordpress"
    - "c#"
    - ".net"
    - "angular"
    - "react native"
    - "flutter"
    - "ios developer"
    - "android developer"
    - "graphic design"
    - "content writ"
    - "sales intern"
    - "hr intern"
  company_blacklist: [{', '.join(f'"{c}"' for c in blacklisted)}]
  reject_excessive_experience: true
  max_acceptable_years_experience: 2

sources:
  adzuna: {"true" if use_adzuna else "false"}
  rss_remotive: {"true" if use_rss else "false"}
  rss_weworkremotely: {"true" if use_rss else "false"}
  rss_jobicy: {"true" if use_rss else "false"}
  remoteok: {"true" if use_rok else "false"}
  working_nomads: {"true" if use_wn else "false"}
  hn_who_is_hiring: {"true" if use_hn else "false"}
  greenhouse_boards: {"true" if use_gh else "false"}
  lever_boards: {"true" if use_lever else "false"}

notifications:
  telegram_high_score_threshold: {tg_threshold}
  email_digest: true
  digest_only_with_letters: true
"""

    os.makedirs(os.path.join(ROOT, "config"), exist_ok=True)
    with open(filters_path, "w") as f:
        f.write(content)
    ok(f"Saved config/filters.yaml")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Job Hunter onboarding wizard")
    parser.add_argument("--resume", help="Path to your resume PDF")
    args = parser.parse_args()

    print(f"\n{BOLD}{'='*55}")
    print("  Job Hunter — Onboarding Wizard")
    print(f"{'='*55}{RESET}")
    print("  This will generate your resume_profile.json and")
    print("  config/filters.yaml based on your preferences.")
    print(f"  Estimated time: {CYAN}5–10 minutes{RESET}\n")

    extracted = {}

    # Try resume PDF
    resume_path = args.resume
    if not resume_path:
        if ask_yn("Do you have a resume PDF to upload?"):
            resume_path = ask("Path to your resume PDF", required=True)

    if resume_path:
        if not os.path.exists(resume_path):
            warn(f"File not found: {resume_path} — continuing manually")
        else:
            text = extract_resume_text(resume_path)
            if text:
                ok(f"Extracted {len(text)} characters from PDF")
                extracted = parse_resume_with_groq(text)
                if extracted:
                    ok("Groq extracted structured profile data")
                    info("Review and confirm the values below.")
            else:
                warn("Could not extract text from PDF — continuing manually")

    # Build profile interactively
    profile = build_profile(extracted)

    # Save profile
    profile_path = os.path.join(ROOT, "resume_profile.json")
    with open(profile_path, "w") as f:
        json.dump(profile, f, indent=2)
    ok(f"Saved resume_profile.json")

    # Build filter config
    build_filters(profile)

    print(f"\n{'='*55}")
    print(f"{BOLD}  All done! You're ready to hunt.{RESET}")
    print(f"{'='*55}")
    print(f"""
  Run the pipeline now:
  {CYAN}python pipeline/run.py{RESET}

  Open the dashboard:
  {CYAN}python dashboard.py{RESET}
  → http://localhost:5002

  Tune your filters any time:
  {CYAN}config/filters.yaml{RESET}

  Re-run this wizard to update your profile:
  {CYAN}python scripts/onboard.py{RESET}
""")


if __name__ == "__main__":
    main()
