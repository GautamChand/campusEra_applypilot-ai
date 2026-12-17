"""
Hill Talks — ATS Application Router
Routes job URLs to the correct ATS engine based on URL patterns.
Multi-tier fallback: Workday → Greenhouse → Generic Regex → Unknown
"""

from typing import Optional
import logging

logger = logging.getLogger(__name__)


class ApplicationRouter:
    """
    Routes job application URLs to the correct ATS engine.

    Tier 1: Workday (data-automation-id selectors) — Microsoft, Sony, Fortune 500
    Tier 2: Greenhouse (standard id selectors) — Tech startups
    Tier 3: Generic (regex label matching) — Everything else
    Tier 4: Unknown → falls back to email apply
    """

    def __init__(self):
        from .workday import WorkdayEngine
        from .greenhouse import GreenhouseEngine
        from .eightfold import EightfoldEngine
        from .generic import GenericFormEngine

        self.engines = [
            WorkdayEngine(),
            GreenhouseEngine(),
            EightfoldEngine(),
        ]
        self.generic_engine = GenericFormEngine()

    def detect_engine(self, url: str):
        """Detect the ATS platform from the job URL."""
        url_lower = url.lower()

        for engine in self.engines:
            for pattern in engine.URL_PATTERNS:
                if pattern in url_lower:
                    logger.info(f"Detected ATS: {engine.__class__.__name__} for {url}")
                    return engine

        logger.info(f"No known ATS detected for {url}, using GenericFormEngine")
        return self.generic_engine

    def get_engine_name(self, url: str) -> str:
        """Return the name of the detected engine."""
        engine = self.detect_engine(url)
        return engine.__class__.__name__


router = ApplicationRouter()
