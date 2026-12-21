"""
CampusEra ApplyPilot — LinkedIn Job Application Engine
Handles both LinkedIn Easy Apply modals and external ATS Apply redirects
after a user's LinkedIn session cookie (li_at) is saved.
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    detect_login_wall,
    run_multistep_application,
)

logger = logging.getLogger("ats.linkedin")


class LinkedInEngine:
    """Dedicated handler for LinkedIn job postings (/jobs/view/...)."""

    URL_PATTERNS = ["linkedin.com/jobs"]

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
            await wait_for_app_settle(page, timeout_ms=4000)

            is_wall, wall_msg = await detect_login_wall(page, page.url)
            if is_wall:
                return {"status": "login_required", "engine": "linkedin", "error": wall_msg}

            # Check if job posting says no longer accepting applications
            body_txt = ((await page.inner_text("body")) or "").lower()
            if "no longer accepting applications" in body_txt:
                return {
                    "status": "expired",
                    "engine": "linkedin",
                    "error": "This LinkedIn posting is no longer accepting applications.",
                }

            # 1) Try LinkedIn Easy Apply modal
            easy_btn = page.locator(
                'button.jobs-apply-button:has-text("Easy Apply"), button[aria-label*="Easy Apply"]'
            ).first
            if await easy_btn.count() > 0 and await easy_btn.is_visible():
                logger.info("LinkedIn: clicking Easy Apply button")
                await easy_btn.click()
                await asyncio.sleep(2)
                return await run_multistep_application(
                    page=page,
                    context=page.context,
                    user_data=user_data,
                    resume_path=resume_path,
                    cover_letter=cover_letter,
                    captcha_handler=captcha_handler,
                    engine_name="linkedin_easy_apply",
                    dry_run=dry_run,
                )

            # 2) External Apply button/link (opens company career page / Greenhouse / Lever / Workday)
            ext_btn = page.locator(
                'button.jobs-apply-button, a.jobs-apply-button, button:has-text("Apply"), a[data-tracking-control-name*="apply"]'
            ).first
            if await ext_btn.count() > 0 and await ext_btn.is_visible():
                logger.info("LinkedIn: clicking external Apply button")
                target_page = page
                try:
                    async with page.context.expect_page(timeout=8000) as new_tab_info:
                        await ext_btn.click()
                    target_page = await new_tab_info.value
                    await target_page.wait_for_load_state("domcontentloaded", timeout=15000)
                except Exception:
                    await asyncio.sleep(2.5)
                    if len(page.context.pages) > 1:
                        target_page = page.context.pages[-1]

                # Route external company page through the ATS router (avoid looping back into LinkedInEngine)
                from . import router
                ext_url = target_page.url or ""
                if "linkedin.com/jobs" not in ext_url.lower():
                    ext_engine = router.detect_engine(ext_url)
                    return await ext_engine.apply(
                        page=target_page,
                        user_data=user_data,
                        resume_path=resume_path,
                        cover_letter=cover_letter,
                        captcha_handler=captcha_handler,
                        dry_run=dry_run,
                    )

            return {
                "status": "error",
                "engine": "linkedin",
                "error": "No active Easy Apply or external Apply button was found on this LinkedIn job page.",
            }
        except Exception as e:
            logger.error(f"LinkedInEngine error: {e}")
            return {"status": "error", "engine": "linkedin", "error": str(e)}
