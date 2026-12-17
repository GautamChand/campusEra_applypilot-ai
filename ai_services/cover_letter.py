"""
Hill Talks — Cover Letter Template Engine
Generates tailored cover letters using a professional template with dynamic field substitution.
"""

from datetime import datetime
from typing import Optional


class CoverLetterEngine:
    """Generates cover letters from a template with dynamic fields."""

    TEMPLATE = """Dear Hiring Manager,

I am writing to express my keen interest in the {job_title} position at {company}. As a {education_level} student at Graphic Era Hill University{campus_suffix}, I am confident that my skills and academic background make me a strong candidate for this role.

{skills_paragraph}

{experience_paragraph}

{motivation_paragraph}

I am available to start {availability} and would welcome the opportunity to discuss how my background aligns with your team's goals. I have attached my resume for your review.

Thank you for considering my application. I look forward to the opportunity to contribute to {company}.

Sincerely,
{full_name}
{email}
{phone}
Graphic Era Hill University{campus_suffix}"""

    def generate(
        self,
        job_title: str,
        company: str,
        user_name: str,
        user_email: str,
        user_phone: str = "",
        user_skills: list[str] = None,
        user_experience: list[str] = None,
        user_education: str = "B.Tech",
        user_campus: str = "",
        job_skills: list[str] = None,
        availability: str = "immediately",
    ) -> str:
        """Generate a cover letter with dynamic field substitution."""

        # Campus suffix
        campus_suffix = f", {user_campus} Campus" if user_campus else ""

        # Skills paragraph
        skills_paragraph = self._build_skills_paragraph(
            user_skills or [], job_skills or [], job_title
        )

        # Experience paragraph
        experience_paragraph = self._build_experience_paragraph(
            user_experience or [], job_title
        )

        # Motivation paragraph
        motivation_paragraph = self._build_motivation_paragraph(company, job_title)

        return self.TEMPLATE.format(
            job_title=job_title,
            company=company,
            full_name=user_name,
            email=user_email,
            phone=user_phone if user_phone else "Available on request",
            education_level=user_education,
            campus_suffix=campus_suffix,
            skills_paragraph=skills_paragraph,
            experience_paragraph=experience_paragraph,
            motivation_paragraph=motivation_paragraph,
            availability=availability,
        )

    def _build_skills_paragraph(
        self, user_skills: list[str], job_skills: list[str], job_title: str
    ) -> str:
        """Build a paragraph highlighting matching skills."""
        if not user_skills:
            return (
                f"Through my coursework and personal projects, I have developed "
                f"a strong foundation relevant to the {job_title} role."
            )

        # Find matching skills
        user_lower = {s.lower() for s in user_skills}
        job_lower = {s.lower() for s in job_skills} if job_skills else set()

        matching = [s for s in user_skills if s.lower() in job_lower]
        other_relevant = [s for s in user_skills if s.lower() not in job_lower][:5]

        if matching:
            match_str = ", ".join(matching[:6])
            para = (
                f"I bring hands-on experience with {match_str}, which directly "
                f"align with the requirements for this position."
            )
            if other_relevant:
                extra = ", ".join(other_relevant[:3])
                para += f" Additionally, my proficiency in {extra} complements these core competencies."
            return para
        else:
            all_skills = ", ".join(user_skills[:6])
            return (
                f"My technical toolkit includes {all_skills}, and I am eager to "
                f"apply these skills in the context of the {job_title} role."
            )

    def _build_experience_paragraph(
        self, experience: list[str], job_title: str
    ) -> str:
        """Build a paragraph about relevant experience."""
        if not experience:
            return (
                f"While I am early in my career, I have actively pursued practical "
                f"experience through academic projects, hackathons, and self-directed "
                f"learning that have prepared me for real-world challenges."
            )

        exp_count = len(experience)
        if exp_count == 1:
            return (
                f"In my role as {experience[0]}, I developed practical skills "
                f"that are directly transferable to this position. This experience "
                f"has strengthened my ability to deliver results in a professional setting."
            )
        else:
            exp_list = " and ".join(experience[:2])
            return (
                f"Through my experience as {exp_list}, I have honed both my technical "
                f"and collaborative skills. These roles have given me a solid foundation "
                f"in delivering quality work within team-oriented environments."
            )

    def _build_motivation_paragraph(self, company: str, job_title: str) -> str:
        """Build a motivation/closing paragraph."""
        return (
            f"I am particularly drawn to {company} because of its reputation for "
            f"innovation and growth. The {job_title} position aligns perfectly with "
            f"my career aspirations, and I am excited about the possibility of "
            f"contributing to your team's success."
        )

    def generate_application_email_body(
        self,
        job_title: str,
        company: str,
        user_name: str,
        cover_letter: str,
    ) -> str:
        """Generate the full email body for the application."""
        return f"""Subject: Application for {job_title} - {user_name}

{cover_letter}

---
This application was sent via Hill Talks AI Job Agent on behalf of {user_name}.
"""

    def generate_email_subject(
        self, job_title: str, user_name: str
    ) -> str:
        """Generate professional email subject line."""
        return f"Application for {job_title} - {user_name}"


# Singleton
cover_letter_engine = CoverLetterEngine()
