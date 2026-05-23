import os
import json
import pdfplumber
from dotenv import load_dotenv

load_dotenv()

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "resume_profile.json")

# Hardcoded from Aadit's actual resume — used if PDF parse fails or Groq unavailable
AADIT_PROFILE = {
    "name": "Aadit Pani",
    "email": "aadi.pani@gmail.com",
    "phone": "+91 9880016643",
    "education": "B.Tech CS (AI/ML), RV University, Bengaluru",
    "gpa": "8.2/10",
    "experience_months": 3,
    "summary": (
        "AI/ML and security-focused CS student with hands-on experience in edge-based "
        "intrusion detection, adversarial ML, and agentic AI systems."
    ),
    "skills": [
        "Python", "Machine Learning", "Deep Learning", "PyTorch", "TorchScript", "GANs",
        "Prototypical Networks", "Few-Shot Learning", "CNNs", "Flask", "Docker", "Kubernetes",
        "GitHub Actions", "SQLite3", "Git", "LLM", "RAG", "ChromaDB", "Groq", "Claude",
        "Ollama", "faster-whisper", "sentence-transformers", "NumPy", "Matplotlib",
        "Raspberry Pi", "ESP32", "MQTT", "Blockchain",
        "GCP BigQuery", "NeuroSym-AI", "NLP", "AI", "ML", "backend", "API",
    ],
    "projects": [
        {
            "name": "NORA",
            "description": "Local voice-controlled AI OS on Windows: STT → guardrail → LLM → TTS, screen intelligence, cognitive memory",
            "keywords": [
                "voice ai", "speech", "asr", "tts", "llm", "voice assistant",
                "conversational ai", "stt", "chromadb", "cognitive memory", "screen intelligence",
            ],
        },
        {
            "name": "NeuroSym-AI",
            "description": "Neuro-symbolic guardrail library for LLMs, published on PyPI (v0.2.0)",
            "keywords": [
                "guardrails", "ai safety", "prompt injection", "neuro-symbolic",
                "llm security", "policy algebra", "pypi", "open source",
            ],
        },
        {
            "name": "EdgeGenSec",
            "description": "Real-time multiclass IDS for Raspberry Pi using GANs and Prototypical Networks",
            "keywords": [
                "ids", "intrusion detection", "network security", "edge computing",
                "gan", "few-shot learning", "raspberry pi", "cybersecurity",
            ],
        },
        {
            "name": "C4PS",
            "description": "Secure captioning, enhancement & multilingual processing pipeline (IEEE CAI 2026)",
            "keywords": [
                "computer vision", "image processing", "captioning", "multilingual",
                "nlp", "real-esrgan",
            ],
        },
        {
            "name": "Geo-Fence Swarm",
            "description": "Autonomous perimeter monitoring with Raspberry Pi + ESP32, YOLO, MQTT",
            "keywords": ["iot", "robotics", "yolo", "edge computing", "autonomous", "surveillance"],
        },
    ],
    "interests": ["AI security", "voice AI", "edge robotics", "fraud analytics", "secure MLOps", "agentic AI"],
}


class ResumeParser:
    def __init__(self):
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)

    def get_cached_profile(self) -> dict:
        if os.path.exists(CACHE_PATH):
            with open(CACHE_PATH) as f:
                return json.load(f)
        return AADIT_PROFILE

    def parse(self, resume_path: str) -> dict:
        if not os.path.exists(resume_path):
            print(f"[resume_parser] Resume not found at {resume_path}, using built-in profile")
            return self._save(AADIT_PROFILE)

        try:
            text = self._extract_text(resume_path)
            profile = self._parse_with_groq(text) if os.getenv("GROQ_API_KEY") else AADIT_PROFILE
        except Exception as e:
            print(f"[resume_parser] Parse error: {e}, falling back to built-in profile")
            profile = AADIT_PROFILE

        return self._save(profile)

    def _extract_text(self, path: str) -> str:
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    def _parse_with_groq(self, text: str) -> dict:
        from groq import Groq

        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        prompt = f"""Extract structured information from this resume. Return ONLY valid JSON with these fields:
name, email, phone, education, gpa, experience_months (int), summary,
skills (list of strings), interests (list of strings),
projects (list of objects with: name, description, keywords (list of strings)).

Resume:
{text[:3500]}

Return only the JSON, no markdown fences."""

        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.1,
        )
        content = resp.choices[0].message.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1].lstrip("json").strip()
        return json.loads(content)

    def _save(self, profile: dict) -> dict:
        with open(CACHE_PATH, "w") as f:
            json.dump(profile, f, indent=2)
        return profile
