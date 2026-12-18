"""
Hill Talks — Google Forms Engine
Handles docs.google.com/forms and forms.gle placement/internship applications.
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    fill_all_visible_fields,
    check_submission_success,
)

logger = logging.getLogger("ats.google_forms")


class GoogleFormsEngine:
    """Google Forms automation (supports multi-section forms, ARIA radios/checkboxes/dropdowns)."""

    URL_PATTERNS = [
        "docs.google.com/forms",
        "forms.gle/",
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
            logger.info(f"GoogleFormsEngine: Starting on {page.url}")
            await wait_for_app_settle(page)

            # Google Forms sign-in gate check (e.g., "Sign in to Google to save your progress" or restricted form)
            body_text = (await page.inner_text("body") or "").lower()
            if "you need permission" in body_text or "can only be viewed by users in the owner's organization" in body_text:
                return {
                    "status": "login_required",
                    "engine": "google_forms",
                    "message": "Google Form requires organization Google login or permission.",
                    "page_url": page.url,
                }
            if await page.locator('input[type="password"]:visible').count() > 0:
                return {
                    "status": "login_required",
                    "engine": "google_forms",
                    "message": "Google Sign-In required to access this form. Log in via Browser Setup.",
                    "page_url": page.url,
                }

            total_filled = 0
            all_filled = []
            missing_req = []

            for step in range(8):
                # Also tick "Record <email> as the email to be included with my response" if shown
                record_cb = page.locator('[role="checkbox"][aria-label*="Record" i], [role="checkbox"]:near(:text("Record"))').first
                if await record_cb.count() > 0 and await record_cb.is_visible():
                    if (await record_cb.get_attribute("aria-checked")) != "true":
                        await record_cb.click()
                        await asyncio.sleep(0.2)

                res = await fill_all_visible_fields(
                    scope=page,
                    page=page,
                    user_data=user_data,
                    resume_path=resume_path,
                    cover_letter=cover_letter,
                )
                total_filled += res["fields_filled"]
                all_filled.extend(res["filled_fields"])
                missing_req = res["missing_required"]

                # Submit button
                submit_btn = page.locator(
                    'div[role="button"]:has-text("Submit"), button:has-text("Submit")'
                ).first
                if await submit_btn.count() > 0 and await submit_btn.is_visible():
                    if dry_run:
                        return {
                            "status": "dry_run_ready",
                            "engine": "google_forms",
                            "fields_filled": total_filled,
                            "filled_fields": all_filled,
                            "missing_required": missing_req,
                            "page_url": page.url,
                            "message": f"Dry run filled {total_filled} Google Form question(s).",
                        }

                    pre_url = page.url
                    await submit_btn.click()
                    await wait_for_app_settle(page)
                    await asyncio.sleep(1.5)

                    ok, msg = await check_submission_success(page, pre_url=pre_url)
                    if ok:
                        return {
                            "status": "submitted",
                            "engine": "google_forms",
                            "fields_filled": total_filled,
                            "filled_fields": all_filled,
                            "message": msg,
                            "page_url": page.url,
                        }
                    if msg:
                        return {
                            "status": "validation_error",
                            "engine": "google_forms",
                            "fields_filled": total_filled,
                            "filled_fields": all_filled,
                            "missing_required": missing_req,
                            "message": msg,
                            "page_url": page.url,
                        }
                    return {
                        "status": "submitted_unconfirmed",
                        "engine": "google_forms",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "page_url": page.url,
                    }

                # Next section button
                next_btn = page.locator('div[role="button"]:has-text("Next"), button:has-text("Next")').first
                if await next_btn.count() > 0 and await next_btn.is_visible():
                    await next_btn.click()
                    await wait_for_app_settle(page)
                    await asyncio.sleep(1.0)
                    continue

                break

            return {
                "status": "no_submit",
                "engine": "google_forms",
                "fields_filled": total_filled,
                "filled_fields": all_filled,
                "message": "Could not reach Submit button on Google Form.",
                "page_url": page.url,
            }

        except Exception as e:
            logger.error(f"GoogleFormsEngine error: {e}")
            return {"status": "error", "engine": "google_forms", "error": str(e)}
