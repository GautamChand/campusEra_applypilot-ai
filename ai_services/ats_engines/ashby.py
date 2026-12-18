"""
Hill Talks — Ashby HQ ATS Engine
Handles jobs.ashbyhq.com React SPA forms with custom button-radios & resume upload.
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    run_multistep_application,
)

logger = logging.getLogger("ats.ashby")


class AshbyEngine:
    """Ashby ATS automation (jobs.ashbyhq.com)."""

    URL_PATTERNS = [
        "jobs.ashbyhq.com",
        "ashbyhq.com",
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
            logger.info(f"AshbyEngine: Starting on {page.url}")
            await wait_for_app_settle(page)

            # Ashby Overview tab -> Application tab
            app_tab = page.locator(
                'a[href*="/application"], button:has-text("Apply for this job"), '
                'a:has-text("Apply for this job"), [role="tab"]:has-text("Application")'
            ).first
            if await app_tab.count() > 0 and await app_tab.is_visible():
                try:
                    await app_tab.click()
                    await wait_for_app_settle(page)
                except Exception:
                    pass

            return await run_multistep_application(
                page=page,
                context=page.context,
                user_data=user_data,
                resume_path=resume_path,
                cover_letter=cover_letter,
                captcha_handler=captcha_handler,
                engine_name="ashby",
                dry_run=dry_run,
            )
        except Exception as e:
            logger.error(f"AshbyEngine error: {e}")
            return {"status": "error", "engine": "ashby", "error": str(e)}
