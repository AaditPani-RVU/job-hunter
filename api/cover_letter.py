import os
from dotenv import load_dotenv

load_dotenv()

PROMPT = """You are writing a tailored internship cover letter for Aadit Pani.

Applicant:
Name: {name}
Education: {education} | GPA: {gpa}
Most relevant project for this role: {project_name} — {project_desc}
Top skills: {skills}

Job:
Title: {title}
Company: {company}
Description: {description}

Write a compelling 140-word cover letter. Rules:
- Open with genuine enthusiasm for this specific role and company
- Name-drop the most relevant project and what it achieved (be specific)
- Connect 1-2 skills directly to what the JD needs
- Close with a confident call to action
- Do NOT start with "Dear" or a subject line — start from the body paragraph
- Sound like a real person, not a template

Return only the cover letter text."""


def _best_project(profile: dict, job: dict) -> dict:
    jd = f"{job.get('title', '')} {job.get('description', '')}".lower()
    best, best_score = None, -1
    for p in profile.get("projects", []):
        hits = sum(1 for k in p.get("keywords", []) if k.lower() in jd)
        if hits > best_score:
            best_score, best = hits, p
    return best or {"name": "NORA", "description": "local voice-controlled AI operating system"}


class CoverLetterGenerator:
    def __init__(self):
        key = os.getenv("GROQ_API_KEY")
        self._client = None
        if key:
            try:
                from groq import Groq
                self._client = Groq(api_key=key)
            except ImportError:
                pass

    def generate(self, profile: dict, job: dict) -> str:
        proj = _best_project(profile, job)
        if self._client:
            return self._generate_llm(profile, job, proj)
        return self._fallback(profile, job, proj)

    def _generate_llm(self, profile, job, proj) -> str:
        prompt = PROMPT.format(
            name=profile.get("name", "Aadit Pani"),
            education=profile.get("education", "B.Tech CS AI/ML, RV University"),
            gpa=profile.get("gpa", "8.2/10"),
            project_name=proj["name"],
            project_desc=proj["description"],
            skills=", ".join(profile.get("skills", [])[:12]),
            title=job.get("title", ""),
            company=job.get("company", ""),
            description=job.get("description", "")[:600],
        )
        try:
            resp = self._client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=350,
                temperature=0.75,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            print(f"[cover_letter] LLM failed: {e}")
            return self._fallback(profile, job, proj)

    def _fallback(self, profile, job, proj) -> str:
        return (
            f"I'm excited to apply for the {job.get('title', 'internship')} position at "
            f"{job.get('company', 'your company')}. As a 3rd-year B.Tech CS (AI/ML) student "
            f"at RV University with a {profile.get('gpa', '8.2')} GPA, I've built production-grade "
            f"AI systems including {proj['name']} — {proj['description']}. My hands-on experience "
            f"with Python, LLM pipelines, and agentic AI aligns directly with this role. "
            f"I'd love to bring my builder mindset to your team and contribute from day one. "
            f"Looking forward to the opportunity to connect."
        )
