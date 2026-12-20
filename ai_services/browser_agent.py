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
import re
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
    Playwright-based job application agent with per-user isolated browser sessions.
    Supports Workday, Greenhouse, Eightfold, and generic form filling.
    """

    def __init__(self):
        self._playwright = None
        self._browser = None
        self._setup_mode = False
        self._setup_user_id: Optional[str] = None
        self._setup_started_at: Optional[datetime] = None
        self._setup_lock = asyncio.Lock()
        self._browser_launch_lock = asyncio.Lock()
        self._warm_browser = None
        self._user_locks: Dict[str, asyncio.Lock] = {}
        self._user_progress: Dict[str, Dict] = {}
        self._captcha_pending = False

    async def _get_warm_browser(self):
        """Reuse a single headless Chromium binary and isolate each user via fresh BrowserContext."""
        async with self._browser_launch_lock:
            await self._ensure_playwright()
            if self._warm_browser is None or not self._warm_browser.is_connected():
                channel = os.environ.get("PLAYWRIGHT_CHANNEL") or None
                launch_kwargs = {
                    "headless": True,
                    "args": [
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                    ],
                }
                if channel:
                    launch_kwargs["channel"] = channel
                self._warm_browser = await self._playwright.chromium.launch(**launch_kwargs)
            return self._warm_browser

    def _set_progress(self, user_id: Optional[str], stage: str, step: str, detail: str = ""):
        key = self._safe_user_id(user_id)
        self._user_progress[key] = {
            "active": True,
            "stage": stage,
            "step": step,
            "detail": detail,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_progress(self, user_id: Optional[str]) -> Dict:
        key = self._safe_user_id(user_id)
        return self._user_progress.get(key, {"active": False, "stage": "", "step": "Idle", "detail": ""})

    def _safe_user_id(self, user_id: Optional[str]) -> str:
        """Sanitize user_id into a safe directory name."""
        if not user_id:
            return "default"
        cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(user_id))
        return cleaned[:80] or "default"

    def _get_user_data_dir(self, user_id: Optional[str]) -> str:
        """Return isolated browser data directory for a specific user."""
        safe_id = self._safe_user_id(user_id)
        if safe_id == "default":
            return BROWSER_DATA_DIR
        return os.path.join(BROWSER_DATA_DIR, "users", safe_id)

    def _get_user_lock(self, user_id: Optional[str]) -> asyncio.Lock:
        safe_id = self._safe_user_id(user_id)
        if safe_id not in self._user_locks:
            self._user_locks[safe_id] = asyncio.Lock()
        return self._user_locks[safe_id]

    async def _ensure_playwright(self):
        """Lazy-init Playwright."""
        if self._playwright is None:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()

    async def setup_sessions(self, headed: bool = True, user_id: Optional[str] = None) -> dict:
        """
        Phase 1: Launch a browser on the virtual display for VNC streaming.
        Strictly enforces single-owner mutual exclusion (with 10-minute idle TTL)
        so one user can never hijack or close another user's live login session.
        """
        async with self._setup_lock:
            try:
                await self._ensure_playwright()
                safe_id = self._safe_user_id(user_id)
                user_dir = self._get_user_data_dir(user_id)
                os.makedirs(user_dir, exist_ok=True)

                # Reject another user if shared VNC setup browser is actively owned (within 10 min TTL)
                if self._browser and self._setup_mode:
                    current_owner = self._safe_user_id(self._setup_user_id)
                    age_secs = (
                        (datetime.now(timezone.utc) - self._setup_started_at).total_seconds()
                        if self._setup_started_at else 9999
                    )
                    if current_owner != safe_id and age_secs < 600:
                        wait_mins = max(1, int((600 - age_secs + 59) // 60))
                        return {
                            "success": False,
                            "error": (
                                f"Shared interactive VNC browser is currently in use by another user (~{wait_mins}m TTL left). "
                                "Use 'In-App Portal Sign In' below (100% isolated per user immediately), or try again shortly."
                            ),
                        }
                    # Close expired or same-user previous setup browser without saving cookies across users
                    try:
                        await self._browser.close()
                    except Exception:
                        pass
                    self._browser = None
                    self._setup_mode = False
                    self._setup_user_id = None
                    self._setup_started_at = None

                # Clean stale lock files (from prior crashes or container restarts)
                for lock_name in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
                    lock_path = os.path.join(user_dir, lock_name)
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

                # Use a clean per-user profile for VNC setup
                self._vnc_profile = f"/tmp/vnc_browser_profile_{safe_id}"
                os.makedirs(self._vnc_profile, exist_ok=True)
                for lock_name in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
                    lp = os.path.join(self._vnc_profile, lock_name)
                    try:
                        if os.path.exists(lp):
                            os.remove(lp)
                    except Exception:
                        pass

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

                # Pre-load user's existing cookies if saved
                state_path = os.path.join(user_dir, "state.json")
                if os.path.exists(state_path):
                    try:
                        with open(state_path) as f:
                            state_data = json.load(f)
                        if state_data.get("cookies"):
                            await self._browser.add_cookies(state_data["cookies"])
                    except Exception:
                        pass

                self._setup_mode = True
                self._setup_user_id = safe_id
                self._setup_started_at = datetime.now(timezone.utc)

                # Open login tabs quickly without blocking setup return on slow page.goto("load")
                portals = {
                    "LinkedIn": "https://www.linkedin.com/login",
                    "Google": "https://accounts.google.com",
                    "Microsoft": "https://login.microsoftonline.com",
                }
                page0 = self._browser.pages[0] if self._browser.pages else await self._browser.new_page()

                async def _open_initial_tabs():
                    first = True
                    for _, url in portals.items():
                        try:
                            p = page0 if first else await self._browser.new_page()
                            first = False
                            await p.goto(url, wait_until="commit", timeout=12000)
                        except Exception:
                            pass

                asyncio.create_task(_open_initial_tabs())

                return {
                    "success": True,
                    "message": "Remote browser launched! Sign into your portals below, then click Save & Close Browser.",
                    "vnc_url": "/vnc/vnc.html?autoconnect=true&resize=scale&reconnect=true&path=websockify",
                    "portals_opened": list(portals.keys()),
                    "instructions": [
                        "1. Sign into LinkedIn, Google, Workday, or your college portal inside the live window",
                        "2. Click 'Save & Close Browser' once finished",
                    ],
                }

            except Exception as e:
                logger.error(f"Setup failed: {e}")
                return {"success": False, "error": str(e)}

    async def save_and_close_setup(self, user_id: Optional[str] = None) -> dict:
        """Save browser sessions and close the setup browser ONLY for its owning user."""
        async with self._setup_lock:
            try:
                if not self._browser or not self._setup_mode:
                    return {"success": False, "error": "No browser session to save"}

                req_uid = self._safe_user_id(user_id) if user_id else self._safe_user_id(self._setup_user_id)
                owner_uid = self._safe_user_id(self._setup_user_id)
                if owner_uid != req_uid:
                    return {
                        "success": False,
                        "error": "Forbidden: active setup browser belongs to a different user",
                    }

                user_dir = self._get_user_data_dir(owner_uid)
                os.makedirs(user_dir, exist_ok=True)
                state_path = os.path.join(user_dir, "state.json")
                await self._browser.storage_state(path=state_path)
                logger.info(f"Saved storage state to {state_path}")

                await self._browser.close()
                self._browser = None
                self._setup_mode = False
                self._setup_user_id = None
                self._setup_started_at = None

                has_sessions = os.path.exists(state_path)

                return {
                    "success": True,
                    "message": "Sessions saved! Your agent can now apply to jobs.",
                    "sessions_saved": has_sessions,
                    "browser_data_path": user_dir,
                }
            except Exception as e:
                return {"success": False, "error": str(e)}

    async def import_cookies(
        self,
        cookies: list,
        user_id: Optional[str] = None,
        cookie_string: str = "",
        domain: str = "",
    ) -> dict:
        """
        Import cookies (Cookie-Editor JSON array OR raw document.cookie string + domain)
        and MERGE them cleanly into the user's existing state.json without overwriting other portals.
        """
        try:
            user_dir = self._get_user_data_dir(user_id)
            os.makedirs(user_dir, exist_ok=True)
            state_path = os.path.join(user_dir, "state.json")

            new_cookies = []
            # Parse raw document.cookie string if provided
            if cookie_string and cookie_string.strip():
                dom = (domain or "").strip().lower()
                if dom.startswith("http"):
                    from urllib.parse import urlparse
                    dom = urlparse(dom).netloc
                if dom.startswith("www."):
                    dom = "." + dom[4:]
                elif dom and not dom.startswith("."):
                    dom = "." + dom
                if not dom:
                    return {"success": False, "error": "Enter the portal domain (e.g. .linkedin.com) when pasting a raw cookie string."}
                for pair in cookie_string.split(";"):
                    if "=" not in pair:
                        continue
                    k, v = pair.strip().split("=", 1)
                    if k.strip():
                        new_cookies.append({
                            "name": k.strip(),
                            "value": v.strip(),
                            "domain": dom,
                            "path": "/",
                            "secure": True,
                            "httpOnly": False,
                            "sameSite": "Lax",
                        })

            # Normalize JSON array cookies (handles Cookie-Editor / Chrome export formats)
            for c in (cookies or []):
                if not isinstance(c, dict) or not c.get("name") or not c.get("domain"):
                    continue
                same_site = str(c.get("sameSite") or "Lax").capitalize()
                if same_site in ("No_restriction", "None"):
                    same_site = "None"
                elif same_site not in ("Strict", "Lax", "None"):
                    same_site = "Lax"
                norm = {
                    "name": str(c["name"]),
                    "value": str(c.get("value", "")),
                    "domain": str(c["domain"]),
                    "path": str(c.get("path") or "/"),
                    "secure": bool(c.get("secure", same_site == "None")),
                    "httpOnly": bool(c.get("httpOnly", False)),
                    "sameSite": same_site,
                }
                if c.get("expirationDate") or c.get("expires"):
                    try:
                        norm["expires"] = float(c.get("expirationDate") or c.get("expires"))
                    except Exception:
                        pass
                new_cookies.append(norm)

            if not new_cookies:
                return {"success": False, "error": "No valid cookies found. Paste Cookie-Editor JSON or document.cookie string."}

            # Merge with existing state.json so previous portals remain signed in
            state_data = {"cookies": [], "origins": []}
            if os.path.exists(state_path):
                try:
                    with open(state_path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        state_data["cookies"] = list(loaded.get("cookies") or [])
                        state_data["origins"] = list(loaded.get("origins") or [])
                except Exception:
                    pass

            merged = {(c.get("name"), c.get("domain"), c.get("path", "/")): c for c in state_data["cookies"]}
            for nc in new_cookies:
                merged[(nc["name"], nc["domain"], nc.get("path", "/"))] = nc
            state_data["cookies"] = list(merged.values())

            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(state_data, f, indent=2)

            return {
                "success": True,
                "imported": len(new_cookies),
                "total_cookies": len(state_data["cookies"]),
                "message": f"Saved {len(new_cookies)} cookie(s) cleanly (total stored: {len(state_data['cookies'])}).",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def authenticate_portal(
        self,
        portal: str,
        email: str,
        password: str,
        otp_code: str = "",
        user_id: Optional[str] = None,
    ) -> dict:
        """
        Automated headless login for job portals and SSO accounts (Google, LinkedIn, Microsoft).
        Saves session cookies into the user's isolated state.json without needing a desktop GUI.
        """
        try:
            await self._ensure_playwright()
            user_dir = self._get_user_data_dir(user_id)
            os.makedirs(user_dir, exist_ok=True)

            browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=user_dir,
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
            state_path = os.path.join(user_dir, "state.json")
            await browser.storage_state(path=state_path)

            # Take a screenshot for debugging
            try:
                await page.screenshot(path=os.path.join(user_dir, "auth_result.png"))
            except Exception:
                pass

            await browser.close()

            return {
                "success": True,
                "status": "authenticated",
                "portal": portal,
                "message": f"Successfully authenticated {portal} session!",
            }

        except Exception as e:
            logger.error(f"Portal authentication error ({portal}): {e}")
            return {"success": False, "error": str(e)}

    async def check_session_status(self, user_id: Optional[str] = None) -> dict:
        """Check if saved browser sessions exist and are usable for this user."""
        user_dir = self._get_user_data_dir(user_id)
        state_path = os.path.join(user_dir, "state.json")
        has_data = os.path.exists(state_path) or (
            os.path.exists(user_dir) and len(os.listdir(user_dir)) > 0
        )

        portal_status = {}
        if os.path.exists(state_path):
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
                for cookie in state_data.get("cookies", []):
                    domain = cookie.get("domain", "")
                    if "google" in domain:
                        portal_status["Google"] = True
                    elif "linkedin" in domain:
                        portal_status["LinkedIn"] = True
                    elif "microsoft" in domain or "workday" in domain:
                        portal_status["Microsoft/Workday"] = True
            except Exception as e:
                logger.warning(f"Session check error reading state.json: {e}")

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
        user_id: Optional[str] = None,
        dry_run: bool = False,
    ) -> dict:
        """
        Phase 2: Apply to a job using the user's isolated saved browser sessions.
        """
        user_lock = self._get_user_lock(user_id)
        try:
            await asyncio.wait_for(user_lock.acquire(), timeout=25.0)
        except asyncio.TimeoutError:
            return {"success": False, "error": "Another application for your account is still in progress — please retry in a moment."}

        try:
            self._set_progress(user_id, "1/5", "Launching isolated browser", "Loading saved portal cookies")
            browser = None
            raw_browser = None
            try:
                user_dir = self._get_user_data_dir(user_id)
                os.makedirs(user_dir, exist_ok=True)
                state_path = os.path.join(user_dir, "state.json")
                has_state = os.path.exists(state_path)
                logger.info(f"Creating isolated browser context for user={self._safe_user_id(user_id)}. state.json: {has_state}")

                stealth_ua = (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/136.0.0.0 Safari/537.36"
                )
                warm_browser = await self._get_warm_browser()
                context_kwargs = {
                    "viewport": {"width": 1280, "height": 900},
                    "locale": "en-US",
                    "timezone_id": "Asia/Kolkata",
                    "user_agent": stealth_ua,
                }
                if has_state:
                    context_kwargs["storage_state"] = state_path
                browser = await warm_browser.new_context(**context_kwargs)

                await browser.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                )

                page = await browser.new_page()

                # Navigate gracefully (SPAs often hold websockets open so networkidle can hang)
                self._set_progress(user_id, "2/5", "Opening job portal URL", job_url[:90])
                logger.info(f"Navigating to: {job_url}")
                await page.goto(job_url, wait_until="domcontentloaded", timeout=20000)

                from ats_engines import router
                from ats_engines.dom_helpers import wait_for_app_settle, detect_login_wall
                from captcha_handler import captcha_handler

                await wait_for_app_settle(page, timeout_ms=3500)

                self._set_progress(user_id, "3/5", "Checking login wall & detecting ATS", page.url[:90])
                early_login, early_login_msg = await detect_login_wall(page, page.url)
                if early_login:
                    return {
                        "success": False,
                        "status": "login_required",
                        "engine": "precheck",
                        "job_url": job_url,
                        "final_url": page.url,
                        "error": early_login_msg,
                        "message": early_login_msg,
                    }

                # Detect ATS using final redirected URL (or embedded iframe URL)
                detect_url = page.url or job_url
                engine = router.detect_engine(detect_url)
                if engine.__class__.__name__ == "AIHtmlCssFormEngine":
                    for fr in page.frames:
                        f_url = (fr.url or "").lower()
                        if "greenhouse" in f_url or "lever.co" in f_url or "ashbyhq" in f_url or "docs.google.com/forms" in f_url:
                            engine = router.detect_engine(f_url)
                            break

                engine_name = engine.__class__.__name__
                logger.info(f"Using engine: {engine_name} (dry_run={dry_run})")
                self._set_progress(user_id, "4/5", f"Extracting form & filling via {engine_name}", page.url[:90])

                # Run the ATS engine with a strict 55s cap so slow portals don't hang indefinitely
                try:
                    result = await asyncio.wait_for(
                        engine.apply(
                            page=page,
                            user_data=user_data,
                            resume_path=resume_path,
                            cover_letter=cover_letter,
                            captcha_handler=captcha_handler,
                            dry_run=dry_run,
                        ),
                        timeout=55.0,
                    )
                except asyncio.TimeoutError:
                    return {
                        "success": False,
                        "status": "timeout",
                        "engine": engine_name,
                        "job_url": job_url,
                        "final_url": page.url,
                        "error": f"{engine_name} timed out after 55s while waiting on {page.url[:80]}. Portal may block headless access or require a saved session.",
                    }

                # If specialized engine found 0 fields and wasn't blocked by login/captcha, invoke 4th option (AI HTML/CSS Extractor)
                if (
                    engine_name != "AIHtmlCssFormEngine"
                    and result.get("status") not in ("submitted", "submitted_unconfirmed", "captcha", "login_required")
                    and (result.get("fields_filled", 0) == 0 or result.get("status") == "error")
                ):
                    self._set_progress(user_id, "4/5", "Switching to AI HTML/CSS Form Extractor", page.url[:90])
                    logger.info(f"{engine_name} returned {result.get('status')}; falling back to AIHtmlCssFormEngine")
                    result = await asyncio.wait_for(
                        router.generic_engine.apply(
                            page=page,
                            user_data=user_data,
                            resume_path=resume_path,
                            cover_letter=cover_letter,
                            captcha_handler=captcha_handler,
                            dry_run=dry_run,
                        ),
                        timeout=45.0,
                    )
                self._set_progress(user_id, "5/5", "Finalizing & saving verification snapshot", page.url[:90])

                # Update active page if engine clicked into a new tab
                active_page = browser.pages[-1] if browser.pages else page

                # Handle CAPTCHA result
                if result.get("status") == "captcha" and not dry_run:
                    self._captcha_pending = True
                    logger.warning(f"CAPTCHA encountered on {engine_name}")

                    if sender_email and sender_password:
                        await captcha_handler.notify_user_email(
                            sender_email=sender_email,
                            sender_password=sender_password,
                            job_url=active_page.url,
                            company=user_data.get("company", "Unknown"),
                            job_title=user_data.get("job_title", "Unknown"),
                        )

                    solved = await captcha_handler.wait_for_resolution(active_page, timeout=600)

                    if solved:
                        submit_selectors = [
                            'button[type="submit"]',
                            'button:has-text("Submit")',
                            'button:has-text("Apply")',
                        ]
                        for sel in submit_selectors:
                            btn = active_page.locator(sel)
                            if await btn.count() > 0:
                                await btn.first.click()
                                await wait_for_app_settle(active_page)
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

                # Save screenshot inside user's isolated folder
                screenshot_name = f"apply_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                screenshot_path = os.path.join(user_dir, screenshot_name)
                try:
                    await active_page.screenshot(path=screenshot_path, full_page=False)
                    result["screenshot"] = screenshot_path
                    result["screenshot_name"] = screenshot_name
                except Exception:
                    pass

                ok_statuses = [
                    "submitted",
                    "submitted_unconfirmed",
                    "submitted_after_captcha",
                ]
                if dry_run:
                    ok_statuses.append("dry_run_ready")

                result["success"] = result.get("status") in ok_statuses
                result["job_url"] = job_url
                result["final_url"] = active_page.url
                if not result["success"] and not result.get("error"):
                    result["error"] = result.get("message") or f"Status: {result.get('status', 'failed')}"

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
                self._user_progress[self._safe_user_id(user_id)] = {
                    "active": False,
                    "stage": "Done",
                    "step": "Completed",
                    "detail": "",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                if browser:
                    try:
                        await browser.close()
                    except Exception:
                        pass
                if raw_browser:
                    try:
                        await raw_browser.close()
                    except Exception:
                        pass
        finally:
            if user_lock.locked():
                user_lock.release()

    async def render_html_to_pdf(self, html_content: str) -> bytes:
        """Render clean HTML resume markup to genuine PDF bytes using headless Chromium."""
        await self._ensure_playwright()
        browser = await self._playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = await browser.new_page()
            await page.set_content(html_content, wait_until="load")
            pdf_bytes = await page.pdf(
                format="A4",
                print_background=True,
                margin={"top": "14mm", "bottom": "14mm", "left": "14mm", "right": "14mm"},
            )
            return pdf_bytes
        finally:
            await browser.close()

    async def cleanup(self):
        """Cleanup Playwright resources."""
        if self._warm_browser:
            try:
                await self._warm_browser.close()
            except Exception:
                pass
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
