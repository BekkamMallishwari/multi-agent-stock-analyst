import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

logger = logging.getLogger(__name__)

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(_BACKEND_ENV_FILE)


class GeminiConfigurationError(Exception):
    """Raised when the Gemini service is missing required configuration."""


class GeminiAPIError(Exception):
    """Raised when Gemini cannot complete a request."""


def generate_response(prompt: str) -> str:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise GeminiConfigurationError(
            "GOOGLE_API_KEY is not configured for the backend."
        )

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    try:
        model = ChatGoogleGenerativeAI(model=model_name, api_key=api_key)
        result = model.invoke(prompt)
        response = result.text
        if not response:
            raise ValueError("Gemini returned an empty response.")
        return response
    except Exception as exc:
        logger.error("Gemini request failed (%s).", type(exc).__name__)
        raise GeminiAPIError("Gemini request failed.") from None
