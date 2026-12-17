"""
Hill Talks — CAPTCHA Detection & Notification Handler
Detects CAPTCHAs (reCAPTCHA, hCaptcha, Turnstile) and notifies user via email.
Hybrid approach: Agent pauses, user solves manually, agent resumes.
"""

import asyncio
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class CaptchaHandler:
    """
    Detects CAPTCHAs on job application pages and handles the
    pause-notify-wait-resume workflow.
    """

    # Known CAPTCHA element selectors
    CAPTCHA_SELECTORS = [
        # Google reCAPTCHA
        'iframe[src*="recaptcha"]',
        '.g-recaptcha',
        '#recaptcha',
        'div[data-sitekey]',

        # hCaptcha
        'iframe[src*="hcaptcha"]',
        '.h-captcha',
        'div[data-hcaptcha-sitekey]',

        # Cloudflare Turnstile
        '.cf-turnstile',
        'iframe[src*="turnstile"]',
        'iframe[src*="challenges.cloudflare"]',

        # Generic CAPTCHA patterns
        '#captcha',
        '.captcha',
        'img[alt*="captcha" i]',
        'img[src*="captcha" i]',
    ]

    # CAPTCHA page text indicators
    CAPTCHA_TEXT_PATTERNS = [
        "I'm not a robot",
        "Verify you are human",
        "prove you're not a robot",
        "security check",
        "complete the challenge",
    ]

    GMAIL_SMTP_HOST = "smtp.gmail.com"
    GMAIL_SMTP_PORT = 587

    async def detect(self, page) -> bool:
        """Check if the current page has a VISIBLE, interactive CAPTCHA.
        Ignores invisible reCAPTCHA v3 badges that auto-solve."""

        # Only check selectors that indicate an interactive challenge
        INTERACTIVE_SELECTORS = [
            '.g-recaptcha:not([data-size="invisible"])',  # visible reCAPTCHA only
            'div[data-sitekey]:not([data-size="invisible"])',
            '.h-captcha',
            'div[data-hcaptcha-sitekey]',
            '.cf-turnstile',
            '#captcha',
            '.captcha',
        ]

        for selector in INTERACTIVE_SELECTORS:
            try:
                el = page.locator(selector).first
                if await el.count() > 0 and await el.is_visible():
                    # Check if it's large enough to be interactive (not a tiny badge)
                    box = await el.bounding_box()
                    if box and box["width"] > 60 and box["height"] > 60:
                        logger.warning(f"CAPTCHA detected (interactive): {selector}")
                        return True
            except Exception:
                pass

        # Check for full-page CAPTCHA challenge text
        CHALLENGE_TEXT = [
            "I'm not a robot",
            "Verify you are human",
            "prove you're not a robot",
            "complete the challenge",
        ]
        try:
            page_text = await page.inner_text("body")
            for pattern in CHALLENGE_TEXT:
                if pattern.lower() in page_text.lower():
                    logger.warning(f"CAPTCHA text detected: {pattern}")
                    return True
        except Exception:
            pass

        return False

    async def notify_user_email(
        self,
        sender_email: str,
        sender_password: str,
        job_url: str,
        company: str,
        job_title: str,
    ) -> bool:
        """Send CAPTCHA notification email to the user."""
        try:
            msg = MIMEMultipart()
            msg["From"] = sender_email
            msg["To"] = sender_email  # Send to self
            msg["Subject"] = f"🔒 CAPTCHA Alert — {company} Application Needs Your Help"

            body = f"""
Hi,

Your AI Job Agent encountered a CAPTCHA while applying to:

🏢 Company: {company}
📋 Position: {job_title}
🔗 URL: {job_url}

⏰ The agent is PAUSED and waiting for you to solve the CAPTCHA.
   You have 10 minutes before it skips this application.

What to do:
1. Open the Agent Dashboard on Hill Talks
2. Click "Solve CAPTCHA" on the pending job
3. A browser window will open — solve the CAPTCHA
4. The agent will automatically resume and submit

—
Hill Talks AI Job Agent
{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
"""
            msg.attach(MIMEText(body, "plain"))

            with smtplib.SMTP(self.GMAIL_SMTP_HOST, self.GMAIL_SMTP_PORT) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.send_message(msg)

            logger.info(f"CAPTCHA notification sent to {sender_email}")
            return True

        except Exception as e:
            logger.error(f"Failed to send CAPTCHA notification: {e}")
            return False

    async def wait_for_resolution(
        self,
        page,
        timeout: int = 600,
        poll_interval: int = 5,
    ) -> bool:
        """
        Wait for user to solve the CAPTCHA.
        Polls every `poll_interval` seconds, up to `timeout` seconds.
        Returns True if CAPTCHA was solved, False if timed out.
        """
        elapsed = 0
        logger.info(f"Waiting for CAPTCHA resolution (timeout: {timeout}s)")

        while elapsed < timeout:
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

            # Check if CAPTCHA is still present
            still_captcha = await self.detect(page)
            if not still_captcha:
                logger.info(f"CAPTCHA resolved after {elapsed}s!")
                return True

            if elapsed % 30 == 0:
                logger.info(f"Still waiting for CAPTCHA... ({elapsed}s / {timeout}s)")

        logger.warning(f"CAPTCHA timeout after {timeout}s")
        return False


# Singleton
captcha_handler = CaptchaHandler()
