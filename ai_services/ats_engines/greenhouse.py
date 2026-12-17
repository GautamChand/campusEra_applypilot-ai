"""
Hill Talks — Greenhouse ATS Engine
Handles boards.greenhouse.io applications (tech startups).

Greenhouse is the easiest to automate — single page, clean HTML, standard IDs.
"""

import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class GreenhouseEngine:
    """
    Greenhouse ATS automation using standard HTML id attributes.
    Single-page forms with predictable structure.
    """

    URL_PATTERNS = [
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "greenhouse.io/job",
        "greenhouse.io",
        "grnh.se",
    ]

    SELECTORS = {
        # === Personal Info (standard IDs) ===
        "first_name": '#first_name, input[name="first_name"]',
        "last_name": '#last_name, input[name="last_name"]',
        "email": '#email, input[name="email"]',
        "phone": '#phone, input[name="phone"]',
        "location": '#job_application_location',
        "linkedin": '#job_application_answers_attributes_0_text_value, '
                    'input[placeholder*="LinkedIn" i]',

        # === Resume & Cover Letter ===
        "resume_upload": '#resume_file, #resume, input[type="file"][name*="resume" i], input[type="file"]',
        "cover_letter_upload": '#cover_letter_file, input[type="file"][name*="cover" i]',
        "cover_letter_text": '#cover_letter, textarea[name*="cover_letter" i]',

        # === Submit ===
        "submit_button": '#submit_app, input#submit_app, button#submit_app, '
                         'input[type="submit"], button[type="submit"], '
                         '#submit-button, button:has-text("Submit application"), '
                         'button:has-text("Submit Application"), button:has-text("Submit"), '
                         'input[value*="Submit" i], a:has-text("Apply for this Job"), button:has-text("Apply Now")',

        # === Consent / Checkboxes ===
        "consent_checkbox": 'input[type="checkbox"][name*="consent"], '
                           'input[type="checkbox"][name*="terms"], '
                           'input[type="checkbox"][name*="privacy"]',
    }

    async def apply(self, page, user_data: dict, resume_path: str,
                    cover_letter: str = "", captcha_handler=None) -> dict:
        """
        Apply to a Greenhouse job posting.
        Greenhouse is single-page — fill everything at once and submit.
        """
        try:
            logger.info(f"GreenhouseEngine: Starting application on {page.url}")

            await page.wait_for_load_state("networkidle", timeout=15000)
            await asyncio.sleep(1)

            # Check for CAPTCHA
            if captcha_handler and await captcha_handler.detect(page):
                return {
                    "status": "captcha",
                    "page_url": page.url,
                    "engine": "greenhouse",
                }

            # === Fill Personal Info ===
            await self._safe_fill(page, self.SELECTORS["first_name"],
                                  user_data.get("first_name", ""))
            await self._safe_fill(page, self.SELECTORS["last_name"],
                                  user_data.get("last_name", ""))
            await self._safe_fill(page, self.SELECTORS["email"],
                                  user_data.get("email", ""))
            await self._safe_fill(page, self.SELECTORS["phone"],
                                  user_data.get("phone", ""))
            await self._safe_fill(page, self.SELECTORS["linkedin"],
                                  user_data.get("linkedin", ""))

            # === Upload Resume ===
            if resume_path:
                file_input = page.locator(self.SELECTORS["resume_upload"])
                if await file_input.count() > 0:
                    await file_input.first.set_input_files(resume_path)
                    await asyncio.sleep(1)
                    logger.info("GreenhouseEngine: Resume uploaded")

            # === Fill Cover Letter ===
            if cover_letter:
                cl_text = page.locator(self.SELECTORS["cover_letter_text"])
                if await cl_text.count() > 0:
                    await cl_text.first.fill(cover_letter)
                    logger.info("GreenhouseEngine: Cover letter filled")

            # === Check consent boxes ===
            consent = page.locator(self.SELECTORS["consent_checkbox"])
            consent_count = await consent.count()
            for i in range(consent_count):
                checkbox = consent.nth(i)
                if not await checkbox.is_checked():
                    await checkbox.check()
                    await asyncio.sleep(0.3)

            # === Fill custom question fields (dropdowns, text) ===
            await self._fill_custom_questions(page, user_data)

            # === Submit ===
            submit_btn = page.locator(self.SELECTORS["submit_button"])
            if await submit_btn.count() > 0:
                await submit_btn.first.click()
                await page.wait_for_load_state("networkidle", timeout=15000)
                await asyncio.sleep(2)

                # Check for success indicators
                success = await self._check_success(page)
                if success:
                    logger.info("GreenhouseEngine: Application submitted!")
                    return {"status": "submitted", "engine": "greenhouse"}
                else:
                    return {"status": "submitted_unconfirmed", "engine": "greenhouse"}
            else:
                return {
                    "status": "no_submit",
                    "engine": "greenhouse",
                    "message": "Submit button not found",
                }

        except Exception as e:
            logger.error(f"GreenhouseEngine error: {e}")
            return {"status": "error", "engine": "greenhouse", "error": str(e)}

    async def _safe_fill(self, page, selector: str, value: str):
        """Safely fill a field — skip if not found or already filled."""
        if not value:
            return
        try:
            element = page.locator(selector).first
            if await element.count() > 0:
                current = await element.input_value()
                if not current.strip():
                    await element.fill(value)
                    await asyncio.sleep(0.2)
        except Exception:
            pass

    async def _fill_custom_questions(self, page, user_data: dict):
        """Try to fill common custom question fields."""
        # Greenhouse custom questions use numbered attribute IDs
        # Try to detect and fill text inputs
        custom_inputs = page.locator(
            'input[id*="job_application_answers"], '
            'textarea[id*="job_application_answers"]'
        )
        count = await custom_inputs.count()
        for i in range(count):
            inp = custom_inputs.nth(i)
            try:
                current = await inp.input_value()
                if not current.strip():
                    # Try to get the label
                    inp_id = await inp.get_attribute("id") or ""
                    label = page.locator(f'label[for="{inp_id}"]')
                    if await label.count() > 0:
                        label_text = (await label.inner_text()).lower()
                        if "linkedin" in label_text:
                            await inp.fill(user_data.get("linkedin", ""))
                        elif "website" in label_text or "portfolio" in label_text:
                            await inp.fill(user_data.get("website", ""))
                        elif "salary" in label_text:
                            await inp.fill(user_data.get("salary_expectation", "Negotiable"))
                        elif "start" in label_text and "date" in label_text:
                            await inp.fill(user_data.get("start_date", "Immediately"))
            except Exception:
                pass

    async def _check_success(self, page) -> bool:
        """Check if submission was successful."""
        success_indicators = [
            'text="Thank you"',
            'text="Application submitted"',
            'text="successfully"',
            '.flash-success',
            '#application_confirmation',
        ]
        for indicator in success_indicators:
            try:
                if await page.locator(indicator).count() > 0:
                    return True
            except Exception:
                pass
        return False
