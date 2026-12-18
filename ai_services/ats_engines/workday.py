"""
Hill Talks — Workday ATS Engine
Handles *.myworkdayjobs.com applications (Microsoft, Sony, Fortune 500s).

Key Strategy:
1. Click "Apply" / "Autofill with Resume" if present
2. Fill standardized data-automation-id selectors + universal semantic fallback
3. Advance step-by-step (Next / Save and Continue -> Review -> Submit), detecting login walls & CAPTCHAs
4. Verify submission confirmation honestly
"""

import asyncio
import logging
from .dom_helpers import (
    wait_for_app_settle,
    detect_login_wall,
    fill_all_visible_fields,
    check_submission_success,
    find_button,
    SUBMIT_BUTTON_SELECTORS,
    NEXT_BUTTON_SELECTORS,
    _enrich_user_data,
)

logger = logging.getLogger(__name__)


class WorkdayEngine:
    """Workday ATS automation using data-automation-id selectors + universal fallback."""

    URL_PATTERNS = [
        "myworkdayjobs.com",
        "myworkday.com",
        "workday.com/apply",
        "wd5.myworkday",
        "wd3.myworkday",
        "wd1.myworkday",
    ]

    SELECTORS = {
        "autofill_button": '[data-automation-id="autofillWithResume"], '
                           'button:has-text("Autofill with Resume")',
        "resume_upload": 'input[data-automation-id="file-upload-input-ref"], input[type="file"]',
        "first_name": 'input[data-automation-id="legalNameSection_firstName"]',
        "last_name": 'input[data-automation-id="legalNameSection_lastName"]',
        "email": 'input[data-automation-id="email"]',
        "phone": 'input[data-automation-id="phone-number"]',
        "city": 'input[data-automation-id="city"]',
        "address": 'input[data-automation-id="addressSection_addressLine1"]',
        "postal_code": 'input[data-automation-id="addressSection_postalCode"]',
        "next_button": 'button[data-automation-id="bottomNavigation_next"], '
                       'button:has-text("Save and Continue"), '
                       'button:has-text("Next"), button:has-text("Continue")',
        "submit_button": 'button[data-automation-id="submit"], '
                         'button:has-text("Submit Application"), '
                         'button:has-text("Submit")',
        "review_button": 'button:has-text("Review and Submit"), button:has-text("Review")',
        "apply_button": '[data-automation-id="jobPostingApplyButton"], '
                        'a:has-text("Apply"), button:has-text("Apply")',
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
            logger.info(f"WorkdayEngine: Starting application on {page.url}")
            await wait_for_app_settle(page)
            await asyncio.sleep(1.5)

            enriched = _enrich_user_data(user_data, cover_letter=cover_letter)

            # Click Apply if on job detail landing page
            apply_btn = page.locator(self.SELECTORS["apply_button"]).first
            if await apply_btn.count() > 0 and await apply_btn.is_visible():
                await apply_btn.click()
                await wait_for_app_settle(page)
                await asyncio.sleep(1.5)

                # Workday sometimes shows "Autofill with Resume" / "Apply Manually" modal
                autofill_opt = page.locator(self.SELECTORS["autofill_button"]).first
                if await autofill_opt.count() > 0 and await autofill_opt.is_visible():
                    await self._try_autofill_resume(page, resume_path)
                else:
                    apply_manual = page.locator('[data-automation-id="applyManually"], button:has-text("Apply Manually")').first
                    if await apply_manual.count() > 0 and await apply_manual.is_visible():
                        await apply_manual.click()
                        await wait_for_app_settle(page)

            is_login, login_msg = await detect_login_wall(page, page.url)
            if is_login:
                return {
                    "status": "login_required",
                    "engine": "workday",
                    "message": login_msg,
                    "page_url": page.url,
                }

            total_filled = 0
            all_filled = []
            max_pages = 10

            for page_num in range(max_pages):
                if captcha_handler and await captcha_handler.detect(page):
                    return {
                        "status": "captcha",
                        "page_url": page.url,
                        "page_number": page_num + 1,
                        "engine": "workday",
                        "fields_filled": total_filled,
                    }

                wd_filled = await self._fill_personal_info(page, enriched)
                total_filled += len(wd_filled)
                all_filled.extend(wd_filled)

                # Universal fallback fills custom questions, dropdowns, radios, checkboxes, resume on each page
                extra = await fill_all_visible_fields(
                    scope=page,
                    page=page,
                    user_data=enriched,
                    resume_path=resume_path,
                    cover_letter=enriched["cover_letter"],
                )
                total_filled += extra["fields_filled"]
                all_filled.extend(extra["filled_fields"])

                # Check Review step BEFORE final Submit (since "Review and Submit" contains "Submit")
                review_btn = await find_button(
                    page,
                    ['button:has-text("Review and Submit")', 'button:has-text("Review")'],
                )
                if review_btn:
                    await review_btn.click()
                    await wait_for_app_settle(page)
                    continue

                submit_btn = await find_button(
                    page,
                    [
                        'button[data-automation-id="submit"]',
                        'button:has-text("Submit Application")',
                        'button:has-text("Submit")',
                    ] + SUBMIT_BUTTON_SELECTORS,
                    exclude_words=["review"],
                )
                if submit_btn:
                    if dry_run:
                        return {
                            "status": "dry_run_ready",
                            "engine": "workday",
                            "fields_filled": total_filled,
                            "filled_fields": all_filled,
                            "pages_traversed": page_num + 1,
                            "message": f"Workday dry run filled {total_filled} field(s).",
                        }

                    pre_url = page.url
                    await submit_btn.click()
                    await wait_for_app_settle(page)
                    await asyncio.sleep(1.5)
                    ok, msg = await check_submission_success(page, pre_url=pre_url)
                    return {
                        "status": "submitted" if ok else "submitted_unconfirmed",
                        "engine": "workday",
                        "fields_filled": total_filled,
                        "filled_fields": all_filled,
                        "pages_traversed": page_num + 1,
                        "message": msg or "Submitted on Workday",
                    }

                next_btn = await find_button(
                    page,
                    [
                        'button[data-automation-id="bottomNavigation_next"]',
                        'button:has-text("Save and Continue")',
                    ] + NEXT_BUTTON_SELECTORS,
                )
                if next_btn:
                    await next_btn.click()
                    await wait_for_app_settle(page)
                    await asyncio.sleep(1.0)
                else:
                    break

            return {
                "status": "incomplete",
                "engine": "workday",
                "fields_filled": total_filled,
                "filled_fields": all_filled,
                "message": "Could not reach final Submit button on Workday",
            }
        except Exception as e:
            logger.error(f"WorkdayEngine error: {e}")
            return {"status": "error", "engine": "workday", "error": str(e)}

    async def _try_autofill_resume(self, page, resume_path: str) -> bool:
        try:
            autofill_btn = page.locator(self.SELECTORS["autofill_button"]).first
            if await autofill_btn.count() > 0:
                await autofill_btn.click()
                await asyncio.sleep(1)
                if resume_path:
                    file_input = page.locator(self.SELECTORS["resume_upload"]).first
                    if await file_input.count() > 0:
                        await file_input.set_input_files(resume_path)
                        await wait_for_app_settle(page)
                        await asyncio.sleep(2.5)
                        return True
        except Exception as e:
            logger.warning(f"Workday autofill failed: {e}")
        return False

    async def _fill_personal_info(self, page, user_data: dict) -> list[str]:
        filled = []
        field_map = {
            "first_name": self.SELECTORS["first_name"],
            "last_name": self.SELECTORS["last_name"],
            "email": self.SELECTORS["email"],
            "phone": self.SELECTORS["phone"],
            "address": self.SELECTORS["address"],
            "city": self.SELECTORS["city"],
            "postal_code": self.SELECTORS["postal_code"],
        }
        for field_key, selector in field_map.items():
            val = user_data.get(field_key)
            if not val:
                continue
            try:
                element = page.locator(selector).first
                if await element.count() > 0 and await element.is_visible():
                    current_value = await element.input_value()
                    if not current_value.strip():
                        await element.fill(str(val))
                        filled.append(field_key)
                        await asyncio.sleep(0.2)
            except Exception:
                pass
        return filled
