"""
Hill Talks — AI Email Job Agent
Connects to Gmail via IMAP, scans for job emails, parses them,
matches against user's resume, and auto-applies via SMTP.
"""

import imaplib
import smtplib
import email
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.header import decode_header
from datetime import datetime, timedelta, timezone
from typing import Optional
import os
import logging

from email_parser import email_parser
from cover_letter import cover_letter_engine

logger = logging.getLogger(__name__)


class EmailJobAgent:
    """
    AI Job Agent that connects to Gmail, scans for job emails,
    matches against resume, and auto-applies.

    Modes:
      1. SMART (default): Ask user → wait 10min → auto-apply if no response
      2. SILENT: Auto-apply without asking
      3. MANUAL: Ask user → if no response, don't apply
    """

    GMAIL_IMAP_HOST = "imap.gmail.com"
    GMAIL_IMAP_PORT = 993
    OUTLOOK_IMAP_HOST = "outlook.office365.com"
    OUTLOOK_IMAP_PORT = 993
    GMAIL_SMTP_HOST = "smtp.gmail.com"
    GMAIL_SMTP_PORT = 587

    def __init__(self):
        self._imap_conn = None
        self._connected = False

    def connect(self, email_address: str, app_password: str, provider: str = "gmail") -> dict:
        """Connect to Gmail or Outlook/Microsoft via IMAP."""
        prov = (provider or "gmail").lower().strip()
        host = self.OUTLOOK_IMAP_HOST if prov in ("outlook", "microsoft") else self.GMAIL_IMAP_HOST
        port = self.OUTLOOK_IMAP_PORT if prov in ("outlook", "microsoft") else self.GMAIL_IMAP_PORT
        try:
            self._imap_conn = imaplib.IMAP4_SSL(host, port)
            self._imap_conn.login(email_address, app_password)
            self._connected = True
            self._email = email_address
            self._password = app_password

            # Get mailbox info
            status, data = self._imap_conn.select("INBOX")
            total_emails = int(data[0]) if status == "OK" else 0

            return {
                "success": True,
                "email": email_address,
                "provider": prov,
                "total_emails": total_emails,
                "message": f"Connected to {email_address} ({prov}) — {total_emails} emails in inbox",
            }
        except imaplib.IMAP4.error as e:
            return {
                "success": False,
                "error": f"IMAP login failed: {str(e)}",
                "hint": "Use an App Password (Google Security -> App passwords, or Microsoft Security -> App passwords), or sign in via Google/Microsoft OAuth.",
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Connection failed: {str(e)}",
            }

    def disconnect(self):
        """Close IMAP connection."""
        if self._imap_conn:
            try:
                self._imap_conn.close()
                self._imap_conn.logout()
            except Exception:
                pass
        self._connected = False

    def scan_inbox(
        self,
        email_address: str,
        app_password: str,
        since_days: int = 7,
        max_emails: int = 50,
        provider: str = "gmail",
    ) -> dict:
        """Scan inbox for job-related emails from the last N days."""
        # Connect
        conn_result = self.connect(email_address, app_password, provider=provider)
        if not conn_result["success"]:
            return conn_result

        try:
            self._imap_conn.select("INBOX")

            # Search for recent emails
            since_date = (datetime.now() - timedelta(days=since_days)).strftime("%d-%b-%Y")
            status, data = self._imap_conn.search(None, f'(SINCE "{since_date}")')

            if status != "OK":
                return {"success": False, "error": "Failed to search inbox"}

            email_ids = data[0].split()
            # Take most recent N
            email_ids = email_ids[-max_emails:] if len(email_ids) > max_emails else email_ids

            scanned = 0
            job_emails = []

            for eid in reversed(email_ids):  # Newest first
                try:
                    status, msg_data = self._imap_conn.fetch(eid, "(RFC822)")
                    if status != "OK":
                        continue

                    raw_email = msg_data[0][1]
                    msg = email.message_from_bytes(raw_email)

                    # Decode subject
                    subject = self._decode_header(msg["Subject"] or "")
                    sender = self._decode_header(msg["From"] or "")
                    date_str = msg["Date"] or ""

                    # Extract sender email
                    sender_email = ""
                    if "<" in sender and ">" in sender:
                        sender_email = sender.split("<")[1].split(">")[0]
                    elif "@" in sender:
                        sender_email = sender.strip()

                    # Get body text
                    body = self._get_email_body(msg)

                    scanned += 1

                    # Check if job-related
                    if email_parser.is_job_email(subject, body, sender_email):
                        parsed = email_parser.parse_job_email(subject, body, sender_email)
                        parsed["email_id"] = eid.decode() if isinstance(eid, bytes) else str(eid)
                        parsed["received_date"] = date_str
                        job_emails.append(parsed)

                except Exception as e:
                    logger.warning(f"Failed to parse email {eid}: {e}")
                    continue

            return {
                "success": True,
                "total_scanned": scanned,
                "job_emails_found": len(job_emails),
                "jobs": job_emails,
            }

        except Exception as e:
            return {"success": False, "error": f"Scan failed: {str(e)}"}
        finally:
            self.disconnect()

    def parse_raw_messages(self, messages: list[dict]) -> dict:
        """Parse pre-fetched messages from Gmail API or Microsoft Graph API."""
        scanned = 0
        job_emails = []
        for m in messages:
            scanned += 1
            subject = m.get("subject") or ""
            body = m.get("body") or ""
            sender_email = m.get("sender_email") or ""
            if email_parser.is_job_email(subject, body, sender_email):
                parsed = email_parser.parse_job_email(subject, body, sender_email)
                parsed["email_id"] = str(m.get("email_id") or "")
                parsed["received_date"] = m.get("received_date") or ""
                job_emails.append(parsed)
        return {
            "success": True,
            "total_scanned": scanned,
            "job_emails_found": len(job_emails),
            "jobs": job_emails,
        }

    def send_application(
        self,
        sender_email: str,
        sender_password: str,
        to_email: str,
        subject: str,
        body: str,
        resume_bytes: Optional[bytes] = None,
        resume_filename: str = "resume.pdf",
    ) -> dict:
        """Send a job application email via SMTP."""
        try:
            msg = MIMEMultipart()
            msg["From"] = sender_email
            msg["To"] = to_email
            msg["Subject"] = subject

            # Attach body
            msg.attach(MIMEText(body, "plain"))

            # Attach resume if provided
            if resume_bytes:
                attachment = MIMEApplication(resume_bytes, Name=resume_filename)
                attachment["Content-Disposition"] = f'attachment; filename="{resume_filename}"'
                msg.attach(attachment)

            # Send via SMTP
            with smtplib.SMTP(self.GMAIL_SMTP_HOST, self.GMAIL_SMTP_PORT) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.send_message(msg)

            return {
                "success": True,
                "message": f"Application sent to {to_email}",
                "sent_at": datetime.now(timezone.utc).isoformat(),
            }

        except smtplib.SMTPAuthenticationError:
            return {
                "success": False,
                "error": "SMTP authentication failed. Check your App Password.",
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to send email: {str(e)}",
            }

    def match_and_rank(
        self,
        jobs: list[dict],
        resume_skills: list[str],
    ) -> list[dict]:
        """
        Score and rank jobs by:
        1. ATS skill match (60%)
        2. Deadline proximity — sooner = higher priority (40%)
        """
        now = datetime.now()

        for job in jobs:
            # Skill match score
            job_skills = set(s.lower() for s in (job.get("skills") or []))
            user_skills = set(s.lower() for s in resume_skills)

            if job_skills:
                matching = job_skills & user_skills
                skill_score = len(matching) / len(job_skills) if job_skills else 0
            else:
                skill_score = 0.5  # Unknown requirements, neutral score

            # Deadline proximity score (closer = higher)
            deadline_str = job.get("deadline")
            deadline_score = 0.5  # Default if no deadline

            if deadline_str:
                try:
                    deadline_dt = datetime.fromisoformat(deadline_str)
                    days_left = (deadline_dt - now).days
                    if days_left < 0:
                        deadline_score = 0.0  # Expired
                    elif days_left <= 3:
                        deadline_score = 1.0  # Urgent!
                    elif days_left <= 7:
                        deadline_score = 0.8
                    elif days_left <= 14:
                        deadline_score = 0.6
                    else:
                        deadline_score = 0.4
                    job["days_until_deadline"] = max(days_left, 0)
                except (ValueError, TypeError):
                    pass

            # Combined score: 60% skills + 40% deadline
            job["skill_score"] = round(skill_score, 2)
            job["deadline_score"] = round(deadline_score, 2)
            job["match_score"] = round(0.6 * skill_score + 0.4 * deadline_score, 2)
            job["matching_skills"] = list(
                set(s.lower() for s in (job.get("skills") or [])) &
                set(s.lower() for s in resume_skills)
            )

        # Sort by match score (descending), then deadline proximity
        jobs.sort(key=lambda j: (j.get("match_score", 0), j.get("deadline_score", 0)), reverse=True)

        return jobs

    def _decode_header(self, header_val: str) -> str:
        """Decode an email header value."""
        if not header_val:
            return ""
        decoded_parts = decode_header(header_val)
        parts = []
        for part, charset in decoded_parts:
            if isinstance(part, bytes):
                parts.append(part.decode(charset or "utf-8", errors="replace"))
            else:
                parts.append(part)
        return " ".join(parts)

    def _get_email_body(self, msg) -> str:
        """Extract plain text and HTML body content from an email message."""
        plain_body = ""
        html_body = ""
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    decoded = payload.decode(charset, errors="replace")
                    if content_type == "text/plain":
                        plain_body += decoded + "\n"
                    elif content_type == "text/html":
                        html_body += decoded + "\n"
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                charset = msg.get_content_charset() or "utf-8"
                decoded = payload.decode(charset, errors="replace")
                if msg.get_content_type() == "text/html":
                    html_body = decoded
                else:
                    plain_body = decoded

        # Combine plain text and HTML so regex can extract both text and href links
        if plain_body and html_body:
            return f"{plain_body}\n---HTML---\n{html_body}"
        return plain_body or html_body or ""


# Singleton
email_agent = EmailJobAgent()
