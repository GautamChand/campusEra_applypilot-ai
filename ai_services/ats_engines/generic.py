"""
Hill Talks — Generic Form Engine (Universal Multi-Step + Iframe Fallback)
Handles unknown job portals, embedded iframes, <select>, ARIA dropdowns,
radio groups, consent checkboxes, resume upload, login-wall detection, and multi-step navigation.
"""

import logging
from .dom_helpers import wait_for_app_settle, run_multistep_application

logger = logging.getLogger(__name__)


class GenericFormEngine:
    """Universal regex/semantic form filler for any web job application portal."""

    URL_PATTERNS = []  # Matches everything (fallback)

    async def apply(
        self,
        page,
        user_data: dict,
        resume_path: str,
        cover_letter: str = "",
        captcha_handler=None,
        dry_run: bool = False,
    ) -> dict:
        """
        Navigate past search/job-detail CTAs if needed, fill all visible form controls
        (including embedded iframes and multi-step Next/Continue flows), and submit.
        """
        try:
            logger.info(f"GenericFormEngine: Starting on {page.url}")
            await wait_for_app_settle(page)

            return await run_multistep_application(
                page=page,
                context=page.context,
                user_data=user_data,
                resume_path=resume_path,
                cover_letter=cover_letter,
                captcha_handler=captcha_handler,
                engine_name="generic",
                dry_run=dry_run,
            )
        except Exception as e:
            logger.error(f"GenericFormEngine error: {e}")
            return {"status": "error", "engine": "generic", "error": str(e)}
