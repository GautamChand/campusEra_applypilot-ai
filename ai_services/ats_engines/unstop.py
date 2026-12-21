"""
Hill Talks — Unstop Engine
Handles unstop.com jobs, internships, and competitions.
Navigates from search results -> listing -> Register/Apply modal -> form fill.
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    resolve_search_or_detail_page,
    detect_login_wall,
    run_multistep_application,
)

logger = logging.getLogger("ats.unstop")


class UnstopEngine:
    """Unstop portal automation (unstop.com)."""

    URL_PATTERNS = [
        "unstop.com",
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
            logger.info(f"UnstopEngine: Starting on {page.url}")
            await wait_for_app_settle(page, timeout_ms=6000)
            # Handle /o/<short_id> client-side Angular router redirects -> wait until /o/ leaves OR Register/form mounts
            for _ in range(14):
                try:
                    cta_vis = await page.locator("#un-register-btn, div.register_btn, button:has-text('Register'), form input").first.is_visible()
                except Exception:
                    cta_vis = False
                if cta_vis:
                    break
                if "/o/" not in (page.url or "").lower():
                    try:
                        await page.locator("#un-register-btn, div.register_btn, button:has-text('Register'), form input").first.wait_for(state="visible", timeout=5000)
                        break
                    except Exception:
                        pass
                await asyncio.sleep(0.8)

            # Resolve search results / listing CTA ("Register", "Apply Now", "Quick Apply")
            active_page, _, nav_notes = await resolve_search_or_detail_page(page, page.context, user_data)

            # Unstop often redirects to an external career page OR opens a login drawer
            if "unstop.com" not in active_page.url.lower():
                from . import router
                delegated = router.detect_engine(active_page.url)
                if delegated.__class__.__name__ != "UnstopEngine":
                    logger.info(f"Unstop redirected externally -> delegating to {delegated.__class__.__name__}")
                    return await delegated.apply(
                        page=active_page,
                        user_data=user_data,
                        resume_path=resume_path,
                        cover_letter=cover_letter,
                        captcha_handler=captcha_handler,
                        dry_run=dry_run,
                    )

            # Check for Unstop login/OTP drawer
            is_login, login_msg = await detect_login_wall(active_page, active_page.url)
            if is_login:
                return {
                    "status": "login_required",
                    "engine": "unstop",
                    "message": "Unstop requires login before registration. Sign into Unstop in Browser Setup first.",
                    "page_url": active_page.url,
                    "notes": nav_notes,
                }

            return await run_multistep_application(
                page=active_page,
                context=active_page.context,
                user_data=user_data,
                resume_path=resume_path,
                cover_letter=cover_letter,
                captcha_handler=captcha_handler,
                engine_name="unstop",
                dry_run=dry_run,
            )

        except Exception as e:
            logger.error(f"UnstopEngine error: {e}")
            return {"status": "error", "engine": "unstop", "error": str(e)}
