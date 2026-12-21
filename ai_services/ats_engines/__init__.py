"""
Hill Talks — ATS Application Router
Routes job URLs to the dedicated ATS engine based on URL patterns,
with universal DOM/iframe fallback via GenericFormEngine.
"""

import logging

logger = logging.getLogger(__name__)


class ApplicationRouter:
    """
    Routes job application URLs to the best matching ATS engine:
    - Workday (*.myworkdayjobs.com)
    - Greenhouse (boards.greenhouse.io / job-boards.greenhouse.io / grnh.se)
    - Lever (jobs.lever.co)
    - Ashby (jobs.ashbyhq.com)
    - Google Forms (docs.google.com/forms / forms.gle)
    - Unstop (unstop.com)
    - Eightfold / Microsoft Careers (*.eightfold.ai / careers.microsoft.com)
    - GenericFormEngine (universal multi-step + iframe form filler)
    """

    def __init__(self):
        from .workday import WorkdayEngine
        from .greenhouse import GreenhouseEngine
        from .lever import LeverEngine
        from .ashby import AshbyEngine
        from .google_forms import GoogleFormsEngine
        from .unstop import UnstopEngine
        from .eightfold import EightfoldEngine
        from .linkedin import LinkedInEngine
        from .ai_html_extractor import AIHtmlCssFormEngine

        self.engines = [
            WorkdayEngine(),
            GreenhouseEngine(),
            LeverEngine(),
            AshbyEngine(),
            GoogleFormsEngine(),
            UnstopEngine(),
            EightfoldEngine(),
            LinkedInEngine(),
        ]
        self.generic_engine = AIHtmlCssFormEngine()

    def detect_engine(self, url: str):
        """Detect the ATS platform from the job URL; fallback to AI HTML/CSS Extractor."""
        url_lower = (url or "").lower()

        for engine in self.engines:
            for pattern in engine.URL_PATTERNS:
                if pattern in url_lower:
                    logger.info(f"Detected ATS: {engine.__class__.__name__} for {url}")
                    return engine

        logger.info(f"No specific ATS pattern matched for {url}, using AIHtmlCssFormEngine")
        return self.generic_engine

    def get_engine_name(self, url: str) -> str:
        """Return the name of the detected engine."""
        engine = self.detect_engine(url)
        return engine.__class__.__name__


router = ApplicationRouter()
