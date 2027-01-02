from abc import ABC, abstractmethod


class AIProviderError(Exception):
    """Raised when an AI provider cannot complete a request."""


class AIProvider(ABC):
    """Common interface for all AI providers."""

    @abstractmethod
    def generate_response(
        self,
        *,
        system_instruction: str,
        prompt: str,
    ) -> str:
        """Generate a text response from the supplied prompt."""
        raise NotImplementedError
