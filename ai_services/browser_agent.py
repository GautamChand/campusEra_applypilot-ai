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
import base64
import os
import re
import json
import time
import logging
from typing import Optional, Dict
from datetime import datetime, timezone
from urllib.parse import unquote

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
        self._interactive_sessions: Dict[str, Dict] = {}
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
                        "--disable-extensions",
                        "--renderer-process-limit=2",
                        "--start-maximized",
                    ],
                    ignore_default_args=["--enable-automation"],
                )

                await self._browser.set_extra_http_headers({"Accept-Language": "en-US,en;q=0.9"})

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

                # Open a single lightweight login tab in English so setup returns immediately
                portals = {
                    "LinkedIn": "https://www.linkedin.com/login",
                }
                page0 = self._browser.pages[0] if self._browser.pages else await self._browser.new_page()

                async def _open_initial_tabs():
                    try:
                        await page0.goto(portals["LinkedIn"], wait_until="commit", timeout=10000)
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
                    "storage_state": self._read_user_state(owner_uid) if has_sessions else {"cookies": [], "origins": []},
                    "browser_data_path": user_dir,
                }
            except Exception as e:
                return {"success": False, "error": str(e)}

    def _read_user_state(self, user_id: Optional[str]) -> dict:
        user_dir = self._get_user_data_dir(user_id)
        state_path = os.path.join(user_dir, "state.json")
        if os.path.exists(state_path):
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return {"cookies": list(data.get("cookies") or []), "origins": list(data.get("origins") or [])}
            except Exception:
                pass
        return {"cookies": [], "origins": []}

    async def _apply_english_locale_cookies(self, context, portal_l: str):
        if portal_l == "linkedin":
            try:
                await context.add_cookies([
                    {"name": "lang", "value": "v=2&lang=en-us", "domain": ".linkedin.com", "path": "/"}
                ])
            except Exception:
                pass

    def _read_session_meta(self, user_id: Optional[str]) -> dict:
        meta_path = os.path.join(self._get_user_data_dir(user_id), "session_meta.json")
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {"last_validated_at": {}, "revoked_portals": {}, "source": None}

    def _write_session_meta(self, user_id: Optional[str], meta: dict) -> None:
        user_dir = self._get_user_data_dir(user_id)
        os.makedirs(user_dir, exist_ok=True)
        meta_path = os.path.join(user_dir, "session_meta.json")
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed writing session_meta.json: {e}")

    def _mark_portal_revoked(self, user_id: Optional[str], portal_label: str) -> None:
        meta = self._read_session_meta(user_id)
        rev = dict(meta.get("revoked_portals") or {})
        rev[portal_label] = datetime.now(timezone.utc).isoformat()
        meta["revoked_portals"] = rev
        self._write_session_meta(user_id, meta)

    async def import_cookies(
        self,
        cookies: list,
        user_id: Optional[str] = None,
        cookie_string: str = "",
        domain: str = "",
        origins: Optional[list] = None,
        source: str = "extension",
        custom_domains: Optional[list] = None,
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
                raw_cs = cookie_string.strip()
                if "=" not in raw_cs and dom == ".linkedin.com" and len(raw_cs) > 20:
                    raw_cs = f"li_at={raw_cs}"
                for pair in raw_cs.split(";"):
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
                    "secure": True if same_site == "None" else bool(c.get("secure", False)),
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
            if origins:
                existing_origins = {o.get("origin"): o for o in state_data.get("origins", []) if isinstance(o, dict) and o.get("origin")}
                for o in origins:
                    if isinstance(o, dict) and o.get("origin"):
                        existing_origins[o["origin"]] = o
                state_data["origins"] = list(existing_origins.values())

            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(state_data, f, indent=2)

            # Update validation metadata & clear revoked flags for freshly imported domains (never log cookie values)
            meta = self._read_session_meta(user_id)
            now_iso = datetime.now(timezone.utc).isoformat()
            last_val = dict(meta.get("last_validated_at") or {})
            rev = dict(meta.get("revoked_portals") or {})
            imp_domains = " ".join((c.get("domain") or "").lower() for c in new_cookies)
            imp_names = {c.get("name") for c in new_cookies}
            if "linkedin" in imp_domains and "li_at" in imp_names:
                rev.pop("LinkedIn", None)
                last_val["LinkedIn"] = now_iso
            if "google" in imp_domains and any(n in imp_names for n in ("SID", "SSID", "SAPISID", "__Secure-1PSID")):
                rev.pop("Google", None)
                last_val["Google"] = now_iso
            if any(d in imp_domains for d in ("microsoft", "workday", "live.com")):
                rev.pop("Microsoft/Workday", None)
                last_val["Microsoft/Workday"] = now_iso
            if "unstop" in imp_domains:
                rev.pop("Unstop", None)
                last_val["Unstop"] = now_iso
            if "naukri" in imp_domains:
                rev.pop("Naukri", None)
                last_val["Naukri"] = now_iso
            meta["last_validated_at"] = last_val
            meta["revoked_portals"] = rev
            meta["source"] = source
            meta["last_sync_at"] = now_iso
            self._write_session_meta(user_id, meta)

            logger.info(
                f"Imported cookies for user={self._safe_user_id(user_id)}: imported={len(new_cookies)} total={len(state_data['cookies'])} source={source}"
            )
            status_summary = await self.check_session_status(user_id=user_id, custom_domains=custom_domains)
            return {
                "success": True,
                "imported": len(new_cookies),
                "total_cookies": len(state_data["cookies"]),
                "storage_state": state_data,
                "status": status_summary,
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
        Uses the warm shared headless browser with an isolated BrowserContext and merges
        resulting cookies into the user's state.json without overwriting other portals.
        """
        context = None
        keep_interactive = False
        try:
            user_dir = self._get_user_data_dir(user_id)
            os.makedirs(user_dir, exist_ok=True)
            state_path = os.path.join(user_dir, "state.json")

            warm_browser = await self._get_warm_browser()
            stealth_ua = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/136.0.0.0 Safari/537.36"
            )
            ctx_kwargs = {
                "viewport": {"width": 1024, "height": 640},
                "locale": "en-US",
                "timezone_id": "Asia/Kolkata",
                "user_agent": stealth_ua,
                "extra_http_headers": {"Accept-Language": "en-US,en;q=0.9"},
            }
            # Note: Do NOT pre-load old state.json into fresh portal login context; an expired/invalid
            # cookie (e.g. stale LinkedIn li_at) causes /login <-> /feed ERR_TOO_MANY_REDIRECTS.
            # We merge the fresh cookies back into existing state.json after login completes.

            context = await warm_browser.new_context(**ctx_kwargs)
            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            portal_l = (portal or "").strip().lower()
            await self._apply_english_locale_cookies(context, portal_l)
            page = await context.new_page()

            if portal_l == "google":
                await page.goto("https://accounts.google.com/signin?hl=en", wait_until="commit", timeout=45000)
                email_input = page.locator('input[type="email"], #identifierId').first
                await email_input.wait_for(state="visible", timeout=20000)
                await email_input.fill(email)
                await page.click('button:has-text("Next"), #identifierNext')

                pwd_input = page.locator('input[type="password"], [name="Passwd"]').first
                try:
                    await pwd_input.wait_for(state="visible", timeout=15000)
                    await pwd_input.fill(password)
                    await page.click('button:has-text("Next"), #passwordNext')
                    await asyncio.sleep(3)
                except Exception:
                    pass

                if otp_code:
                    otp_input = page.locator('input[type="tel"], #idvPin, input[name="totpPin"]').first
                    if await otp_input.count() > 0:
                        await otp_input.fill(otp_code)
                        await page.click('button:has-text("Next"), #idvPreregisteredPhoneNext')
                        await asyncio.sleep(3)

                cur_cookies = {c["name"]: c for c in await context.cookies()}
                if "SID" not in cur_cookies and "SSID" not in cur_cookies:
                    two_factor = page.locator('text=2-Step Verification, text=Check your phone, #idvPin').first
                    if await two_factor.count() > 0 and not otp_code:
                        return {
                            "success": False,
                            "status": "otp_required",
                            "message": "Google asked for 2-Step Verification or device approval. Use the Chrome Sync button above instead for instant 1-click sign-in.",
                        }
                    return {
                        "success": False,
                        "status": "verification_needed",
                        "message": "Google blocked automated password sign-in or rejected credentials. Open Google in your Chrome tab and use 1-Click Sync instead.",
                    }

            elif portal_l == "linkedin":
                await page.goto("https://www.linkedin.com/login?trk=guest_homepage-basic_nav-header-signin", wait_until="domcontentloaded", timeout=25000)
                user_input = page.locator(
                    'input[autocomplete="username"]:visible, input[type="email"]:visible, #username:visible, input[name="session_key"]:visible'
                ).first
                await user_input.wait_for(state="visible", timeout=15000)
                await user_input.fill(email)
                pwd_input = page.locator(
                    'input[autocomplete="current-password"]:visible, input[type="password"]:visible, #password:visible, input[name="session_password"]:visible'
                ).first
                await pwd_input.fill(password)
                await page.locator('button[type="submit"]:visible, button:has-text("Sign in"):visible').first.click()
                try:
                    await page.wait_for_load_state("domcontentloaded", timeout=12000)
                except Exception:
                    pass
                await asyncio.sleep(2.5)

                # Handle email/app verification PIN if prompted
                cur_url = (page.url or "").lower()
                if ("checkpoint" in cur_url or "challenge" in cur_url) and otp_code:
                    try:
                        pin_inp = page.locator('#input__email_verification_pin:visible, #input__phone_verification_pin:visible, input[name="pin"]:visible').first
                        if await pin_inp.count() > 0:
                            await pin_inp.fill(otp_code)
                            await page.locator('#email-pin-submit-button:visible, button[type="submit"]:visible').first.click()
                            await asyncio.sleep(3)
                            cur_url = (page.url or "").lower()
                    except Exception:
                        pass

                cur_cookies = {c["name"]: c for c in await context.cookies()}
                if "li_at" not in cur_cookies:
                    err_txt = ""
                    try:
                        err_el = page.locator('#error-for-password, #error-for-username, .form__label--error').first
                        if await err_el.count() > 0:
                            err_txt = (await err_el.inner_text()).strip()
                    except Exception:
                        pass
                    if err_txt:
                        return {"success": False, "status": "invalid_credentials", "error": f"LinkedIn sign-in failed: {err_txt}"}
                    # Hand off the live verification/checkpoint page directly to the in-page interactive relay without restarting browser
                    safe_id = self._safe_user_id(user_id)
                    await self._cleanup_stale_interactive(force_user=safe_id)
                    self._interactive_sessions[safe_id] = {
                        "context": context,
                        "page": page,
                        "portal": portal_l,
                        "portal_label": portal,
                        "updated_at": datetime.now(timezone.utc),
                    }
                    keep_interactive = True
                    shot = base64.b64encode(await page.screenshot(type="jpeg", quality=55)).decode("ascii")
                    return {
                        "success": False,
                        "status": "otp_required" if ("checkpoint" in cur_url or "challenge" in cur_url) else "verification_needed",
                        "interactive_ready": True,
                        "url": page.url,
                        "screenshot_b64": shot,
                        "width": 1024,
                        "height": 640,
                        "message": "LinkedIn requested quick verification — complete it in the window below, then click Save & Finish.",
                    }

            elif portal_l == "microsoft":
                await page.goto("https://login.microsoftonline.com/", wait_until="commit", timeout=45000)
                email_input = page.locator('input[type="email"], input[name="loginfmt"]').first
                await email_input.wait_for(state="visible", timeout=20000)
                await email_input.fill(email)
                await page.locator('#idSIButton9, input[type="submit"], button[type="submit"]').first.click()
                pwd_input = page.locator('input[type="password"], input[name="passwd"]').first
                await pwd_input.wait_for(state="visible", timeout=15000)
                await pwd_input.fill(password)
                await page.locator('#idSIButton9, input[type="submit"], button[type="submit"]').first.click()
                await asyncio.sleep(3)
                if otp_code:
                    otp_inp = page.locator('input[name="otc"], input[type="tel"]').first
                    if await otp_inp.count() > 0 and await otp_inp.is_visible():
                        await otp_inp.fill(otp_code)
                        await page.locator('#idSubmit_SAOTCC_Continue, input[type="submit"]').first.click()
                        await asyncio.sleep(3)
                try:
                    stay = page.locator('#idSIButton9').first
                    if await stay.count() > 0 and await stay.is_visible():
                        await stay.click()
                        await asyncio.sleep(2)
                except Exception:
                    pass

            # Merge new cookies into existing state.json so other portals stay authenticated
            new_state = await context.storage_state()
            new_cookies = list(new_state.get("cookies") or [])
            merged = {}
            origins = list(new_state.get("origins") or [])
            if os.path.exists(state_path):
                try:
                    with open(state_path, "r", encoding="utf-8") as f:
                        prev = json.load(f)
                    for pc in (prev.get("cookies") or []):
                        merged[(pc.get("name"), pc.get("domain"), pc.get("path", "/"))] = pc
                    if not origins:
                        origins = list(prev.get("origins") or [])
                except Exception:
                    pass
            for nc in new_cookies:
                merged[(nc.get("name"), nc.get("domain"), nc.get("path", "/"))] = nc

            merged_state = {"cookies": list(merged.values()), "origins": origins}
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(merged_state, f, indent=2)

            return {
                "success": True,
                "status": "authenticated",
                "portal": portal,
                "storage_state": merged_state,
                "message": f"Verified and saved {portal} session cleanly!",
            }

        except Exception as e:
            logger.error(f"Portal authentication error ({portal}): {e}")
            return {"success": False, "error": str(e)}
        finally:
            if context is not None and not keep_interactive:
                try:
                    await context.close()
                except Exception:
                    pass

    async def check_session_status(self, user_id: Optional[str] = None, custom_domains: Optional[list] = None) -> dict:
        """Inspect saved browser sessions, cookie expiry, and per-platform availability (without exposing cookie values)."""
        user_dir = self._get_user_data_dir(user_id)
        state_path = os.path.join(user_dir, "state.json")
        meta = self._read_session_meta(user_id)
        last_val = dict(meta.get("last_validated_at") or {})
        revoked = dict(meta.get("revoked_portals") or {})
        now_ts = time.time()

        portal_status = {
            "LinkedIn": False,
            "Google": False,
            "Microsoft/Workday": False,
            "Unstop": False,
            "Naukri": False,
        }
        portal_details = {}
        cookies = []
        if os.path.exists(state_path):
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
                cookies = state_data.get("cookies", []) or []
            except Exception as e:
                logger.warning(f"Session check error reading state.json: {e}")

        def _is_expired(c: dict) -> bool:
            exp = c.get("expires")
            return isinstance(exp, (int, float)) and exp > 0 and exp < now_ts

        def _min_expiry_iso(matching: list) -> Optional[str]:
            exps = [c.get("expires") for c in matching if isinstance(c.get("expires"), (int, float)) and c.get("expires") > now_ts]
            if not exps:
                return None
            return datetime.fromtimestamp(min(exps), tz=timezone.utc).isoformat()

        rules = [
            ("LinkedIn", ("linkedin.com",), {"li_at"}, set()),
            ("Google", ("google.com", "accounts.google.com"), {"SID", "SSID", "SAPISID", "__Secure-1PSID", "__Secure-3PSID"}, set()),
            ("Microsoft/Workday", ("microsoftonline.com", "live.com", "microsoft.com", "myworkdayjobs.com", "workday.com"), {"ESTSAUTH", "ESTSAUTHPERSISTENT", "ESTSAUTHLIGHT", "MSISAuth", "wday_vps_cookie", "PLAY_SESSION"}, set()),
            ("Unstop", ("unstop.com",), set(), {"_ga", "_gid", "_fbp", "country", "_gcl_au", "cf_clearance", "__cf_bm"}),
            ("Naukri", ("naukri.com",), set(), {"persona", "_t_ds", "J", "_ga", "_gid", "_fbp", "ak_bmsc", "bm_sz", "_abck"}),
        ]

        for label, dom_keys, required_names, ignore_names in rules:
            matching = [c for c in cookies if any(dk in (c.get("domain") or "").lower() for dk in dom_keys)]
            valid_auth = []
            expired_auth = []
            for c in matching:
                cname = c.get("name") or ""
                if required_names:
                    is_auth = cname in required_names
                else:
                    is_auth = cname not in ignore_names and not cname.startswith("_ga") and len(str(c.get("value") or "")) >= 8
                if not is_auth:
                    continue
                if _is_expired(c):
                    expired_auth.append(c)
                else:
                    valid_auth.append(c)

            if label in revoked:
                st = "session_expired"
                avail = False
            elif valid_auth:
                st = "authenticated"
                avail = True
            elif expired_auth:
                st = "session_expired"
                avail = False
            else:
                st = "not_connected"
                avail = False

            portal_status[label] = avail
            portal_details[label] = {
                "status": st,
                "session_available": avail,
                "last_validated_at": last_val.get(label),
                "expires_at": _min_expiry_iso(valid_auth),
                "cookie_count": len(matching),
            }

        if custom_domains:
            clean_custom = [str(cd).strip().lower().replace("https://", "").replace("http://", "").split("/")[0] for cd in custom_domains if str(cd).strip()]
            c_match = [c for c in cookies if any(cd in (c.get("domain") or "").lower() for cd in clean_custom)]
            c_valid = [c for c in c_match if not _is_expired(c)]
            c_exp = [c for c in c_match if _is_expired(c)]
            c_st = "authenticated" if c_valid else ("session_expired" if c_exp else "not_connected")
            portal_status["Custom"] = bool(c_valid)
            portal_details["Custom"] = {
                "status": c_st,
                "session_available": bool(c_valid),
                "last_validated_at": last_val.get("Custom"),
                "expires_at": _min_expiry_iso(c_valid),
                "cookie_count": len(c_match),
            }

        cookie_count = len(cookies)
        has_valid_any = any(portal_status.values())
        return {
            "has_sessions": cookie_count > 0,
            "has_valid_sessions": has_valid_any,
            "portals": portal_status,
            "portal_details": portal_details,
            "cookie_count": cookie_count,
            "setup_required": not has_valid_any,
            "sync_source": meta.get("source"),
            "last_sync_at": meta.get("last_sync_at"),
        }

    async def validate_session(self, user_id: Optional[str] = None, portal: Optional[str] = None, custom_domains: Optional[list] = None) -> dict:
        """Perform live session usability validation (including LinkedIn li_at check) without leaking tokens."""
        status = await self.check_session_status(user_id=user_id, custom_domains=custom_domains)
        state = self._read_user_state(user_id)
        cookies = state.get("cookies") or []
        now_ts = time.time()
        meta = self._read_session_meta(user_id)
        last_val = dict(meta.get("last_validated_at") or {})
        revoked = dict(meta.get("revoked_portals") or {})
        now_iso = datetime.now(timezone.utc).isoformat()

        if portal in (None, "LinkedIn"):
            li_cookies = {
                c["name"]: c["value"]
                for c in cookies
                if "linkedin" in (c.get("domain") or "").lower()
                and c.get("name")
                and not (isinstance(c.get("expires"), (int, float)) and c["expires"] > 0 and c["expires"] < now_ts)
            }
            if "li_at" in li_cookies:
                try:
                    import httpx
                    async with httpx.AsyncClient(follow_redirects=True, max_redirects=6, timeout=8.0) as client:
                        resp = await client.get(
                            "https://www.linkedin.com/feed/",
                            cookies=li_cookies,
                            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/136.0.0.0 Safari/537.36"},
                        )
                    final_u = str(resp.url or "").lower()
                    if any(m in final_u for m in ("/login", "/uas/login", "/authwall", "/checkpoint")):
                        revoked["LinkedIn"] = now_iso
                        logger.info(f"Live LinkedIn validation rejected session (landed on login/authwall) for user={self._safe_user_id(user_id)}")
                    elif resp.status_code == 200:
                        revoked.pop("LinkedIn", None)
                        last_val["LinkedIn"] = now_iso
                        logger.info(f"Live LinkedIn validation confirmed HTTP 200 for user={self._safe_user_id(user_id)}")
                    else:
                        last_val["LinkedIn"] = now_iso
                except httpx.TooManyRedirects:
                    revoked["LinkedIn"] = now_iso
                    logger.info(f"Live LinkedIn validation rejected session (redirect loop) for user={self._safe_user_id(user_id)}")
                except Exception as e:
                    logger.warning(f"Live LinkedIn validation probe skipped ({type(e).__name__})")
                meta["last_validated_at"] = last_val
                meta["revoked_portals"] = revoked
                self._write_session_meta(user_id, meta)
                status = await self.check_session_status(user_id=user_id, custom_domains=custom_domains)
        return status

    # ---- Lightweight In-Page Interactive Portal Login Relay (Zero Download, Zero VNC) ----

    PORTAL_ENTRY_URLS = {
        "linkedin": "https://www.linkedin.com/login?trk=guest_homepage-basic_nav-header-signin",
        "google": "https://accounts.google.com/signin?hl=en",
        "microsoft": "https://login.microsoftonline.com/",
        "unstop": "https://unstop.com/login",
        "naukri": "https://www.naukri.com/nlogin/login",
        "internshala": "https://internshala.com/login/student",
    }

    async def _cleanup_stale_interactive(self, force_user: Optional[str] = None):
        now = datetime.now(timezone.utc)
        for uid in list(self._interactive_sessions.keys()):
            sess = self._interactive_sessions.get(uid)
            if not sess:
                continue
            age = (now - sess["updated_at"]).total_seconds()
            if uid == force_user or age > 300:
                try:
                    await sess["context"].close()
                except Exception:
                    pass
                self._interactive_sessions.pop(uid, None)

    async def _merge_context_cookies(self, context, user_id: Optional[str]) -> int:
        user_dir = self._get_user_data_dir(user_id)
        os.makedirs(user_dir, exist_ok=True)
        state_path = os.path.join(user_dir, "state.json")
        new_state = await context.storage_state()
        new_cookies = list(new_state.get("cookies") or [])
        merged = {}
        origins = list(new_state.get("origins") or [])
        if os.path.exists(state_path):
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                for pc in (prev.get("cookies") or []):
                    merged[(pc.get("name"), pc.get("domain"), pc.get("path", "/"))] = pc
                if not origins:
                    origins = list(prev.get("origins") or [])
            except Exception:
                pass
        for nc in new_cookies:
            merged[(nc.get("name"), nc.get("domain"), nc.get("path", "/"))] = nc
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"cookies": list(merged.values()), "origins": origins}, f, indent=2)
        return len(new_cookies)

    async def _is_portal_logged_in(self, context, page, portal_l: str) -> bool:
        try:
            cookies = {c["name"]: c for c in await context.cookies()}
            cur = (page.url or "").lower()
            if portal_l == "linkedin":
                return "li_at" in cookies or ("linkedin.com/feed" in cur) or ("linkedin.com/mynetwork" in cur)
            if portal_l == "google":
                return any(k in cookies for k in ("SID", "SSID", "SAPISID", "__Secure-1PSID"))
            if portal_l == "microsoft":
                return any(k in cookies for k in ("ESTSAUTH", "ESTSAUTHPERSISTENT")) or (
                    "careers.microsoft.com" in cur or "office.com" in cur
                )
        except Exception:
            pass
        return False

    async def interactive_start(
        self,
        user_id: Optional[str],
        portal: str = "LinkedIn",
        url: str = "",
        email: str = "",
        password: str = "",
    ) -> dict:
        """Start a lightweight headless interactive login tab streamed via on-demand JPEG snapshots."""
        safe_id = self._safe_user_id(user_id)
        try:
            await self._cleanup_stale_interactive(force_user=safe_id)
            warm_browser = await self._get_warm_browser()
            stealth_ua = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/136.0.0.0 Safari/537.36"
            )
            context = await warm_browser.new_context(
                viewport={"width": 1024, "height": 640},
                locale="en-US",
                timezone_id="Asia/Kolkata",
                user_agent=stealth_ua,
                extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
            )
            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            portal_l = (portal or "linkedin").strip().lower()
            await self._apply_english_locale_cookies(context, portal_l)
            page = await context.new_page()
            target_url = (url or "").strip() or self.PORTAL_ENTRY_URLS.get(portal_l, "https://www.linkedin.com/login?trk=guest_homepage-basic_nav-header-signin")
            if target_url and not target_url.startswith("http"):
                target_url = "https://" + target_url

            try:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=18000)
            except Exception:
                pass
            await asyncio.sleep(0.8)

            # Optional convenience pre-fill if user supplied credentials
            if email and password and portal_l == "linkedin":
                try:
                    u_inp = page.locator('input[autocomplete="username"]:visible, input[type="email"]:visible, #username:visible').first
                    p_inp = page.locator('input[autocomplete="current-password"]:visible, input[type="password"]:visible, #password:visible').first
                    if await u_inp.count() > 0:
                        await u_inp.fill(email)
                        await p_inp.fill(password)
                        await page.locator('button[type="submit"]:visible').first.click()
                        await asyncio.sleep(2.0)
                except Exception:
                    pass

            if await self._is_portal_logged_in(context, page, portal_l):
                saved_n = await self._merge_context_cookies(context, user_id)
                await context.close()
                return {
                    "success": True,
                    "completed": True,
                    "saved_cookies": saved_n,
                    "storage_state": self._read_user_state(user_id),
                    "message": f"{portal} session verified & saved automatically!",
                }

            self._interactive_sessions[safe_id] = {
                "context": context,
                "page": page,
                "portal": portal_l,
                "portal_label": portal,
                "updated_at": datetime.now(timezone.utc),
            }
            shot = base64.b64encode(await page.screenshot(type="jpeg", quality=55)).decode("ascii")
            return {
                "success": True,
                "completed": False,
                "url": page.url,
                "screenshot_b64": shot,
                "width": 1024,
                "height": 640,
                "message": "Interactive browser ready — click or type directly on the page below, then click Save Session once signed in.",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def interactive_action(
        self,
        user_id: Optional[str],
        action: str = "refresh",
        x: Optional[float] = None,
        y: Optional[float] = None,
        text: str = "",
        key: str = "",
    ) -> dict:
        """Apply a click, keypress, typing, or refresh to the user's active interactive portal tab."""
        safe_id = self._safe_user_id(user_id)
        sess = self._interactive_sessions.get(safe_id)
        if not sess:
            return {"success": False, "expired": True, "error": "Interactive session expired — start it again."}

        page = sess["page"]
        context = sess["context"]
        portal_l = sess["portal"]
        sess["updated_at"] = datetime.now(timezone.utc)

        try:
            # Handle popup tabs automatically (e.g. Google SSO popup inside another portal)
            if len(context.pages) > 1:
                page = context.pages[-1]
                sess["page"] = page

            if action == "click" and x is not None and y is not None:
                await page.mouse.click(float(x), float(y))
                await asyncio.sleep(0.45)
            elif action == "type" and text:
                await page.keyboard.type(text, delay=10)
                await asyncio.sleep(0.15)
            elif action == "key" and key:
                await page.keyboard.press(key)
                await asyncio.sleep(0.45)
            elif action == "goto" and text:
                nav = text if text.startswith("http") else f"https://{text}"
                await page.goto(nav, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(0.5)
            else:
                await asyncio.sleep(0.2)

            if len(context.pages) > 1:
                page = context.pages[-1]
                sess["page"] = page

            if await self._is_portal_logged_in(context, page, portal_l):
                saved_n = await self._merge_context_cookies(context, user_id)
                await context.close()
                self._interactive_sessions.pop(safe_id, None)
                return {
                    "success": True,
                    "completed": True,
                    "saved_cookies": saved_n,
                    "storage_state": self._read_user_state(user_id),
                    "message": f"{sess['portal_label']} signed in! Session saved ({saved_n} cookies).",
                }

            shot = base64.b64encode(await page.screenshot(type="jpeg", quality=55)).decode("ascii")
            return {
                "success": True,
                "completed": False,
                "url": page.url,
                "screenshot_b64": shot,
                "width": 1024,
                "height": 640,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def interactive_finish(self, user_id: Optional[str]) -> dict:
        """Persist current cookies from the interactive portal tab ONLY once authenticated."""
        safe_id = self._safe_user_id(user_id)
        sess = self._interactive_sessions.get(safe_id)
        if not sess:
            return {"success": False, "error": "No active interactive login session."}
        try:
            portal_l = sess.get("portal", "")
            # Strict check for major portals so anonymous login-page cookies are never mistaken for signed-in sessions
            if portal_l in ("linkedin", "google", "microsoft"):
                is_authed = await self._is_portal_logged_in(sess["context"], sess["page"], portal_l)
                if not is_authed:
                    return {
                        "success": False,
                        "completed": False,
                        "error": f"You are not signed into {sess.get('portal_label', portal_l)} yet — finish entering your credentials/verification on the page above first, then click Save & Finish.",
                    }

            self._interactive_sessions.pop(safe_id, None)
            saved_n = await self._merge_context_cookies(sess["context"], user_id)
            await sess["context"].close()
            return {
                "success": True,
                "completed": True,
                "saved_cookies": saved_n,
                "storage_state": self._read_user_state(user_id),
                "message": f"Verified and saved {saved_n} {sess.get('portal_label', '')} session cookies!",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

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
                state_summary = {"cookies": 0, "li_at": False, "li_at_expired": False}
                if has_state:
                    try:
                        with open(state_path, "r", encoding="utf-8") as sf:
                            _sdata = json.load(sf)
                        _cks = _sdata.get("cookies") or []
                        _now = time.time()
                        _li = [c for c in _cks if "linkedin" in (c.get("domain") or "").lower() and c.get("name") == "li_at"]
                        state_summary = {
                            "cookies": len(_cks),
                            "li_at": any(not (isinstance(c.get("expires"), (int, float)) and c["expires"] > 0 and c["expires"] < _now) for c in _li),
                            "li_at_expired": bool(_li) and all(isinstance(c.get("expires"), (int, float)) and c["expires"] > 0 and c["expires"] < _now for c in _li),
                        }
                    except Exception:
                        pass
                logger.info(
                    f"Stage 1/5 session context for user={self._safe_user_id(user_id)}: state_exists={has_state} cookies={state_summary['cookies']} li_at_valid={state_summary['li_at']} li_at_expired={state_summary['li_at_expired']}"
                )

                # Unwrap common email click-tracker wrappers & normalize LinkedIn search links BEFORE launching browser
                nav_url = job_url
                if "awstrack.me/" in nav_url and "/https:" in nav_url:
                    nav_url = unquote(nav_url.split("/https:", 1)[1])
                    if not nav_url.startswith("http"):
                        nav_url = "https:" + nav_url
                if "linkedin.com/jobs/search-results" in nav_url and "originToLandingJobPostings=" in nav_url:
                    m_li = re.search(r"originToLandingJobPostings=(\d+)", nav_url)
                    if m_li:
                        nav_url = f"https://www.linkedin.com/jobs/view/{m_li.group(1)}/"

                # Instant pre-check: LinkedIn jobs require a genuine non-expired, non-revoked li_at cookie
                if "linkedin.com/jobs" in nav_url.lower():
                    _meta = self._read_session_meta(user_id)
                    _revoked_li = "LinkedIn" in (_meta.get("revoked_portals") or {})
                    if state_summary.get("li_at_expired") or _revoked_li:
                        return {
                            "success": False,
                            "status": "login_required",
                            "engine": "precheck",
                            "job_url": job_url,
                            "final_url": nav_url,
                            "error": "LinkedIn session expired. Click Reconnect LinkedIn in Sessions tab to reuse your fresh Chrome session.",
                            "message": "LinkedIn session expired. Click Reconnect LinkedIn in Sessions tab to reuse your fresh Chrome session.",
                        }
                    if not state_summary.get("li_at"):
                        return {
                            "success": False,
                            "status": "login_required",
                            "engine": "precheck",
                            "job_url": job_url,
                            "final_url": nav_url,
                            "error": "LinkedIn session not connected yet (missing li_at cookie in browser bridge). Connect the Chrome Session Bridge in Sessions tab.",
                            "message": "LinkedIn session not connected yet (missing li_at cookie in browser bridge). Connect the Chrome Session Bridge in Sessions tab.",
                        }

                stealth_ua = (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/136.0.0.0 Safari/537.36"
                )
                # Close any lingering interactive login tabs to free RAM on low-memory VMs
                await self._cleanup_stale_interactive(force_user=self._safe_user_id(user_id))
                warm_browser = await asyncio.wait_for(self._get_warm_browser(), timeout=25.0)
                context_kwargs = {
                    "viewport": {"width": 1280, "height": 900},
                    "locale": "en-US",
                    "timezone_id": "Asia/Kolkata",
                    "user_agent": stealth_ua,
                    "extra_http_headers": {"Accept-Language": "en-US,en;q=0.9"},
                }
                if has_state:
                    context_kwargs["storage_state"] = state_path
                browser = await asyncio.wait_for(warm_browser.new_context(**context_kwargs), timeout=20.0)

                await asyncio.wait_for(
                    browser.add_init_script(
                        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                    ),
                    timeout=8.0,
                )

                page = await asyncio.wait_for(browser.new_page(), timeout=15.0)
                try:
                    _ctx_cks = await browser.cookies()
                    logger.info(f"Stage 2/5 context cookies loaded: count={len(_ctx_cks)} li_at_in_ctx={any(c.get('name') == 'li_at' for c in _ctx_cks)}")
                except Exception:
                    pass

                # Navigate gracefully (SPAs often hold websockets open so networkidle can hang)
                self._set_progress(user_id, "2/5", "Opening job portal URL", nav_url[:90])
                logger.info(f"Navigating to: {nav_url}")
                _t_start = asyncio.get_running_loop().time()
                try:
                    page.set_default_timeout(12000)
                    nav_resp = await page.goto(nav_url, wait_until="commit", timeout=22000)
                except Exception as nav_err:
                    return {
                        "success": False,
                        "status": "error",
                        "engine": "browser",
                        "job_url": job_url,
                        "final_url": page.url or nav_url,
                        "error": f"Navigation failed on {nav_url[:70]}: {str(nav_err) or type(nav_err).__name__}",
                    }

                if nav_resp and nav_resp.status == 429:
                    return {
                        "success": False,
                        "status": "rate_limited",
                        "engine": "browser",
                        "job_url": job_url,
                        "final_url": page.url or nav_url,
                        "error": f"Portal returned HTTP 429 rate-limit to the cloud server on {nav_url[:70]}. Paste a direct Greenhouse/Lever/Workday company URL in Modes -> Direct Form Fill.",
                    }

                from ats_engines import router
                from ats_engines.dom_helpers import wait_for_app_settle, detect_login_wall
                from captcha_handler import captcha_handler

                try:
                    await asyncio.wait_for(wait_for_app_settle(page, timeout_ms=3500), timeout=6.0)
                except asyncio.TimeoutError:
                    pass
                if "moengage.com" in (page.url or "").lower():
                    await asyncio.sleep(2.5)

                self._set_progress(user_id, "3/5", "Checking login wall & detecting ATS", page.url[:90])
                try:
                    early_login, early_login_msg = await asyncio.wait_for(detect_login_wall(page, page.url), timeout=6.0)
                except asyncio.TimeoutError:
                    early_login, early_login_msg = False, ""
                if early_login:
                    if "linkedin.com" in (page.url or "").lower():
                        self._mark_portal_revoked(user_id, "LinkedIn")
                    logger.info(f"Stage 3/5 login wall detected for user={self._safe_user_id(user_id)} at url={page.url[:80]}")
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
                _engine_budget = max(48.0, min(58.0, 78.0 - (asyncio.get_running_loop().time() - _t_start)))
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
                        timeout=_engine_budget,
                    )
                except asyncio.TimeoutError:
                    return {
                        "success": False,
                        "status": "timeout",
                        "engine": engine_name,
                        "job_url": job_url,
                        "final_url": page.url,
                        "error": f"{engine_name} timed out after {int(_engine_budget)}s while waiting on {page.url[:80]}. Portal may block headless access or require a saved session.",
                    }

                # If specialized engine found 0 fields and wasn't blocked by login/captcha/rate-limit/expired/timeout, invoke AI HTML/CSS Extractor only within budget
                _elapsed = asyncio.get_running_loop().time() - _t_start
                if (
                    engine_name != "AIHtmlCssFormEngine"
                    and _elapsed < 30.0
                    and result.get("status") not in ("submitted", "submitted_unconfirmed", "captcha", "login_required", "expired", "timeout", "rate_limited")
                    and (result.get("fields_filled", 0) == 0 or result.get("status") == "error")
                ):
                    self._set_progress(user_id, "4/5", "Switching to AI HTML/CSS Form Extractor", page.url[:90])
                    logger.info(f"{engine_name} returned {result.get('status')}; falling back to AIHtmlCssFormEngine")
                    try:
                        _fb_budget = max(14.0, min(26.0, 54.0 - _elapsed))
                        result = await asyncio.wait_for(
                            router.generic_engine.apply(
                                page=page,
                                user_data=user_data,
                                resume_path=resume_path,
                                cover_letter=cover_letter,
                                captcha_handler=captcha_handler,
                                dry_run=dry_run,
                            ),
                            timeout=_fb_budget,
                        )
                    except asyncio.TimeoutError:
                        return {
                            "success": False,
                            "status": "timeout",
                            "engine": "ai_html_css",
                            "job_url": job_url,
                            "final_url": page.url,
                            "error": f"AI HTML/CSS Extractor timed out after 45s on {page.url[:80]}. Portal may lack a public form or require login.",
                        }
                self._set_progress(user_id, "5/5", "Finalizing & saving verification snapshot", page.url[:90])

                # Update active page if engine clicked into a new tab
                active_page = browser.pages[-1] if browser.pages else page

                if result.get("status") == "login_required" and "linkedin.com" in (active_page.url or "").lower():
                    self._mark_portal_revoked(user_id, "LinkedIn")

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
                    await asyncio.wait_for(active_page.screenshot(path=screenshot_path, full_page=False), timeout=6.0)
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
                is_to = "Timeout" in type(e).__name__
                err_msg = (
                    "Browser context timed out while preparing the session — please retry."
                    if is_to and not str(e)
                    else (str(e) or type(e).__name__)
                )
                logger.error(f"Browser apply error ({type(e).__name__}): {err_msg}")
                if is_to and browser is None:
                    self._warm_browser = None
                return {
                    "success": False,
                    "status": "timeout" if is_to else "error",
                    "error": err_msg,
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
                        await asyncio.wait_for(browser.close(), timeout=4.0)
                    except Exception:
                        # Context close hung (e.g. wedged renderer) — drop warm browser so next run starts fresh
                        try:
                            wb = self._warm_browser
                            self._warm_browser = None
                            if wb:
                                await asyncio.wait_for(wb.close(), timeout=2.0)
                        except Exception:
                            pass
                if raw_browser:
                    try:
                        await asyncio.wait_for(raw_browser.close(), timeout=4.0)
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
