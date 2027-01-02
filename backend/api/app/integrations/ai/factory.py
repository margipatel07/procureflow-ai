from app.core.config import settings
from app.integrations.ai.base import AIProvider, AIProviderError
from app.integrations.ai.gemini import GeminiProvider


def get_ai_provider() -> AIProvider:
    """Return the configured AI provider."""

    provider = settings.ai_provider.strip().lower()

    if provider == "gemini":
        return GeminiProvider()

    raise AIProviderError(
        f"Unsupported AI provider: {provider}"
    )
