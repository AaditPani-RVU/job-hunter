"""
Run this ONCE to save your Internshala and LinkedIn session cookies.
This lets the apply bot work without re-logging in every day.

Usage:
    python save_cookies.py
"""
import asyncio
import json
import os
import re


async def main():
    from playwright.async_api import async_playwright

    print("=" * 55)
    print("  Job Hunter — Cookie Setup")
    print("=" * 55)
    print("\nThis opens a browser for you to log in manually.")
    print("Cookies are saved to .env (never leave your machine).\n")

    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(env_path):
        import shutil
        shutil.copy(env_path + ".example", env_path)
        print("Created .env from .env.example\n")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False, slow_mo=100)
        ctx = await browser.new_context()

        # --- Internshala ---
        print("Step 1/2 — Internshala")
        page = await ctx.new_page()
        await page.goto("https://internshala.com/login/student")
        print("  Log into Internshala in the browser, then come back here.")
        input("  Press Enter when logged in... ")

        is_cookies = await ctx.cookies("https://internshala.com")
        is_dict = {c["name"]: c["value"] for c in is_cookies}
        print(f"  Saved {len(is_dict)} Internshala cookies")

        # --- LinkedIn ---
        print("\nStep 2/2 — LinkedIn")
        page2 = await ctx.new_page()
        await page2.goto("https://www.linkedin.com/login")
        print("  Log into LinkedIn in the browser, then come back here.")
        input("  Press Enter when logged in... ")

        li_cookies = await ctx.cookies("https://www.linkedin.com")
        li_at = next((c["value"] for c in li_cookies if c["name"] == "li_at"), "")
        print(f"  li_at cookie: {li_at[:20]}...")

        await browser.close()

    # Write to .env
    with open(env_path, "r") as f:
        content = f.read()

    def _replace(key: str, value: str, text: str) -> str:
        pattern = rf"^{key}=.*$"
        replacement = f"{key}={value}"
        if re.search(pattern, text, re.MULTILINE):
            return re.sub(pattern, replacement, text, flags=re.MULTILINE)
        return text + f"\n{replacement}"

    content = _replace("INTERNSHALA_COOKIES", json.dumps(is_dict), content)
    content = _replace("LINKEDIN_LI_AT", li_at, content)

    with open(env_path, "w") as f:
        f.write(content)

    print("\nCookies saved to .env")
    print("You can now set DRY_RUN=false when ready to actually apply.")


if __name__ == "__main__":
    asyncio.run(main())
