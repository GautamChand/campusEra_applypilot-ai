"""
Hill Talks — Generic Form Engine (Tier 3 Fallback)
Uses regex label matching to fill unknown job application forms.
Zero API cost — pure pattern matching.
"""

import asyncio
import re
import logging
from typing import Optional, List

logger = logging.getLogger(__name__)


class GenericFormEngine:
    """
    Regex-based form filler for unknown job portals.
    Scans labels, placeholders, aria-labels, and name attributes
    to match form fields to user data.
    """

    URL_PATTERNS = []  # Matches everything (fallback)

    # Regex patterns to detect field types from labels/placeholders
    FIELD_PATTERNS = {
        "first_name": re.compile(
            r"first[\s_-]?name|given[\s_-]?name|fname|vorname",
            re.IGNORECASE
        ),
        "last_name": re.compile(
            r"last[\s_-]?name|surname|family[\s_-]?name|lname|nachname",
            re.IGNORECASE
        ),
        "full_name": re.compile(
            r"^full[\s_-]?name$|^your[\s_-]?name$|^name$|^applicant",
            re.IGNORECASE
        ),
        "email": re.compile(
            r"e[\s_-]?mail|email[\s_-]?address",
            re.IGNORECASE
        ),
        "phone": re.compile(
            r"phone|mobile|contact[\s_-]?number|tel(?:ephone)?|cell",
            re.IGNORECASE
        ),
        "linkedin": re.compile(
            r"linkedin|linked[\s_-]?in",
            re.IGNORECASE
        ),
        "website": re.compile(
            r"website|portfolio|personal[\s_-]?url|github",
            re.IGNORECASE
        ),
        "cover_letter": re.compile(
            r"cover[\s_-]?letter|motivation|why[\s_-]?(?:do[\s_-]?you|are[\s_-]?you|should)",
            re.IGNORECASE
        ),
        "salary": re.compile(
            r"salary|compensation|pay[\s_-]?expect|ctc",
            re.IGNORECASE
        ),
        "experience_years": re.compile(
            r"years?[\s_-]?(?:of[\s_-]?)?exp|experience[\s_-]?(?:in[\s_-]?)?years?|total[\s_-]?exp",
            re.IGNORECASE
        ),
        "location": re.compile(
            r"city|location|current[\s_-]?location|where[\s_-]?(?:are[\s_-]?you|do[\s_-]?you)",
            re.IGNORECASE
        ),
        "start_date": re.compile(
            r"start[\s_-]?date|available|when[\s_-]?can[\s_-]?you|earliest[\s_-]?date",
            re.IGNORECASE
        ),
        "education": re.compile(
            r"degree|education|qualification|university|college",
            re.IGNORECASE
        ),
    }

    # Patterns to identify resume file upload fields
    RESUME_PATTERNS = re.compile(
        r"resume|cv|curriculum|upload[\s_-]?(?:your[\s_-]?)?(?:resume|cv|file)",
        re.IGNORECASE
    )

    # Patterns to identify submit buttons
    SUBMIT_PATTERNS = re.compile(
        r"submit|apply|send[\s_-]?application|complete|finish",
        re.IGNORECASE
    )

    async def apply(self, page, user_data: dict, resume_path: str,
                    cover_letter: str = "", captcha_handler=None) -> dict:
        """
        Apply to a job using regex-based form detection.
        Scans all form elements and matches them to user data.
        """
        try:
            logger.info(f"GenericFormEngine: Scanning form on {page.url}")

            await page.wait_for_load_state("networkidle", timeout=15000)
            await asyncio.sleep(1)

            # Check for CAPTCHA
            if captcha_handler and await captcha_handler.detect(page):
                return {
                    "status": "captcha",
                    "page_url": page.url,
                    "engine": "generic",
                }

            fields_filled = 0

            # === Step 1: Find and fill text inputs ===
            inputs = await page.locator(
                'input[type="text"], input[type="email"], input[type="tel"], '
                'input[type="url"], input[type="number"], input:not([type])'
            ).all()

            for inp in inputs:
                field_type = await self._identify_field(page, inp)
                if field_type and field_type in user_data and user_data[field_type]:
                    try:
                        current = await inp.input_value()
                        if not current.strip():
                            await inp.fill(str(user_data[field_type]))
                            fields_filled += 1
                            await asyncio.sleep(0.2)
                    except Exception:
                        pass

            # === Step 2: Find and fill textareas ===
            textareas = await page.locator('textarea').all()
            for ta in textareas:
                field_type = await self._identify_field(page, ta)
                if field_type == "cover_letter" and cover_letter:
                    try:
                        current = await ta.input_value()
                        if not current.strip():
                            await ta.fill(cover_letter)
                            fields_filled += 1
                    except Exception:
                        pass
                elif field_type and field_type in user_data:
                    try:
                        current = await ta.input_value()
                        if not current.strip():
                            await ta.fill(str(user_data[field_type]))
                            fields_filled += 1
                    except Exception:
                        pass

            # === Step 3: Upload resume ===
            if resume_path:
                file_inputs = await page.locator('input[type="file"]').all()
                resume_uploaded = False
                for fi in file_inputs:
                    # Check if this file input is for resume
                    fi_context = await self._get_element_context(page, fi)
                    if self.RESUME_PATTERNS.search(fi_context):
                        try:
                            await fi.set_input_files(resume_path)
                            resume_uploaded = True
                            fields_filled += 1
                            logger.info("GenericFormEngine: Resume uploaded")
                            break
                        except Exception:
                            pass

                # If no resume-specific input found, use the first file input
                if not resume_uploaded and file_inputs:
                    try:
                        await file_inputs[0].set_input_files(resume_path)
                        fields_filled += 1
                    except Exception:
                        pass

            # === Step 4: Check consent checkboxes ===
            checkboxes = await page.locator(
                'input[type="checkbox"][name*="consent"], '
                'input[type="checkbox"][name*="agree"], '
                'input[type="checkbox"][name*="terms"], '
                'input[type="checkbox"][name*="privacy"]'
            ).all()
            for cb in checkboxes:
                try:
                    if not await cb.is_checked():
                        await cb.check()
                except Exception:
                    pass

            # === Step 5: Find and click submit button ===
            submit_btn = await self._find_submit_button(page)
            if submit_btn:
                await submit_btn.click()
                await page.wait_for_load_state("networkidle", timeout=15000)
                await asyncio.sleep(2)
                logger.info(f"GenericFormEngine: Submitted! ({fields_filled} fields filled)")
                return {
                    "status": "submitted",
                    "engine": "generic",
                    "fields_filled": fields_filled,
                }
            else:
                return {
                    "status": "no_submit",
                    "engine": "generic",
                    "fields_filled": fields_filled,
                    "message": "Could not find submit button",
                }

        except Exception as e:
            logger.error(f"GenericFormEngine error: {e}")
            return {"status": "error", "engine": "generic", "error": str(e)}

    async def _identify_field(self, page, element) -> Optional[str]:
        """Identify what type of field an element is based on context clues."""
        context = await self._get_element_context(page, element)
        if not context:
            return None

        for field_type, pattern in self.FIELD_PATTERNS.items():
            if pattern.search(context):
                return field_type
        return None

    async def _get_element_context(self, page, element) -> str:
        """Get text context around an element (label, placeholder, name, aria)."""
        parts = []
        try:
            # Get direct attributes
            for attr in ["placeholder", "name", "id", "aria-label", "title"]:
                val = await element.get_attribute(attr)
                if val:
                    parts.append(val)

            # Get associated label
            el_id = await element.get_attribute("id")
            if el_id:
                label = page.locator(f'label[for="{el_id}"]')
                if await label.count() > 0:
                    parts.append(await label.inner_text())

            # Get parent label
            parent_label = element.locator("xpath=ancestor::label")
            if await parent_label.count() > 0:
                parts.append(await parent_label.inner_text())

        except Exception:
            pass

        return " ".join(parts)

    async def _find_submit_button(self, page):
        """Find the submit/apply button on the page."""
        # Try standard submit buttons first
        for selector in [
            'button[type="submit"]',
            'input[type="submit"]',
            'button:has-text("Submit")',
            'button:has-text("Apply")',
            'button:has-text("Send")',
            'a:has-text("Submit Application")',
        ]:
            btn = page.locator(selector)
            if await btn.count() > 0:
                return btn.first

        # Try matching button text with regex
        buttons = await page.locator('button, input[type="button"]').all()
        for btn in buttons:
            try:
                text = await btn.inner_text()
                if self.SUBMIT_PATTERNS.search(text):
                    return btn
            except Exception:
                pass

        return None
