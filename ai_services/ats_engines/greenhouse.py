"""
Hill Talks — Greenhouse ATS Engine
Handles boards.greenhouse.io, job-boards.greenhouse.io, and embedded Greenhouse iframes.
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    find_best_form_frame,
    fill_all_visible_fields,
    check_submission_success,
    _enrich_user_data,
)

logger = logging.getLogger(__name__)


class GreenhouseEngine:
    """Greenhouse ATS automation (supports direct boards, modern React boards, and #grnhse_iframe embeds)."""

    URL_PATTERNS = [
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "greenhouse.io/job",
        "greenhouse.io",
        "grnh.se",
    ]

    SELECTORS = {
        "apply_entry": 'a:has-text("Apply for this Job"), button:has-text("Apply for this Job"), '
                       'button:has-text("Apply Now"), a:has-text("Apply")',
        "first_name": '#first_name, input[name="first_name"]',
        "last_name": '#last_name, input[name="last_name"]',
        "email": '#email, input[name="email"]',
        "phone": '#phone, input[name="phone"]',
        "location": '#job_application_location, #candidate-location',
        "resume_upload": '#resume_file, #resume, input[type="file"][name*="resume" i], input[type="file"]',
        "cover_letter_text": '#cover_letter, textarea[name*="cover_letter" i]',
        "submit_button": '#submit_app, input#submit_app, button#submit_app, '
                         'button:has-text("Submit application"), button:has-text("Submit Application"), '
                         'input[type="submit"][value*="Submit" i], button[type="submit"]',
    }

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
            logger.info(f"GreenhouseEngine: Starting application on {page.url}")
            await wait_for_app_settle(page)

            # Determine scope (main frame or embedded Greenhouse iframe)
            scope, is_iframe = await find_best_form_frame(page)

            # If we landed on the job description header above the form, scroll/click Apply entry button (not Submit!)
            submit_count = await scope.locator(self.SELECTORS["submit_button"]).count()
            if submit_count == 0:
                entry = scope.locator(self.SELECTORS["apply_entry"]).first
                if await entry.count() > 0 and await entry.is_visible():
                    await entry.click()
                    await wait_for_app_settle(page)
                    scope, is_iframe = await find_best_form_frame(page)

            if captcha_handler and await captcha_handler.detect(page):
                return {"status": "captcha", "page_url": page.url, "engine": "greenhouse"}

            enriched = _enrich_user_data(user_data, cover_letter=cover_letter)

            # Classic Greenhouse standard IDs first
            filled_fields = []
            for key in ["first_name", "last_name", "email", "phone", "location"]:
                val = enriched.get(key, "")
                if not val:
                    continue
                try:
                    el = scope.locator(self.SELECTORS[key]).first
                    if await el.count() > 0 and await el.is_visible():
                        cur = await el.input_value()
                        if not cur.strip():
                            await el.fill(val)
                            filled_fields.append(key)
                            await asyncio.sleep(0.15)
                except Exception:
                    pass

            # Universal pass handles custom Greenhouse questions, React boards, selects, radios, checkboxes, & resume
            extra_res = await fill_all_visible_fields(
                scope=scope,
                page=page,
                user_data=enriched,
                resume_path=resume_path,
                cover_letter=enriched["cover_letter"],
            )
            total_filled = len(filled_fields) + extra_res["fields_filled"]
            all_filled = filled_fields + extra_res["filled_fields"]

            submit_btn = scope.locator(self.SELECTORS["submit_button"]).first
            if await submit_btn.count() == 0 and is_iframe:
                submit_btn = page.locator(self.SELECTORS["submit_button"]).first

            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                if dry_run:
                    return {
                        "status": "dry_run_ready",
                        "engine": "greenhouse",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "resume_uploaded": extra_res["resume_uploaded"],
                        "missing_required": extra_res["missing_required"],
                        "page_url": page.url,
                        "message": f"Greenhouse dry run filled {total_filled} field(s).",
                    }

                pre_url = page.url
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()
                await wait_for_app_settle(page)
                await asyncio.sleep(1.5)

                if captcha_handler and await captcha_handler.detect(page):
                    return {
                        "status": "captcha",
                        "page_url": page.url,
                        "engine": "greenhouse",
                        "fields_filled": total_filled,
                    }

                ok, msg = await check_submission_success(page, pre_url=pre_url, scope=scope)
                if ok:
                    return {
                        "status": "submitted",
                        "engine": "greenhouse",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "resume_uploaded": extra_res["resume_uploaded"],
                        "message": msg,
                    }
                if msg:
                    return {
                        "status": "validation_error",
                        "engine": "greenhouse",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "missing_required": extra_res["missing_required"],
                        "message": msg,
                    }
                still_visible = False
                try:
                    still_visible = await submit_btn.is_visible()
                except Exception:
                    still_visible = False
                if not still_visible:
                    return {
                        "status": "submitted",
                        "engine": "greenhouse",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "resume_uploaded": extra_res["resume_uploaded"],
                        "message": "Greenhouse application submitted",
                    }
                return {
                    "status": "submitted_unconfirmed",
                    "engine": "greenhouse",
                    "fields_filled": total_filled,
                    "filled_fields": all_filled,
                }

            return {
                "status": "no_submit",
                "engine": "greenhouse",
                "fields_filled": total_filled,
                "filled_fields": all_filled,
                "message": "Submit button not found on Greenhouse page",
            }
        except Exception as e:
            logger.error(f"GreenhouseEngine error: {e}")
            return {"status": "error", "engine": "greenhouse", "error": str(e)}
