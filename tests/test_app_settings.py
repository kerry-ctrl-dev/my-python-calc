import json
import tempfile
import unittest
from pathlib import Path

from app_settings import AppSettings, load_app_settings, save_app_settings


class AppSettingsTests(unittest.TestCase):
    def test_settings_round_trip_without_api_key_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            settings = AppSettings(
                ai_provider="Google Gemini",
                ai_model="gemini-test",
                custom_api_base_url="https://example.test/v1",
                google_client_id="desktop-client-id",
                google_profile={
                    "sub": "google-user-id",
                    "email": "user@example.test",
                    "name": "Test User",
                },
            )

            save_app_settings(settings, path)
            saved_json = json.loads(path.read_text(encoding="utf-8"))

            self.assertEqual(load_app_settings(path), settings)
            self.assertNotIn("api_key", saved_json)
            self.assertNotIn("token", saved_json)

    def test_missing_settings_returns_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = load_app_settings(Path(directory) / "missing.json")

        self.assertEqual(settings.ai_provider, "OpenAI")
        self.assertEqual(settings.google_profile, None)

    def test_invalid_provider_and_profile_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"ai_provider": "unknown"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_app_settings(path)

            path.write_text(
                json.dumps({"google_profile": {"email": "invalid"}}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_app_settings(path)


if __name__ == "__main__":
    unittest.main()
