import os
import json
import asyncio
import random
from dotenv import load_dotenv

load_dotenv()

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"


async def _delay(lo=2.0, hi=5.0):
    await asyncio.sleep(random.uniform(lo, hi))


async def _apply_internshala(page, job: dict, cover_letter: str) -> dict:
    from playwright.async_api import TimeoutError as PWTimeout

    try:
        await page.goto(job["apply_url"], timeout=30_000)
        await _delay()

        btn = await page.query_selector(
            ".apply_now_btn, .cta--chunky, button:has-text('Apply'), a:has-text('Apply Now')"
        )
        if not btn:
            return {"success": False, "error": "Apply button not found"}

        await btn.click()
        await _delay()

        # Fill cover letter if field exists
        cl_field = await page.query_selector(
            "textarea[name*='cover'], textarea[placeholder*='cover'], textarea[placeholder*='Cover']"
        )
        if cl_field:
            await cl_field.fill(cover_letter[:500])
            await _delay(0.5, 1.5)

        submit = await page.query_selector(
            "button[type='submit'], .submit_btn, .apply_button, button:has-text('Submit')"
        )
        if not submit:
            return {"success": False, "error": "Submit button not found — may need manual apply",
                    "manual_url": job["apply_url"], "board": "internshala"}

        await submit.click()
        await _delay(2, 4)
        return {"success": True, "board": "internshala"}

    except PWTimeout:
        return {"success": False, "error": "Timeout", "board": "internshala"}
    except Exception as e:
        return {"success": False, "error": str(e), "board": "internshala"}


async def _apply_linkedin(page, job: dict, cover_letter: str) -> dict:
    from playwright.async_api import TimeoutError as PWTimeout

    try:
        await page.goto(job["apply_url"], timeout=30_000)
        await _delay()

        btn = await page.query_selector(
            ".jobs-apply-button, button[aria-label*='Easy Apply']"
        )
        if not btn:
            return {"success": False, "error": "Easy Apply button not found"}

        await btn.click()
        await _delay(2, 3)

        for _ in range(6):
            # Fill phone if blank
            phone = await page.query_selector("input[id*='phone'], input[name*='phone']")
            if phone and not await phone.input_value():
                await phone.fill("+91 9880016643")
                await _delay(0.5, 1)

            # Fill textarea if blank (cover letter / additional info)
            ta = await page.query_selector("textarea")
            if ta and not await ta.input_value():
                await ta.fill(cover_letter[:2000])
                await _delay(0.5, 1)

            next_btn = await page.query_selector(
                "button[aria-label='Continue to next step'],"
                "button[aria-label='Review your application'],"
                "button[aria-label='Submit application']"
            )
            if not next_btn:
                break

            label = (await next_btn.get_attribute("aria-label") or "").lower()
            await next_btn.click()
            await _delay(2, 3)

            if "submit" in label:
                return {"success": True, "board": "linkedin"}

        return {"success": False, "error": "Could not complete LinkedIn form"}

    except PWTimeout:
        return {"success": False, "error": "Timeout", "board": "linkedin"}
    except Exception as e:
        return {"success": False, "error": str(e), "board": "linkedin"}


class ApplyBot:
    def __init__(self):
        self.dry_run = DRY_RUN
        self.daily_limit = int(os.getenv("DAILY_APPLY_LIMIT", "15"))
        self._applied_today = 0
        self._li_cookies = self._build_li_cookies()
        self._is_cookies = self._build_is_cookies()

    def _build_li_cookies(self) -> list:
        li_at = os.getenv("LINKEDIN_LI_AT", "")
        if not li_at:
            return []
        return [{"name": "li_at", "value": li_at, "domain": ".linkedin.com", "path": "/"}]

    def _build_is_cookies(self) -> list:
        raw = os.getenv("INTERNSHALA_COOKIES", "{}")
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return [
                    {"name": k, "value": v, "domain": ".internshala.com", "path": "/"}
                    for k, v in data.items()
                ]
            return data
        except Exception:
            return []

    def apply(self, job: dict, cover_letter: str) -> dict:
        if self.dry_run:
            print(f"[apply_bot] DRY RUN → {job['title']} at {job['company']} ({job['board']})")
            return {"success": True, "dry_run": True, "board": job["board"]}

        if self._applied_today >= self.daily_limit:
            return {"success": False, "error": "Daily application limit reached"}

        result = asyncio.run(self._apply_async(job, cover_letter))
        if result.get("success"):
            self._applied_today += 1
        return result

    async def _apply_async(self, job: dict, cover_letter: str) -> dict:
        from playwright.async_api import async_playwright

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            ctx = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                )
            )

            board = job.get("board", "")
            if board == "internshala" and self._is_cookies:
                await ctx.add_cookies(self._is_cookies)
            elif board == "linkedin" and self._li_cookies:
                await ctx.add_cookies(self._li_cookies)

            page = await ctx.new_page()

            if board == "linkedin" and job.get("easy_apply"):
                result = await _apply_linkedin(page, job, cover_letter)
            else:
                # Internshala blocks headless browsers — send URL for manual apply
                result = {
                    "success": False,
                    "error": "No automated apply method for this posting",
                    "manual_url": job.get("apply_url"),
                    "board": board,
                }

            await browser.close()
            return result
