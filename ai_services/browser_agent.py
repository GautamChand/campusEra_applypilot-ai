"""
Hill Talks — Browser Job Agent
Playwright-based persistent browser context manager.

Two-Phase Architecture:
  Phase 1 (Setup): Launch headed browser → user logs into Google, LinkedIn, etc.
                    → sessions saved to browser_data/ volume
  Phase 2 (Apply): Load saved sessions → navigate to job URL → ATS engine fills form
                    → handle CAPTCHAs → submit
"""

import asyncio
import os
import json
import logging
from typing import Optional, Dict
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Browser data persistence directory
BROWSER_DATA_DIR = os.environ.get("BROWSER_DATA_DIR", "/app/browser_data")
RESUME_DIR = os.environ.get("RESUME_DIR", "/app/resumes")


class BrowserJobAgent:
    """
    Playwright-based job application agent with persistent browser sessions.
    Supports Workday, Greenhouse, and generic form filling.
    """

    def __init__(self):
        self._playwright = None
        self._browser = None
        self._setup_mode = False
        self._applying = False
        self._captcha_pending = False

    async def _ensure_playwright(self):
        """Lazy-init Playwright."""
        if self._playwright is None:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()

    async def setup_sessions(self, headed: bool = True) -> dict:
        """
        Phase 1: Launch a browser on the virtual display for VNC streaming.
        The noVNC client in the web UI connects to this display, letting users
        interact with the browser directly in their web page.

        Returns:
            Dict with status, vnc_url for frontend to connect.
        """
        try:
            await self._ensure_playwright()
            os.makedirs(BROWSER_DATA_DIR, exist_ok=True)

            # Close existing setup browser if any
            if self._browser and self._setup_mode:
                try:
                    await self._browser.close()
                except Exception:
                    pass
                self._browser = None
                self._setup_mode = False

            # Clean stale lock files (from prior crashes or container restarts)
            for lock_name in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
                lock_path = os.path.join(BROWSER_DATA_DIR, lock_name)
                try:
                    if os.path.exists(lock_path):
                        os.remove(lock_path)
                except Exception:
                    pass

            # Ensure DISPLAY is set for Xvfb
            display = os.environ.get("DISPLAY", ":99")
            os.environ["DISPLAY"] = display

            # Start dbus if not running (needed for Chromium in Docker)
            import subprocess
            try:
                os.makedirs("/run/dbus", exist_ok=True)
                subprocess.Popen(
                    ["dbus-daemon", "--config-file=/usr/share/dbus-1/system.conf", "--fork"],
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass

            # Use a separate clean profile for VNC setup (avoids corruption from old data)
            self._vnc_profile = "/tmp/vnc_browser_profile"
            os.makedirs(self._vnc_profile, exist_ok=True)

            # If we have existing state.json, load cookies into the clean profile
            state_path = os.path.join(BROWSER_DATA_DIR, "state.json")
            storage_state = state_path if os.path.exists(state_path) else None

            # Launch on virtual display (Xvfb) — headed works because Xvfb provides a screen
            self._browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=self._vnc_profile,
                headless=False,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                timezone_id="Asia/Kolkata",
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--disable-software-rasterizer",
                    "--start-maximized",
                ],
                ignore_default_args=["--enable-automation"],
            )

            self._setup_mode = True

            # Open login pages in tabs
            portals = {
                "Google": "https://accounts.google.com",
                "LinkedIn": "https://www.linkedin.com/login",
                "Microsoft": "https://login.microsoftonline.com",
            }

            pages_opened = []
            for name, url in portals.items():
                page = await self._browser.new_page()
                await page.goto(url)
                pages_opened.append(name)

            return {
                "success": True,
                "message": "Browser launched! You can see and interact with it below.",
                "vnc_url": "/vnc/?autoconnect=true&resize=scale",
                "portals_opened": pages_opened,
                "instructions": [
                    "1. Log into Google in the browser canvas below",
                    "2. Log into LinkedIn directly",
                    "3. Log into any other job portals you use",
                    "4. When done, click 'Save Sessions' below the browser",
                ],
            }

        except Exception as e:
            logger.error(f"Setup failed: {e}")
            return {"success": False, "error": str(e)}

    async def save_and_close_setup(self) -> dict:
        """Save browser sessions and close the setup browser."""
        try:
            if self._browser:
                # Save explicit Playwright storage state (cookies + localStorage)
                state_path = os.path.join(BROWSER_DATA_DIR, "state.json")
                await self._browser.storage_state(path=state_path)
                logger.info(f"Saved storage state to {state_path}")

                await self._browser.close()
                self._browser = None
                self._setup_mode = False

                has_sessions = os.path.exists(BROWSER_DATA_DIR) and \
                    len(os.listdir(BROWSER_DATA_DIR)) > 0

                return {
                    "success": True,
                    "message": "Sessions saved! Your agent can now apply to jobs.",
                    "sessions_saved": has_sessions,
                    "browser_data_path": BROWSER_DATA_DIR,
                }
            return {"success": False, "error": "No browser session to save"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def import_cookies(self, cookies: list) -> dict:
        """Directly import cookies into the persistent browser context."""
        try:
            await self._ensure_playwright()
            os.makedirs(BROWSER_DATA_DIR, exist_ok=True)
            browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=BROWSER_DATA_DIR,
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            await browser.add_cookies(cookies)
            state_path = os.path.join(BROWSER_DATA_DIR, "state.json")
            await browser.storage_state(path=state_path)
            await browser.close()
            return {"success": True, "message": f"Imported {len(cookies)} cookies successfully"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def authenticate_portal(
        self,
        portal: str,
        email: str,
        password: str,
        otp_code: str = "",
    ) -> dict:
        """
        Automated headless login for job portals and SSO accounts (Google, LinkedIn, Microsoft).
        Saves session cookies into BROWSER_DATA_DIR/state.json without needing a desktop GUI.
        """
        try:
            await self._ensure_playwright()
            os.makedirs(BROWSER_DATA_DIR, exist_ok=True)

            browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=BROWSER_DATA_DIR,
                headless=True,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                timezone_id="Asia/Kolkata",
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                ignore_default_args=["--enable-automation"],
            )

            page = browser.pages[0] if browser.pages else await browser.new_page()

            if portal.lower() == "google":
                await page.goto("https://accounts.google.com/signin", wait_until="domcontentloaded")
                await asyncio.sleep(2)

                # Enter email
                email_input = page.locator('input[type="email"], #identifierId').first
                if await email_input.count() > 0:
                    await email_input.fill(email)
                    await page.click('button:has-text("Next"), #identifierNext')
                    await asyncio.sleep(3)

                # Enter password
                pwd_input = page.locator('input[type="password"], [name="Passwd"]').first
                if await pwd_input.count() > 0 and await pwd_input.is_visible():
                    await pwd_input.fill(password)
                    await page.click('button:has-text("Next"), #passwordNext')
                    await asyncio.sleep(4)

                # Handle 2FA / OTP if prompted
                if otp_code:
                    otp_input = page.locator('input[type="tel"], #idvPin, input[name="totpPin"]').first
                    if await otp_input.count() > 0:
                        await otp_input.fill(otp_code)
                        await page.click('button:has-text("Next"), #idvPreregisteredPhoneNext')
                        await asyncio.sleep(4)

                # Check if 2FA prompt is currently blocking
                two_factor = page.locator('text=2-Step Verification, text=Check your phone, #idvPin').first
                if await two_factor.count() > 0 and not otp_code:
                    await browser.close()
                    return {
                        "success": False,
                        "status": "otp_required",
                        "message": "Google requires 2-Step Verification. Please enter the OTP/code sent to your device.",
                    }

                logger.info("Google sign-in complete. Now completing Microsoft CareerHub SSO...")

                # ---- Also complete Eightfold/Microsoft OAuth so apply flow doesn't need login ----
                try:
                    await page.goto(
                        "https://apply.careers.microsoft.com/careerhub/explore/jobs",
                        wait_until="domcontentloaded",
                    )
                    await asyncio.sleep(3)

                    # Check if sign-in page is shown
                    sso_google = page.locator('button:has-text("Sign in using Google")').first
                    if await sso_google.count() > 0 and await sso_google.is_visible():
                        logger.info("Microsoft CareerHub sign-in page detected, clicking Google SSO")

                        # Click and handle the OAuth popup
                        try:
                            async with browser.expect_page(timeout=10000) as popup_info:
                                await sso_google.click()
                            popup = await popup_info.value
                            await popup.wait_for_load_state("domcontentloaded", timeout=15000)
                            await asyncio.sleep(2)
                            logger.info(f"OAuth popup opened: {popup.url[:80]}...")

                            # Select account if chooser is shown
                            acct = popup.locator(f'[data-email="{email}"]').first
                            if await acct.count() > 0:
                                logger.info(f"Selecting account {email}")
                                await acct.click()
                                await asyncio.sleep(3)
                            else:
                                # Try clicking any email-like text
                                acct2 = popup.locator(f'div:has-text("{email}")').first
                                if await acct2.count() > 0:
                                    await acct2.click()
                                    await asyncio.sleep(3)

                            # Handle consent buttons
                            for btn_txt in ["Continue", "Allow", "Confirm", "Next"]:
                                cb = popup.locator(f'button:has-text("{btn_txt}")').first
                                try:
                                    if await cb.count() > 0 and await cb.is_visible():
                                        logger.info(f"Clicking '{btn_txt}' in OAuth popup")
                                        await cb.click()
                                        await asyncio.sleep(3)
                                        break
                                except Exception:
                                    pass

                            # Wait for popup to close
                            try:
                                await popup.wait_for_event("close", timeout=15000)
                            except Exception:
                                pass

                            await asyncio.sleep(3)
                            logger.info(f"Post-OAuth main page URL: {page.url}")

                        except Exception as pe:
                            logger.warning(f"Eightfold OAuth popup error: {pe}")
                    else:
                        logger.info("Already authenticated with Microsoft CareerHub")
                except Exception as msft_err:
                    logger.warning(f"Microsoft CareerHub SSO step skipped: {msft_err}")

            elif portal.lower() == "linkedin":
                await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
                await asyncio.sleep(2)
                await page.fill('#username', email)
                await page.fill('#password', password)
                await page.click('button[type="submit"]')
                await asyncio.sleep(4)

            # Save state
            state_path = os.path.join(BROWSER_DATA_DIR, "state.json")
            await browser.storage_state(path=state_path)

            # Take a screenshot for debugging
            try:
                await page.screenshot(path=os.path.join(BROWSER_DATA_DIR, "auth_result.png"))
            except Exception:
                pass

            await browser.close()

            return {
                "success": True,
                "status": "authenticated",
                "portal": portal,
                "message": f"Successfully authenticated {portal} session (including Microsoft CareerHub)!",
            }

        except Exception as e:
            logger.error(f"Portal authentication error ({portal}): {e}")
            return {"success": False, "error": str(e)}

    async def check_session_status(self) -> dict:
        """Check if saved browser sessions exist and are usable."""
        has_data = os.path.exists(BROWSER_DATA_DIR) and \
            len(os.listdir(BROWSER_DATA_DIR)) > 0

        # Check for specific portal cookies
        portal_status = {}
        if has_data:
            try:
                await self._ensure_playwright()
                browser = await self._playwright.chromium.launch_persistent_context(
                    user_data_dir=BROWSER_DATA_DIR,
                    headless=True,
                    args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                    ignore_default_args=["--enable-automation"],
                )
                cookies = await browser.cookies()

                # Check for known portal cookies
                for cookie in cookies:
                    domain = cookie.get("domain", "")
                    if "google" in domain:
                        portal_status["Google"] = True
                    elif "linkedin" in domain:
                        portal_status["LinkedIn"] = True
                    elif "microsoft" in domain or "workday" in domain:
                        portal_status["Microsoft/Workday"] = True

                await browser.close()
            except Exception as e:
                logger.warning(f"Session check error: {e}")

        return {
            "has_sessions": has_data,
            "portals": portal_status,
            "setup_required": not has_data,
        }

    async def apply_to_job(
        self,
        job_url: str,
        user_data: dict,
        resume_path: str,
        cover_letter: str = "",
        sender_email: str = "",
        sender_password: str = "",
    ) -> dict:
        """
        Phase 2: Apply to a job using saved browser sessions.

        1. Load persistent context (already logged in)
        2. Navigate to job URL
        3. Detect ATS type (Workday/Greenhouse/Generic)
        4. Fill application form
        5. Handle CAPTCHAs (pause + notify)
        6. Submit

        Args:
            job_url: The application URL
            user_data: Dict with first_name, last_name, email, phone, etc.
            resume_path: Path to resume PDF/DOCX
            cover_letter: Generated cover letter text
            sender_email: User's email (for CAPTCHA notifications)
            sender_password: App password (for CAPTCHA notifications)

        Returns:
            Dict with status, engine used, and details
        """
        if self._applying:
            return {"success": False, "error": "Another application is in progress"}

        self._applying = True
        browser = None

        try:
            await self._ensure_playwright()

            # Ensure browser data directory exists
            os.makedirs(BROWSER_DATA_DIR, exist_ok=True)
            state_path = os.path.join(BROWSER_DATA_DIR, "state.json")
            has_state = os.path.exists(state_path)
            logger.info(f"Launching browser. state.json available: {has_state}")

            # Use state.json for cookies (portable across Windows Chrome → Linux Chromium)
            if has_state:
                import json
                with open(state_path) as f:
                    state_data = json.load(f)
                logger.info(f"Loading {len(state_data.get('cookies', []))} cookies from state.json")

                # Launch a fresh context with state.json (not persistent - avoids DPAPI issues)
                browser = await self._playwright.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                    ],
                )
                context = await browser.new_context(
                    storage_state=state_path,
                    viewport={"width": 1280, "height": 800},
                    locale="en-US",
                    timezone_id="Asia/Kolkata",
                )
                # Wrap context to have same close API as persistent context
                browser = context
            else:
                # Fallback to persistent context
                browser = await self._playwright.chromium.launch_persistent_context(
                    user_data_dir=BROWSER_DATA_DIR,
                    headless=True,
                    viewport={"width": 1280, "height": 800},
                    locale="en-US",
                    timezone_id="Asia/Kolkata",
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                    ],
                    ignore_default_args=["--enable-automation"],
                )

            page = await browser.new_page()

            # Navigate to job URL
            logger.info(f"Navigating to: {job_url}")
            await page.goto(job_url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(2)

            # Detect ATS and get the right engine
            from ats_engines import router
            from captcha_handler import captcha_handler

            engine = router.detect_engine(job_url)
            engine_name = engine.__class__.__name__

            logger.info(f"Using engine: {engine_name}")

            # Run the ATS engine
            result = await engine.apply(
                page=page,
                user_data=user_data,
                resume_path=resume_path,
                cover_letter=cover_letter,
                captcha_handler=captcha_handler,
            )

            # Handle CAPTCHA result
            if result.get("status") == "captcha":
                self._captcha_pending = True
                logger.warning(f"CAPTCHA encountered on {engine_name}")

                # Send email notification
                if sender_email and sender_password:
                    await captcha_handler.notify_user_email(
                        sender_email=sender_email,
                        sender_password=sender_password,
                        job_url=job_url,
                        company=user_data.get("company", "Unknown"),
                        job_title=user_data.get("job_title", "Unknown"),
                    )

                # Wait for user to solve (10 minute timeout)
                solved = await captcha_handler.wait_for_resolution(page, timeout=600)

                if solved:
                    # CAPTCHA solved — try to submit
                    submit_selectors = [
                        'button[type="submit"]',
                        'button:has-text("Submit")',
                        'button:has-text("Apply")',
                    ]
                    for sel in submit_selectors:
                        btn = page.locator(sel)
                        if await btn.count() > 0:
                            await btn.first.click()
                            await page.wait_for_load_state("networkidle", timeout=15000)
                            break

                    result = {
                        "status": "submitted_after_captcha",
                        "engine": engine_name,
                        "captcha_solved": True,
                    }
                else:
                    result = {
                        "status": "captcha_timeout",
                        "engine": engine_name,
                        "message": "CAPTCHA not solved within 10 minutes",
                    }

                self._captcha_pending = False

            # Take a screenshot for records
            screenshot_path = os.path.join(
                BROWSER_DATA_DIR,
                f"apply_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )
            try:
                await page.screenshot(path=screenshot_path, full_page=False)
                result["screenshot"] = screenshot_path
            except Exception:
                pass

            result["success"] = result.get("status") in [
                "submitted", "submitted_unconfirmed", "submitted_after_captcha"
            ]
            result["job_url"] = job_url

            return result

        except Exception as e:
            logger.error(f"Browser apply error: {e}")
            return {
                "success": False,
                "status": "error",
                "error": str(e),
                "job_url": job_url,
            }

        finally:
            self._applying = False
            if browser:
                try:
                    await browser.close()
                except Exception:
                    pass

    async def cleanup(self):
        """Cleanup Playwright resources."""
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass


# Singleton instance
browser_agent = BrowserJobAgent()
