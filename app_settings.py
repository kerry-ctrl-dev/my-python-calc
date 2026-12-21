import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


APP_DIRECTORY_NAME = "modern-python-calculator"
AI_PROVIDERS = ("OpenAI", "Anthropic", "Google Gemini", "OpenAI-compatible")
DEFAULT_MODELS = {
    "OpenAI": "gpt-4.1-mini",
    "Anthropic": "claude-3-7-sonnet-latest",
    "Google Gemini": "gemini-2.5-flash",
    "OpenAI-compatible": "gpt-4.1-mini",
}


@dataclass(frozen=True)
class AppSettings:
    ai_provider: str = "OpenAI"
    ai_model: str = DEFAULT_MODELS["OpenAI"]
    custom_api_base_url: str = "https://api.openai.com/v1"
    google_client_id: str = ""
    google_profile: dict | None = None


def user_data_directory():
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / APP_DIRECTORY_NAME


def settings_file_path():
    return user_data_directory() / "settings.json"


def _validate_profile(profile):
    if profile is None:
        return None
    if not isinstance(profile, dict):
        raise ValueError("Google profile must be an object.")
    required = ("sub", "email", "name")
    if any(not isinstance(profile.get(key), str) for key in required):
        raise ValueError("Google profile is missing valid identity fields.")
    return {key: profile[key] for key in required}


def load_app_settings(path=None):
    settings_path = Path(path) if path is not None else settings_file_path()
    if not settings_path.exists():
        return AppSettings()

    data = json.loads(settings_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Settings file must contain an object.")

    provider = data.get("ai_provider", AppSettings.ai_provider)
    model = data.get("ai_model", AppSettings.ai_model)
    base_url = data.get("custom_api_base_url", AppSettings.custom_api_base_url)
    client_id = data.get("google_client_id", "")
    if provider not in AI_PROVIDERS:
        raise ValueError("Settings contain an unsupported AI provider.")
    if not isinstance(model, str) or not model.strip() or len(model) > 200:
        raise ValueError("Settings contain an invalid AI model.")
    if not isinstance(base_url, str) or len(base_url) > 2048:
        raise ValueError("Settings contain an invalid API base URL.")
    if not isinstance(client_id, str) or len(client_id) > 512:
        raise ValueError("Settings contain an invalid Google OAuth client ID.")

    return AppSettings(
        ai_provider=provider,
        ai_model=model.strip(),
        custom_api_base_url=base_url.strip(),
        google_client_id=client_id.strip(),
        google_profile=_validate_profile(data.get("google_profile")),
    )


def save_app_settings(settings, path=None):
    if not isinstance(settings, AppSettings):
        raise TypeError("settings must be an AppSettings instance.")
    settings_path = Path(path) if path is not None else settings_file_path()
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = settings_path.with_name(settings_path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary_path, settings_path)
    if os.name != "nt":
        settings_path.chmod(0o600)
