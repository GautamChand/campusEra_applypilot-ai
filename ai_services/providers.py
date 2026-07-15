"""
Hill Talks — AI Provider Abstraction Layer

This module implements the provider pattern for AI services.
- Default: Offline providers using local open-source models.
- Future: Cloud providers (Gemini, OpenAI) can be swapped in
  by changing the AI_PROVIDER environment variable.

The backend never calls AI models directly — it always goes through
this service, making the AI layer independently scalable and swappable.
"""

import os
from abc import ABC, abstractmethod
from typing import Optional, List, Dict
from better_profanity import profanity


# ==============================
# Base Provider Interface
# ==============================

class ModerationProvider(ABC):
    """Abstract interface for content moderation."""

    @abstractmethod
    def moderate(self, text: Optional[str] = None, image_url: Optional[str] = None) -> dict:
        """
        Moderate content and return safety assessment.

        Returns dict with:
        - is_safe: bool
        - text_score: float (0.0 = safe, 1.0 = toxic)
        - image_score: float (0.0 = safe, 1.0 = nsfw)
        - flagged_categories: list[str]
        - action: str (approved/rejected/flagged_for_review)
        - details: dict
        """
        pass


class ResumeProvider(ABC):
    """Abstract interface for resume analysis."""

    @abstractmethod
    def analyze(self, resume_text: str, job_description: str) -> dict:
        pass


# ==============================
# Offline Provider (Default)
# Uses local models — no external API calls
# ==============================

class OfflineModerationProvider(ModerationProvider):
    """
    Phase 1: Keyword-based content moderation using better_profanity.
    Phase 4: Will be upgraded to transformer-based models (toxic-bert, NudeNet).
    """

    # Additional harmful content keywords beyond what better_profanity catches
    THREAT_KEYWORDS = [
        "kill", "murder", "bomb", "attack", "shoot", "weapon",
        "suicide", "self harm", "cutting", "overdose",
    ]

    HARASSMENT_KEYWORDS = [
        "stalking", "harass", "bully", "intimidate", "doxx",
    ]

    def __init__(self):
        profanity.load_censor_words()

    def moderate(self, text: Optional[str] = None, image_url: Optional[str] = None) -> dict:
        text_score = 0.0
        image_score = 0.0
        flagged_categories = []
        details = {}

        if text:
            # Check profanity
            if profanity.contains_profanity(text):
                text_score = max(text_score, 0.7)
                flagged_categories.append("profanity")
                details["censored_text"] = profanity.censor(text)

            # Check for threats
            text_lower = text.lower()
            for keyword in self.THREAT_KEYWORDS:
                if keyword in text_lower:
                    text_score = max(text_score, 0.9)
                    if "threats" not in flagged_categories:
                        flagged_categories.append("threats")
                    break

            # Check for harassment
            for keyword in self.HARASSMENT_KEYWORDS:
                if keyword in text_lower:
                    text_score = max(text_score, 0.6)
                    if "harassment" not in flagged_categories:
                        flagged_categories.append("harassment")
                    break

        if image_url:
            # Phase 1: No image moderation (requires CV models)
            # Phase 4: Will use NudeNet/OpenNSFW for image classification
            image_score = 0.0
            details["image_moderation"] = "Phase 1: Image moderation not yet active"

        # Determine action
        max_score = max(text_score, image_score)
        if max_score >= 0.8:
            action = "rejected"
            is_safe = False
        elif max_score >= 0.5:
            action = "flagged_for_review"
            is_safe = False
        else:
            action = "approved"
            is_safe = True

        return {
            "is_safe": is_safe,
            "text_score": round(text_score, 3),
            "image_score": round(image_score, 3),
            "flagged_categories": flagged_categories,
            "action": action,
            "details": details,
        }


# ==============================
# Cloud Provider Stubs (Future)
# ==============================

class GeminiModerationProvider(ModerationProvider):
    """
    Future: Google Gemini-based moderation.
    Requires GEMINI_API_KEY environment variable.
    """

    def moderate(self, text: Optional[str] = None, image_url: Optional[str] = None) -> dict:
        # TODO: Implement when funding is available
        raise NotImplementedError("Gemini provider not yet implemented")


class OpenAIModerationProvider(ModerationProvider):
    """
    Future: OpenAI moderation API.
    Requires OPENAI_API_KEY environment variable.
    """

    def moderate(self, text: Optional[str] = None, image_url: Optional[str] = None) -> dict:
        # TODO: Implement when funding is available
        raise NotImplementedError("OpenAI provider not yet implemented")


# ==============================
# Provider Factory
# ==============================

def get_moderation_provider() -> ModerationProvider:
    """
    Factory function that returns the appropriate moderation provider
    based on the AI_PROVIDER environment variable.

    Supported values:
    - "offline" (default): Local keyword-based moderation
    - "gemini": Google Gemini API (future)
    - "openai": OpenAI moderation API (future)
    """
    provider_name = os.environ.get("AI_PROVIDER", "offline").lower()

    providers = {
        "offline": OfflineModerationProvider,
        "gemini": GeminiModerationProvider,
        "openai": OpenAIModerationProvider,
    }

    provider_class = providers.get(provider_name, OfflineModerationProvider)
    return provider_class()
