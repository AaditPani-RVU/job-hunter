"""
Job Hunter — One-time setup script.
Run this first: python scripts/setup.py
Works on Windows, Mac, and Linux.
"""
import os
import sys
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"


def ok(msg): print(f"  {GREEN}✓{RESET}  {msg}")
def warn(msg): print(f"  {YELLOW}!{RESET}  {msg}")
def err(msg): print(f"  {RED}✗{RESET}  {msg}")
def info(msg): print(f"  {CYAN}→{RESET}  {msg}")
def header(msg): print(f"\n{BOLD}{msg}{RESET}")


def step_data_dir():
    header("1. Creating data directory")
    data = os.path.join(ROOT, "data")
    if not os.path.exists(data):
        os.makedirs(data)
        ok("Created data/")
    else:
        ok("data/ already exists")


def step_env_file():
    header("2. Setting up .env")
    src = os.path.join(ROOT, ".env.example")
    dst = os.path.join(ROOT, ".env")
    if os.path.exists(dst):
        ok(".env already exists — not overwriting")
    else:
        shutil.copy(src, dst)
        ok("Copied .env.example → .env")
        warn("Open .env and fill in your API keys before running the pipeline!")


def step_profile():
    header("3. Setting up resume profile")
    src = os.path.join(ROOT, "resume_profile.example.json")
    dst = os.path.join(ROOT, "resume_profile.json")
    if os.path.exists(dst):
        ok("resume_profile.json already exists")
    else:
        shutil.copy(src, dst)
        ok("Copied resume_profile.example.json → resume_profile.json")
        warn("Run 'python scripts/onboard.py' to build your profile automatically from a resume PDF.")
        warn("Or edit resume_profile.json manually.")


def step_playwright():
    header("4. Installing Playwright browser")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            ok("Playwright Chromium installed")
        else:
            err(f"Playwright install failed: {result.stderr[:200]}")
            warn("Try manually: python -m playwright install chromium")
    except subprocess.TimeoutExpired:
        warn("Playwright install timed out — run 'python -m playwright install chromium' manually")
    except Exception as e:
        warn(f"Could not auto-install Playwright: {e}")
        warn("Run manually: python -m playwright install chromium")


def step_validate_env():
    header("5. Checking .env for required keys")
    env_path = os.path.join(ROOT, ".env")
    if not os.path.exists(env_path):
        err(".env not found — run step 2 first")
        return

    keys_found = {}
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                keys_found[k.strip()] = v.strip()

    required = {"GROQ_API_KEY": "https://console.groq.com"}
    optional = {
        "TELEGRAM_BOT_TOKEN": "https://t.me/BotFather",
        "GMAIL_ADDRESS": "Gmail address for email digests",
        "ADZUNA_APP_ID": "https://developer.adzuna.com",
    }

    all_good = True
    for key, link in required.items():
        val = keys_found.get(key, "")
        if not val or "your_" in val or val == "":
            err(f"{key} not set — get it at {link}")
            all_good = False
        else:
            ok(f"{key} is set")

    for key, desc in optional.items():
        val = keys_found.get(key, "")
        if not val or "your_" in val:
            info(f"{key} not set ({desc}) — optional, skipping")
        else:
            ok(f"{key} is set")

    return all_good


def step_check_profile():
    header("6. Checking resume profile")
    profile_path = os.path.join(ROOT, "resume_profile.json")
    if not os.path.exists(profile_path):
        err("resume_profile.json not found")
        return

    import json
    try:
        with open(profile_path) as f:
            p = json.load(f)
        name = p.get("personal", {}).get("name", "")
        if name in ("Your Full Name", "") or "_instructions" in p:
            warn("resume_profile.json still has placeholder values")
            warn("Run: python scripts/onboard.py")
        else:
            ok(f"Profile loaded for: {name}")
    except Exception as e:
        err(f"resume_profile.json is invalid JSON: {e}")


def print_summary():
    print(f"\n{'='*55}")
    print(f"{BOLD}  Setup complete! Next steps:{RESET}")
    print(f"{'='*55}")
    print(f"""
  1. Edit {CYAN}.env{RESET} with your API keys
     (minimum: GROQ_API_KEY from console.groq.com)

  2. Build your profile:
     {CYAN}python scripts/onboard.py{RESET}

  3. Run the pipeline:
     {CYAN}python pipeline/run.py{RESET}

  4. Open the dashboard:
     {CYAN}python dashboard.py{RESET}
     → http://localhost:5002

  5. Tune your filters:
     Edit {CYAN}config/filters.yaml{RESET} — no Python needed
""")


if __name__ == "__main__":
    print(f"\n{BOLD}{'='*55}")
    print("  Job Hunter — Setup")
    print(f"{'='*55}{RESET}")

    step_data_dir()
    step_env_file()
    step_profile()
    step_playwright()
    step_validate_env()
    step_check_profile()
    print_summary()
