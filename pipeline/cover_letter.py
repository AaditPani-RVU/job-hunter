"""
Generates evidence-grounded cover letters via Groq.
Anti-hallucination rules: only reference facts from the profile JSON.
"""
import os
import random
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

_groq = Groq(api_key=os.getenv("GROQ_API_KEY", ""))

# Rotate openers so every letter reads differently
_OPENERS = [
    "Lead with your most relevant project immediately — first sentence names it and its concrete impact.",
    "Open with a specific observation about what this role is actually solving, then connect your work to that.",
    "Start with the strongest technical result you've shipped, then tie it to why this role is the next step.",
    "Begin with a crisp statement of what you build and for whom, then link it to the company's focus area.",
    "Open by naming the skill gap this role clearly needs filled, then show you've already solved that problem.",
]

PROMPT = """Write a 130-word cover letter for this internship application.

RULES — follow exactly:
- Only reference projects, skills, and experience listed in the profile below
- Do NOT invent company details, metrics, or technologies not listed
- Do NOT start with "Dear" or a subject line — start from the first body sentence
- Do NOT start with "I am", "I'm excited", "I'm thrilled", "I'm writing" — vary the opening
- {opener}
- Reference the most relevant project BY NAME and ONE specific achievement from it
- Connect exactly 2 skills to the job requirements
- End with a direct, confident call to action (one sentence)
- Sound like a motivated 3rd-year student, not a corporate template
- No filler phrases like "passionate about", "eager to contribute", "dynamic team"

Candidate profile:
Name: {name}
Education: {education} | GPA: {gpa}
Most relevant project: {project_name} — {project_desc} (impact: {project_impact})
Key skills: {skills}
Current experience: {experience}

Job:
Title: {title}
Company: {company}
Description: {description}

Return only the cover letter text. No subject line. No sign-off."""


def _best_project(profile: dict, job: dict) -> dict:
    jd = f"{job.get('title','')} {job.get('description','')}".lower()
    best, best_hits = None, -1
    for p in profile.get("projects", []):
        hits = sum(1 for kw in p.get("keywords", []) if kw.lower() in jd)
        if hits > best_hits:
            best_hits, best = hits, p
    return best or profile["projects"][0]


def generate(profile: dict, job: dict) -> str:
    proj = _best_project(profile, job)
    exp  = profile.get("experience", [{}])[0]

    skills_pool = (
        profile.get("skills", {}).get("ai_systems", []) +
        profile.get("skills", {}).get("ml_techniques", [])
    )

    prompt = PROMPT.format(
        opener=random.choice(_OPENERS),
        name=profile["personal"]["name"],
        education=profile["education"]["degree"] + ", " + profile["education"]["institution"],
        gpa=profile["education"]["gpa"],
        project_name=proj["name"],
        project_desc=proj["tagline"],
        project_impact=proj.get("impact", ""),
        skills=", ".join(skills_pool[:10]),
        experience=f"{exp.get('role','')} at {exp.get('company','')} ({exp.get('start','')}-{exp.get('end','')})" if exp else "none",
        title=job.get("title", ""),
        company=job.get("company", ""),
        description=(job.get("description", "") or "")[:600],
    )

    try:
        resp = _groq.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=350,
            temperature=0.85,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[cover_letter] Failed: {e}")
        return (
            f"My work on {proj['name']} — {proj['tagline']} — maps directly to what this role requires. "
            f"As a 3rd-year B.Tech CS (AI/ML) student at RV University (GPA {profile['education']['gpa']}), "
            f"I've shipped {proj.get('impact', 'real results')} and want to bring that into {job.get('company', 'your team')}. "
            f"I'd welcome a conversation about the {job.get('title')} role."
        )
