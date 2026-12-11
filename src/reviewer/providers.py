"""LLM provider construction."""

from reviewer.config import Settings
from reviewer.llm import AnthropicClient, LLMClient


def create_llm(settings: Settings) -> LLMClient:
    """Create the configured provider implementation."""
    if settings.llm_provider == "anthropic":
        if settings.anthropic_api_key is None:
            raise ValueError("ANTHROPIC_API_KEY is required for Anthropic reviews.")
        return AnthropicClient(
            api_key=settings.anthropic_api_key.get_secret_value(),
            model=settings.model_name,
        )
    raise ValueError(
        "LLM_PROVIDER=openai is reserved for the provider interface; "
        "the Anthropic adapter is the implemented provider."
    )
