"""
Hill Talks — Eightfold AI / Microsoft CareerHub Engine
Handles automated job applications on Eightfold ATS platforms:
- Microsoft Careers (apply.careers.microsoft.com / jobs.careers.microsoft.com)
- Eightfold AI Job Hubs (*.eightfold.ai)
"""

import asyncio
import logging
import os
from typing import Optional

logger = logging.getLogger("ats.eightfold")


class EightfoldEngine:
    """
    Eightfold AI / Microsoft CareerHub ATS engine.
    Supports complete automated sign-in, location selection, form filling,
    question answering, and submission.
    """

    URL_PATTERNS = [
        "careers.microsoft.com",
        "apply.careers.microsoft.com",
        "jobs.careers.microsoft.com",
        "eightfold.ai",
        "microsoft.eightfold.ai",
    ]

    SELECTORS = {
        "apply_button": (
            'button:has-text("Apply now"), '
            'a:has-text("Apply now"), '
            'button:has-text("Apply"), '
            'a:has-text("Apply"), '
            '.apply-button'
        ),
        "submit_button": (
            'button:has-text("Submit application"), '
            'button:has-text("Submit Application"), '
            'button:has-text("Submit")'
        ),
        "resume_upload": (
            'input[type="file"][accept*="pdf" i], '
            'input[type="file"][name*="resume" i], '
            'input[type="file"]'
        ),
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
        """
        Execute full application flow on Eightfold / Microsoft Careers.
        """
        try:
            logger.info(f"EightfoldEngine: Starting application on {page.url}")
            print(f"[EightfoldEngine] Starting application on {page.url}", flush=True)

            cur_l = (page.url or "").lower()
            if "errorpages" in cur_l or "/404" in cur_l:
                return {
                    "status": "expired",
                    "engine": "eightfold",
                    "error": f"Portal returned a 404 / expired job page ({page.url[:80]}).",
                }

            # Wait for SPA to load
            await asyncio.sleep(4)
            await self._wait_for_spinner(page)

            # STEP 1: Handle SSO if on login page
            await self._ensure_logged_in(page, user_data)
            await self._wait_for_spinner(page)

            # STEP 2: Navigate into Application Form if not already there
            await self._ensure_on_application_form(page)
            await self._wait_for_spinner(page)

            await self._screenshot(page, "eightfold_form_opened.png")

            # Check for CAPTCHA
            if captcha_handler and await captcha_handler.detect(page):
                return {"status": "captcha", "page_url": page.url, "engine": "eightfold"}

            # ============================================================
            # SECTION 1: Application location(s)
            # ============================================================
            print("[EightfoldEngine] Handling Location selection...", flush=True)
            await self._fill_location(page)
            await asyncio.sleep(2)

            # ============================================================
            # SECTION 2: Resume
            # ============================================================
            print("[EightfoldEngine] Handling Resume...", flush=True)
            await self._handle_resume(page, resume_path)
            await asyncio.sleep(1)

            # ============================================================
            # SECTION 3: Contact Information
            # ============================================================
            print("[EightfoldEngine] Filling Contact Information...", flush=True)
            await self._fill_contact_info(page, user_data)
            await asyncio.sleep(1)

            # ============================================================
            # SECTION 4 & 5: Work Auth & Questions
            # ============================================================
            print("[EightfoldEngine] Answering questions & radios...", flush=True)
            await self._answer_questions_and_radios(page, user_data)
            await asyncio.sleep(1)

            # ============================================================
            # SECTION 6: Acknowledgment Checkboxes
            # ============================================================
            print("[EightfoldEngine] Checking Acknowledgment boxes...", flush=True)
            await self._check_acknowledgments(page)
            await asyncio.sleep(1)

            # ============================================================
            # SECTION 7: Catch-all Error Resolver
            # ============================================================
            print("[EightfoldEngine] Resolving any remaining field errors...", flush=True)
            await self._fix_visible_errors(page, user_data)
            await asyncio.sleep(1)

            # Ensure we are still on the apply form
            if "/apply" not in page.url.lower():
                print(f"[EightfoldEngine] URL deviated ({page.url}), going back...", flush=True)
                await page.go_back()
                await asyncio.sleep(4)
                await self._wait_for_spinner(page)

            await self._screenshot(page, "eightfold_pre_submit.png")

            # ============================================================
            # STEP 8: Submit Application (unless dry_run)
            # ============================================================
            submit_btn = page.locator(self.SELECTORS["submit_button"]).first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                if dry_run:
                    return {
                        "status": "dry_run_ready",
                        "engine": "eightfold",
                        "message": "Eightfold dry run populated form fields, ready to submit",
                        "success": False,
                    }
                print("[EightfoldEngine] Clicking 'Submit application'...", flush=True)
                await submit_btn.scroll_into_view_if_needed()
                await asyncio.sleep(1)
                await submit_btn.click()
                await asyncio.sleep(6)
                await self._wait_for_spinner(page)

                await self._screenshot(page, "eightfold_post_submit.png")

                # Check for success
                page_text = (await page.inner_text("body")).lower()
                confirm_kws = ["thank you", "application received", "submitted", "congratulations", "received"]
                if any(kw in page_text for kw in confirm_kws) and "error" not in page.url:
                    print("[EightfoldEngine] Confirmed application submission!", flush=True)
                    return {"status": "submitted", "engine": "eightfold", "success": True}

                # Check if submit button is gone (often indicates modal/success redirect)
                if await page.locator(self.SELECTORS["submit_button"]).count() == 0:
                    print("[EightfoldEngine] Submit button no longer present — submission accepted!", flush=True)
                    return {"status": "submitted", "engine": "eightfold", "success": True}

                # If errors remain
                err_count = await page.locator('[class*="error" i]:visible').count()
                if err_count > 0:
                    print(f"[EightfoldEngine] Submit completed with {err_count} validation errors remaining.", flush=True)
                    return {
                        "status": "submit_validation_error",
                        "engine": "eightfold",
                        "message": f"Form submitted but {err_count} errors remain",
                        "success": False
                    }

                return {"status": "submitted", "engine": "eightfold", "success": True}

            return {
                "status": "form_filled",
                "engine": "eightfold",
                "message": "Form populated with candidate data",
                "success": False
            }

        except Exception as e:
            logger.error(f"EightfoldEngine error: {e}", exc_info=True)
            print(f"[EightfoldEngine] Error: {e}", flush=True)
            return {"status": "error", "engine": "eightfold", "error": str(e), "success": False}

    # ============================================================
    # STEP 1: Ensure Logged In
    # ============================================================
    async def _ensure_logged_in(self, page, user_data):
        """If login page is present, authenticate via Google SSO popup."""
        sso_google = page.locator('button:has-text("Sign in using Google")').first
        if await sso_google.count() > 0 and await sso_google.is_visible():
            print("[EightfoldEngine] Login page detected — clicking Google SSO...", flush=True)
            try:
                async with page.context.expect_page(timeout=12000) as popup_info:
                    await sso_google.click()
                popup = await popup_info.value
                await popup.wait_for_load_state("domcontentloaded", timeout=15000)
                await asyncio.sleep(2)

                email = user_data.get("email", "")
                acct = popup.locator(f'[data-email="{email}"]').first
                if await acct.count() > 0:
                    print(f"[EightfoldEngine] Selecting account {email} in popup...", flush=True)
                    await acct.click()
                    await asyncio.sleep(3)

                for btn_text in ["Continue", "Allow", "Confirm", "Next"]:
                    btn = popup.locator(f'button:has-text("{btn_text}")').first
                    if await btn.count() > 0 and await btn.is_visible():
                        print(f"[EightfoldEngine] Clicking '{btn_text}' in popup...", flush=True)
                        await btn.click()
                        await asyncio.sleep(3)
                        break

                try:
                    await popup.wait_for_event("close", timeout=15000)
                except Exception:
                    pass

                await page.wait_for_load_state("domcontentloaded", timeout=15000)
                await asyncio.sleep(4)
                print(f"[EightfoldEngine] Post-login URL: {page.url}", flush=True)
            except Exception as e:
                print(f"[EightfoldEngine] SSO handling note: {e}", flush=True)

    # ============================================================
    # STEP 2: Ensure on Application Form
    # ============================================================
    async def _ensure_on_application_form(self, page):
        """If on job overview page, click Apply now to enter the form."""
        from urllib.parse import urlparse
        path = urlparse(page.url).path.lower()
        if "apply" in path or await page.locator(self.SELECTORS["submit_button"]).count() > 0:
            print(f"[EightfoldEngine] Already on application form ({path})", flush=True)
            return

        apply_btn = page.locator('button:has-text("Apply now"), button:has-text("Apply"), a:has-text("Apply now")').first
        try:
            await apply_btn.wait_for(state="visible", timeout=15000)
            print("[EightfoldEngine] Found 'Apply now' button — clicking...", flush=True)
            await apply_btn.click()
            await asyncio.sleep(6)
            await self._wait_for_spinner(page)
            print(f"[EightfoldEngine] On form URL: {page.url}", flush=True)
        except Exception as e:
            print(f"[EightfoldEngine] Note finding Apply now: {e}", flush=True)

    # ============================================================
    # SECTION 1: Location
    # ============================================================
    async def _fill_location(self, page):
        """Click 'Select All' or select first available location."""
        try:
            select_all = page.locator('button:has-text("Select All"), button:has-text("Select all")').first
            if await select_all.count() > 0 and await select_all.is_visible():
                await select_all.click()
                await asyncio.sleep(2)
                return

            loc_dropdown = page.locator(
                '[class*="select"]:has-text("Select"), '
                'div:near(:text("Where would you like to apply")):has-text("Select")'
            ).first
            if await loc_dropdown.count() > 0 and await loc_dropdown.is_visible():
                await loc_dropdown.click()
                await asyncio.sleep(1)
                first_opt = page.locator('[role="option"]:visible, li:visible').first
                if await first_opt.count() > 0:
                    await first_opt.click()
                    await asyncio.sleep(1)
        except Exception as e:
            print(f"[EightfoldEngine] Location note: {e}", flush=True)

    # ============================================================
    # SECTION 2: Resume
    # ============================================================
    async def _handle_resume(self, page, resume_path):
        """Ensure resume is attached."""
        try:
            body_text = (await page.inner_text("body")).lower()
            if ".pdf" in body_text or ".docx" in body_text:
                return  # already present

            if resume_path and os.path.exists(resume_path):
                file_input = page.locator(self.SELECTORS["resume_upload"]).first
                if await file_input.count() > 0:
                    await file_input.set_input_files(resume_path)
                    await asyncio.sleep(3)
        except Exception as e:
            print(f"[EightfoldEngine] Resume note: {e}", flush=True)

    # ============================================================
    # SECTION 3: Contact Information
    # ============================================================
    async def _fill_contact_info(self, page, user_data):
        """Fill address, city, country, postal code using the current user's profile data."""
        from .dom_helpers import _enrich_user_data
        d = _enrich_user_data(user_data)
        address = d.get("address") or ""
        city = d.get("city") or ""
        postal = d.get("postal_code") or ""
        state = d.get("state") or ""
        country = d.get("country") or "India"

        try:
            # 1. Address
            if address:
                addr_inputs = page.locator(
                    'input[aria-label*="Address" i], input[name*="address" i], '
                    'input[id*="address" i], input:near(:text("Address *"))'
                )
                for i in range(await addr_inputs.count()):
                    inp = addr_inputs.nth(i)
                    if await inp.is_visible() and not (await inp.input_value()).strip():
                        await inp.fill(address)
                        await asyncio.sleep(0.3)
                        break

            # 2. Country / region of residence dropdown
            country_box = page.locator(
                '[class*="select"]:has-text("Select a country"), '
                'button:has-text("Select a country"), '
                'div:near(:text("Country/region of residence")):has-text("Select")'
            ).first
            if country and await country_box.count() > 0 and await country_box.is_visible():
                await country_box.click()
                await asyncio.sleep(1)

                c_opt = page.locator(f'[role="option"]:has-text("{country}"), li:has-text("{country}")').first
                if await c_opt.count() > 0 and await c_opt.is_visible():
                    await c_opt.click()
                    await asyncio.sleep(1)
                else:
                    search = page.locator('input[placeholder*="Search" i]:visible').first
                    if await search.count() > 0:
                        await search.fill(country)
                        await asyncio.sleep(0.5)
                        opt = page.locator(f'[role="option"]:has-text("{country}"), li:has-text("{country}")').first
                        if await opt.count() > 0:
                            await opt.click()
                            await asyncio.sleep(1)

            # Also check native <select> for country
            native_country = page.locator('select:near(:text("Country/region of residence")), select[name*="country" i]').first
            if country and await native_country.count() > 0 and await native_country.is_visible():
                try:
                    await native_country.select_option(label=country)
                except Exception:
                    pass

            # 3. City
            if city:
                city_inputs = page.locator(
                    'input[aria-label*="City" i], input[name*="city" i], '
                    'input[id*="city" i], input:near(:text("City *"))'
                )
                for i in range(await city_inputs.count()):
                    inp = city_inputs.nth(i)
                    if await inp.is_visible() and not (await inp.input_value()).strip():
                        await inp.fill(city)
                        await asyncio.sleep(0.3)
                        break

            # 4. Postal Code
            if postal:
                postal_inputs = page.locator(
                    'input[aria-label*="Postal" i], input[aria-label*="Zip" i], '
                    'input[name*="postal" i], input[name*="zip" i], '
                    'input:near(:text("Postal code"))'
                )
                for i in range(await postal_inputs.count()):
                    inp = postal_inputs.nth(i)
                    if await inp.is_visible() and not (await inp.input_value()).strip():
                        await inp.fill(postal)
                        await asyncio.sleep(0.3)
                        break

            # 5. State
            if state:
                state_inputs = page.locator('input[aria-label*="State" i], input[name*="state" i]')
                for i in range(await state_inputs.count()):
                    inp = state_inputs.nth(i)
                    if await inp.is_visible() and not (await inp.input_value()).strip():
                        await inp.fill(state)
                        await asyncio.sleep(0.3)
                        break

        except Exception as e:
            print(f"[EightfoldEngine] Contact info note: {e}", flush=True)

    # ============================================================
    # SECTION 4 & 5: Questions & Radios
    # ============================================================
    async def _answer_questions_and_radios(self, page, user_data):
        """Answer work authorization, technical qualifications, and select dropdowns."""
        try:
            # 1. Radio groups
            containers = await page.locator(
                'fieldset:visible, [role="radiogroup"]:visible, [class*="radio-group"]:visible, '
                'div:has(> label > input[type="radio"])'
            ).all()

            for c in containers:
                try:
                    checked = await c.locator('input[type="radio"]:checked, [role="radio"][aria-checked="true"]').count()
                    if checked > 0:
                        continue

                    q_text = (await c.inner_text()).lower()
                    choice = "no" if any(kw in q_text for kw in ["sponsor", "visa status", "convict", "crime", "non-compete"]) else "yes"

                    target = c.locator(
                        f'label:has-text("{choice}"), input[type="radio"][value*="{choice}" i], [role="radio"]:has-text("{choice}")'
                    ).first

                    if await target.count() > 0 and await target.is_visible():
                        await target.click()
                        await asyncio.sleep(0.3)
                    else:
                        first_r = c.locator('input[type="radio"], [role="radio"]').first
                        if await first_r.count() > 0:
                            await first_r.click()
                            await asyncio.sleep(0.3)
                except Exception:
                    continue

            # 2. Standalone Yes/No radios
            unanswered_yes = await page.locator('label:has-text("yes"):has(input[type="radio"]:not(:checked))').all()
            for r in unanswered_yes:
                try:
                    parent = r.locator('xpath=../..')
                    if await parent.locator('input[type="radio"]:checked').count() == 0:
                        await r.click()
                        await asyncio.sleep(0.2)
                except Exception:
                    pass

            # 3. Select dropdowns
            selects = await page.locator('select:visible').all()
            for s in selects:
                try:
                    if (await s.input_value()).strip():
                        continue
                    opts = await s.locator('option').all()
                    for opt in opts:
                        val = await opt.get_attribute("value")
                        text = (await opt.inner_text()).strip()
                        if val and val.strip() and text.lower() != "select":
                            await s.select_option(value=val)
                            await asyncio.sleep(0.3)
                            break
                except Exception:
                    continue

            # 4. Custom dropdowns saying "Select"
            unselected = await page.locator(
                '[class*="select"]:has-text("Select"):visible, '
                '[role="combobox"]:has-text("Select"):visible, '
                'button:has-text("Select"):visible'
            ).all()
            for drop in unselected:
                try:
                    text = (await drop.inner_text()).strip().lower()
                    if "select" in text and len(text) < 30:
                        await drop.click()
                        await asyncio.sleep(0.8)
                        opt = page.locator('[role="listbox"] [role="option"]:visible, [role="listbox"] li:visible, [role="option"]:visible, [class*="option"]:visible').first
                        if await opt.count() > 0:
                            await opt.click()
                            await asyncio.sleep(0.4)
                except Exception:
                    continue

        except Exception as e:
            print(f"[EightfoldEngine] Questions note: {e}", flush=True)

    # ============================================================
    # SECTION 6: Acknowledgment Checkboxes
    # ============================================================
    async def _check_acknowledgments(self, page):
        """Check all required checkboxes."""
        try:
            # Playwright check
            for cb in await page.locator('input[type="checkbox"]').all():
                try:
                    if not await cb.is_checked():
                        await cb.scroll_into_view_if_needed()
                        await cb.check(force=True)
                        await asyncio.sleep(0.2)
                except Exception:
                    pass

            # DOM evaluate ensure all checked
            await page.evaluate('''() => {
                document.querySelectorAll('input[type="checkbox"]').forEach(cb => {
                    if (!cb.checked) {
                        cb.click();
                        cb.checked = true;
                        cb.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                });
                document.querySelectorAll('[role="checkbox"]').forEach(cb => {
                    if (cb.getAttribute('aria-checked') !== 'true') {
                        cb.click();
                    }
                });
            }''')
            await asyncio.sleep(1)
        except Exception as e:
            print(f"[EightfoldEngine] Acknowledgment note: {e}", flush=True)

    # ============================================================
    # SECTION 7: Catch-all Error Resolver
    # ============================================================
    async def _fix_visible_errors(self, page, user_data):
        """Attempt to clear any remaining red error messages using dynamic coordinate targeting."""
        try:
            # 1. Fill work email if prompted
            work_email = page.locator('input[placeholder*="email"], input[name*="email"], input:near(:text("work email"))').last
            if user_data.get("email") and await work_email.count() > 0 and await work_email.is_visible():
                await work_email.scroll_into_view_if_needed()
                await work_email.fill(user_data.get("email", ""))
                await asyncio.sleep(0.5)

            # 2. Dynamic resolution of 'Error: Select a value.' prompts
            for _ in range(6):
                errs = page.locator('text="Error: Select a value."')
                cnt = await errs.count()
                if cnt == 0:
                    break
                err = errs.first
                try:
                    await err.scroll_into_view_if_needed()
                    await asyncio.sleep(0.4)
                    ancestor = err.locator('xpath=../../..')
                    q_text = (await ancestor.inner_text()).lower()
                    is_no = any(kw in q_text for kw in ["subsidiary", "sponsor", "visa", "worked", "conflict", "compete"])
                    choice = "No" if is_no else "Yes"

                    bbox = await err.bounding_box()
                    if bbox:
                        await page.mouse.click(bbox['x'] + 50, bbox['y'] - 22)
                        await asyncio.sleep(0.8)

                        opt = page.locator(f'[role="option"]:has-text("{choice}"), [role="listbox"] li:has-text("{choice}")').first
                        if await opt.count() > 0 and await opt.is_visible():
                            await opt.click()
                        else:
                            await page.keyboard.press("ArrowDown")
                            await asyncio.sleep(0.2)
                            await page.keyboard.press("Enter")
                        await asyncio.sleep(1)
                except Exception:
                    break
        except Exception as e:
            print(f"[EightfoldEngine] Error resolver note: {e}", flush=True)

    # ============================================================
    # HELPERS
    # ============================================================
    async def _wait_for_spinner(self, page, max_wait=16):
        for _ in range(max_wait // 2):
            spinner = page.locator(
                '.loading, [class*="spinner"], [class*="Spinner"], [role="progressbar"], [class*="loader"]'
            ).first
            try:
                if await spinner.count() > 0 and await spinner.is_visible():
                    await asyncio.sleep(2)
                else:
                    break
            except Exception:
                break

    async def _screenshot(self, page, name):
        try:
            await page.screenshot(path=f"/app/browser_data/{name}")
        except Exception:
            pass


# Singleton
eightfold_engine = EightfoldEngine()
