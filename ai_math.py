import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import keyring


KEYRING_SERVICE = "ModernPythonCalculator"
MAX_QUESTION_LENGTH = 12000
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 60
SYSTEM_PROMPT = (
    "You are a careful mathematics tutor. Solve the user's mathematical "
    "question and show clear, concise reasoning steps. Check arithmetic "
    "before giving a final answer. State assumptions when needed, ask for "
    "clarification if the problem is ambiguous, and do not claim certainty "
    "when you cannot verify a result."
)


class AIProviderError(Exception):
    """A safe, user-facing error from AI configuration or a provider."""


def store_api_key(provider, api_key):
    _validate_provider(provider)
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("Enter a non-empty API key.")
    keyring.set_password(KEYRING_SERVICE, provider, api_key.strip())


def get_api_key(provider):
    _validate_provider(provider)
    return keyring.get_password(KEYRING_SERVICE, provider)


def remove_api_key(provider):
    _validate_provider(provider)
    if keyring.get_password(KEYRING_SERVICE, provider) is not None:
        keyring.delete_password(KEYRING_SERVICE, provider)


def _validate_provider(provider):
    if provider not in ("OpenAI", "Anthropic", "Google Gemini", "OpenAI-compatible"):
        raise ValueError("Choose a supported AI provider.")


def validate_custom_base_url(base_url):
    if not isinstance(base_url, str):
        raise ValueError("Enter a valid API base URL.")
    parsed = urlsplit(base_url.strip())
    if (
        parsed.scheme not in ("https", "http")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("The API base URL must be a valid HTTPS URL.")
    if parsed.scheme == "http" and parsed.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):
        raise ValueError("Use HTTPS for non-local API endpoints.")
    return base_url.strip().rstrip("/")


def _post_json(url, headers, payload, provider):
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            response_body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        raise AIProviderError(
            f"{provider} returned HTTP {error.code}. Check the model, API key, "
            "and provider account."
        ) from error
    except (TimeoutError, URLError, OSError) as error:
        raise AIProviderError(
            f"Could not reach {provider}. Check the network connection and endpoint."
        ) from error

    if len(response_body) > MAX_RESPONSE_BYTES:
        raise AIProviderError(f"{provider} returned an unexpectedly large response.")
    try:
        return json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AIProviderError(f"{provider} returned an invalid response.") from error


def _openai_compatible_answer(data, provider):
    if not isinstance(data, dict):
        raise AIProviderError(f"{provider} returned an invalid response.")
    try:
        content = data["choices"][0]["message"]["content"]
    except (IndexError, KeyError, TypeError) as error:
        raise AIProviderError(f"{provider} returned no answer.") from error
    if isinstance(content, str):
        answer = content
    elif isinstance(content, list):
        answer = "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
    else:
        answer = ""
    if not answer.strip():
        raise AIProviderError(f"{provider} returned no answer.")
    return answer.strip()


def _anthropic_answer(data):
    if not isinstance(data, dict):
        raise AIProviderError("Anthropic returned an invalid response.")
    blocks = data.get("content")
    if not isinstance(blocks, list):
        raise AIProviderError("Anthropic returned no answer.")
    answer = "\n".join(
        block["text"]
        for block in blocks
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    )
    if not answer.strip():
        raise AIProviderError("Anthropic returned no answer.")
    return answer.strip()


def _gemini_answer(data):
    if not isinstance(data, dict):
        raise AIProviderError("Google Gemini returned an invalid response.")
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (IndexError, KeyError, TypeError) as error:
        raise AIProviderError("Google Gemini returned no answer.") from error
    answer = "\n".join(
        part["text"]
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )
    if not answer.strip():
        raise AIProviderError("Google Gemini returned no answer.")
    return answer.strip()


def ask_math_question(question, provider, model, api_key, custom_base_url=""):
    _validate_provider(provider)
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Enter a math question.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise ValueError(f"Questions must be {MAX_QUESTION_LENGTH} characters or fewer.")
    if not isinstance(model, str) or not model.strip() or len(model) > 200:
        raise ValueError("Enter a valid model name.")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("Save an API key in AI Settings first.")

    model = model.strip()
    question = question.strip()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    if provider in ("OpenAI", "OpenAI-compatible"):
        base_url = (
            "https://api.openai.com/v1"
            if provider == "OpenAI"
            else validate_custom_base_url(custom_base_url)
        )
        data = _post_json(
            f"{base_url}/chat/completions",
            {"Authorization": f"Bearer {api_key.strip()}"},
            {"model": model, "messages": messages, "temperature": 0.2},
            provider,
        )
        return _openai_compatible_answer(data, provider)

    if provider == "Anthropic":
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            {
                "x-api-key": api_key.strip(),
                "anthropic-version": "2023-06-01",
            },
            {
                "model": model,
                "max_tokens": 4096,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": question}],
            },
            provider,
        )
        return _anthropic_answer(data)

    model_path = quote(model, safe="-_.")
    data = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_path}:generateContent",
        {"x-goog-api-key": api_key.strip()},
        {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": question}]}],
            "generationConfig": {"temperature": 0.2},
        },
        provider,
    )
    return _gemini_answer(data)
