"""
Hill Talks — Lever ATS Engine
Handles jobs.lever.co applications cleanly (including /apply route discovery).
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    run_multistep_application,
)

logger = logging.getLogger("ats.lever")


class LeverEngine:
    """Lever ATS automation (jobs.lever.co)."""

    URL_PATTERNS = [
        "jobs.lever.co",
        "lever.co/",
    ]

    async def apply(
        self,
        page,
        user_data: dict,
        resume_path: str,
        cover_letter: str = "",
        captcha_handler=None,
        dry_run: bool = False,
    ) -> dict:
        try:
            logger.info(f"LeverEngine: Starting on {page.url}")
            await wait_for_app_settle(page)

            # Lever job description URLs end without /apply — append or click "Apply for this job"
            if "/apply" not in page.url.lower():
                apply_btn = page.locator(
                    'a.postings-btn:has-text("Apply"), a:has-text("Apply for this job"), button:has-text("Apply")'
                ).first
                if await apply_btn.count() > 0 and await apply_btn.is_visible():
                    await apply_btn.click()
                    await wait_for_app_settle(page)
                elif page.url.rstrip("/").count("/") >= 4:
                    await page.goto(page.url.rstrip("/") + "/apply", wait_until="domcontentloaded", timeout=20000)
                    await wait_for_app_settle(page)

            return await run_multistep_application(
                page=page,
                context=page.context,
                user_data=user_data,
                resume_path=resume_path,
                cover_letter=cover_letter,
                captcha_handler=captcha_handler,
                engine_name="lever",
                dry_run=dry_run,
            )
        except Exception as e:
            logger.error(f"LeverEngine error: {e}")
            return {"status": "error", "engine": "lever", "error": str(e)}
