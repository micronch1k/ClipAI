"""Opt-in Google AI model metadata lookup. No media, generation or billing actions."""

from dotenv import dotenv_values
from google import genai
from google.genai import types


def check():
    cfg = dotenv_values(".env", interpolate=False)
    if not cfg.get("GEMINI_API_KEY") or cfg.get("GEMINI_FREE_TIER_CONFIRMED") != "true":
        print("Check .env key and free tier confirmation.")
        return 1
    try:
        with genai.Client(
            api_key=cfg["GEMINI_API_KEY"],
            vertexai=False,
            http_options=types.HttpOptions(
                timeout=15000, retry_options=types.HttpRetryOptions(attempts=1)
            ),
        ) as client:
            model = client.models.get(model=cfg["GEMINI_MODEL"])
            print(
                "Model matches:",
                model.name == "models/" + cfg["GEMINI_MODEL"],
                "generateContent:",
                "generateContent" in (model.supported_actions or []),
            )
            return 0
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("Model metadata unavailable:", code if isinstance(code, int) else type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(check())
