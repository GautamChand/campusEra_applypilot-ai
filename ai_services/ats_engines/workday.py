"""
Hill Talks — Workday ATS Engine
Handles *.myworkdayjobs.com applications (Microsoft, Sony, Fortune 500s).

Key Strategy:
1. Click "Autofill with Resume" button (fills 80% of the form!)
2. Fill remaining empty fields using data-automation-id selectors
3. Click Next on each page, checking for CAPTCHAs
4. Submit the final page
"""

import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class WorkdayEngine:
    """
    Workday ATS automation using standardized data-automation-id attributes.
    One script covers ALL Workday clients (Microsoft, Sony, etc.)
    """

    URL_PATTERNS = [
        "myworkdayjobs.com",
        "myworkday.com",
        "workday.com/apply",
        "wd5.myworkday",
        "wd3.myworkday",
        "wd1.myworkday",
    ]

    # Workday uses standardized data-automation-id across ALL clients
    SELECTORS = {
        # === Step 1: Autofill with Resume (the magic button!) ===
        "autofill_button": '[data-automation-id="autofillWithResume"], '
                           'button:has-text("Autofill with Resume"), '
                           'button:has-text("Upload Resume")',
        "resume_upload": 'input[data-automation-id="file-upload-input-ref"], '
                         'input[type="file"]',

        # === Step 2: Personal Information ===
        "first_name": 'input[data-automation-id="legalNameSection_firstName"]',
        "last_name": 'input[data-automation-id="legalNameSection_lastName"]',
        "email": 'input[data-automation-id="email"]',
        "phone": 'input[data-automation-id="phone-number"], '
                 'input[data-automation-id="phone-device-type"]',
        "country": '[data-automation-id="countryDropdown"], '
                   '[data-automation-id="country"]',
        "city": 'input[data-automation-id="city"]',
        "address": 'input[data-automation-id="addressSection_addressLine1"]',
        "postal_code": 'input[data-automation-id="addressSection_postalCode"]',

        # === Step 3: Education ===
        "school": 'input[data-automation-id="school"]',
        "degree": '[data-automation-id="degree"]',
        "field_of_study": 'input[data-automation-id="field-of-study"]',

        # === Step 4: Experience ===
        "job_title_exp": 'input[data-automation-id="jobTitle"]',
        "company_exp": 'input[data-automation-id="company"]',

        # === Navigation ===
        "next_button": 'button[data-automation-id="bottomNavigation_next"], '
                       'button:has-text("Next"), '
                       'button:has-text("Continue")',
        "submit_button": 'button[data-automation-id="submit"], '
                         'button:has-text("Submit Application"), '
                         'button:has-text("Submit")',
        "review_button": 'button:has-text("Review"), '
                         'button:has-text("Review and Submit")',

        # === "Apply" entry button (on job detail page) ===
        "apply_button": 'a:has-text("Apply"), '
                        'button:has-text("Apply"), '
                        '[data-automation-id="jobPostingApplyButton"]',
    }

    async def apply(self, page, user_data: dict, resume_path: str,
                    cover_letter: str = "", captcha_handler=None) -> dict:
        """
        Apply to a Workday job posting.

        Args:
            page: Playwright page object
            user_data: Dict with first_name, last_name, email, phone, etc.
            resume_path: Path to resume file
            cover_letter: Optional cover letter text
            captcha_handler: Optional CaptchaHandler instance

        Returns:
            Dict with status: submitted, captcha, failed, or error
        """
        try:
            logger.info(f"WorkdayEngine: Starting application on {page.url}")

            # Wait for page to fully load
            await page.wait_for_load_state("networkidle", timeout=15000)
            await asyncio.sleep(2)  # Extra settle time for Workday's JS

            # === Click Apply button if on job detail page ===
            apply_btn = page.locator(self.SELECTORS["apply_button"])
            if await apply_btn.count() > 0:
                await apply_btn.first.click()
                await page.wait_for_load_state("networkidle", timeout=15000)
                await asyncio.sleep(2)

            # === STEP 1: Autofill with Resume (fills 80%!) ===
            autofill_success = await self._try_autofill_resume(page, resume_path)
            if autofill_success:
                logger.info("WorkdayEngine: Resume autofill successful!")
            else:
                logger.info("WorkdayEngine: No autofill button, filling manually")

            # === STEP 2: Fill remaining empty fields ===
            await self._fill_personal_info(page, user_data)

            # === STEP 3: Navigate through pages (Next → Next → Submit) ===
            max_pages = 10  # Safety limit
            for page_num in range(max_pages):
                # Check for CAPTCHA before proceeding
                if captcha_handler and await captcha_handler.detect(page):
                    logger.warning("WorkdayEngine: CAPTCHA detected!")
                    return {
                        "status": "captcha",
                        "page_url": page.url,
                        "page_number": page_num + 1,
                        "engine": "workday",
                    }

                # Try to fill any fields on current page
                await self._fill_personal_info(page, user_data)

                # Check for Submit button
                submit_btn = page.locator(self.SELECTORS["submit_button"])
                if await submit_btn.count() > 0:
                    await submit_btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=15000)
                    logger.info("WorkdayEngine: Application submitted!")
                    return {
                        "status": "submitted",
                        "engine": "workday",
                        "pages_traversed": page_num + 1,
                    }

                # Check for Review button
                review_btn = page.locator(self.SELECTORS["review_button"])
                if await review_btn.count() > 0:
                    await review_btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=10000)
                    await asyncio.sleep(1)
                    # After review, look for submit
                    submit_btn = page.locator(self.SELECTORS["submit_button"])
                    if await submit_btn.count() > 0:
                        await submit_btn.first.click()
                        await page.wait_for_load_state("networkidle", timeout=15000)
                        return {
                            "status": "submitted",
                            "engine": "workday",
                            "pages_traversed": page_num + 1,
                        }

                # Click Next to go to next page
                next_btn = page.locator(self.SELECTORS["next_button"])
                if await next_btn.count() > 0:
                    await next_btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=15000)
                    await asyncio.sleep(1.5)
                    logger.info(f"WorkdayEngine: Page {page_num + 1} → Next")
                else:
                    # No next, no submit — might be stuck
                    logger.warning("WorkdayEngine: No Next or Submit button found")
                    break

            return {
                "status": "incomplete",
                "engine": "workday",
                "message": "Reached max pages without finding submit button",
            }

        except Exception as e:
            logger.error(f"WorkdayEngine error: {e}")
            return {"status": "error", "engine": "workday", "error": str(e)}

    async def _try_autofill_resume(self, page, resume_path: str) -> bool:
        """Try to click 'Autofill with Resume' and upload the file."""
        try:
            autofill_btn = page.locator(self.SELECTORS["autofill_button"])
            if await autofill_btn.count() > 0:
                await autofill_btn.first.click()
                await asyncio.sleep(1)

                # Upload resume file
                file_input = page.locator(self.SELECTORS["resume_upload"])
                if await file_input.count() > 0:
                    await file_input.first.set_input_files(resume_path)
                    await page.wait_for_load_state("networkidle", timeout=15000)
                    await asyncio.sleep(3)  # Wait for Workday to parse resume
                    return True
            return False
        except Exception as e:
            logger.warning(f"Autofill failed: {e}")
            return False

    async def _fill_personal_info(self, page, user_data: dict):
        """Fill any empty fields on the current page."""
        field_map = {
            "first_name": self.SELECTORS["first_name"],
            "last_name": self.SELECTORS["last_name"],
            "email": self.SELECTORS["email"],
            "phone": self.SELECTORS["phone"],
            "city": self.SELECTORS["city"],
        }

        for field_key, selector in field_map.items():
            if field_key not in user_data or not user_data[field_key]:
                continue
            try:
                element = page.locator(selector).first
                if await element.count() > 0:
                    current_value = await element.input_value()
                    if not current_value.strip():
                        await element.fill(user_data[field_key])
                        await asyncio.sleep(0.3)
            except Exception:
                pass  # Field not on this page, skip
