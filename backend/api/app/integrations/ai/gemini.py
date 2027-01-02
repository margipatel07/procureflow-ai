import logging

from google import genai

from app.core.config import settings
from app.integrations.ai.base import AIProvider, AIProviderError

logger = logging.getLogger(__name__)


class GeminiProvider(AIProvider):
    """Gemini implementation of the common AI provider interface."""

    def generate_response(
        self,
        *,
        system_instruction: str,
        prompt: str,
    ) -> str:
        if not settings.gemini_api_key:
            raise AIProviderError("AI provider is not configured.")

        try:
            with genai.Client(api_key=settings.gemini_api_key) as client:
                interaction = client.interactions.create(
                    model=settings.gemini_model,
                    input=prompt,
                    system_instruction=system_instruction,
                    store=False,
                    timeout=settings.ai_request_timeout_seconds,
                )

            response_text = getattr(interaction, "output_text", None)

            if not response_text or not response_text.strip():
                raise AIProviderError("AI provider returned an empty response.")

            return response_text.strip()

        except AIProviderError:
            raise
        except Exception:
            logger.exception("Gemini provider request failed.")
            raise AIProviderError(
                "AI service is temporarily unavailable."
            ) from None
