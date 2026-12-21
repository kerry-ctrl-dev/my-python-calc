import json
import unittest
from unittest.mock import MagicMock, patch

from ai_math import (
    AIProviderError,
    ask_math_question,
    get_api_key,
    remove_api_key,
    store_api_key,
    validate_custom_base_url,
)


def response_with_json(payload):
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps(payload).encode("utf-8")
    return response


class AIProviderTests(unittest.TestCase):
    @patch("ai_math.urlopen")
    def test_openai_compatible_request_uses_bearer_header_and_parses_answer(self, urlopen):
        urlopen.return_value = response_with_json(
            {"choices": [{"message": {"content": "Steps\nAnswer: 42"}}]}
        )

        answer = ask_math_question(
            "What is 6 times 7?",
            "OpenAI",
            "test-model",
            "secret-key",
        )

        request = urlopen.call_args.args[0]
        self.assertEqual(answer, "Steps\nAnswer: 42")
        self.assertEqual(request.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-key")
        self.assertNotIn("secret-key", request.full_url)

    @patch("ai_math.urlopen")
    def test_anthropic_request_uses_native_message_format(self, urlopen):
        urlopen.return_value = response_with_json(
            {"content": [{"type": "text", "text": "The answer is 42."}]}
        )

        answer = ask_math_question(
            "What is 6 times 7?",
            "Anthropic",
            "claude-test",
            "anthropic-key",
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(answer, "The answer is 42.")
        self.assertEqual(request.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(request.get_header("X-api-key"), "anthropic-key")
        self.assertEqual(payload["messages"][0]["content"], "What is 6 times 7?")

    @patch("ai_math.urlopen")
    def test_gemini_request_sends_api_key_in_header_not_url(self, urlopen):
        urlopen.return_value = response_with_json(
            {
                "candidates": [
                    {"content": {"parts": [{"text": "The answer is 42."}]}}
                ]
            }
        )

        answer = ask_math_question(
            "What is 6 times 7?",
            "Google Gemini",
            "gemini-test",
            "gemini-key",
        )

        request = urlopen.call_args.args[0]
        self.assertEqual(answer, "The answer is 42.")
        self.assertEqual(request.get_header("X-goog-api-key"), "gemini-key")
        self.assertNotIn("gemini-key", request.full_url)

    @patch("ai_math.urlopen")
    def test_custom_compatible_endpoint_uses_chat_completions(self, urlopen):
        urlopen.return_value = response_with_json(
            {"choices": [{"message": {"content": "Answer"}}]}
        )

        ask_math_question(
            "Solve x + 1 = 2",
            "OpenAI-compatible",
            "custom-model",
            "custom-key",
            "https://example.test/v1/",
        )

        self.assertEqual(
            urlopen.call_args.args[0].full_url,
            "https://example.test/v1/chat/completions",
        )

    def test_custom_endpoint_requires_https_except_for_loopback(self):
        self.assertEqual(
            validate_custom_base_url("http://127.0.0.1:1234/v1"),
            "http://127.0.0.1:1234/v1",
        )
        with self.assertRaises(ValueError):
            validate_custom_base_url("http://example.test/v1")
        with self.assertRaises(ValueError):
            validate_custom_base_url("https://user:password@example.test/v1")

    def test_invalid_question_and_empty_answer_are_reported(self):
        with self.assertRaisesRegex(ValueError, "Enter a math question"):
            ask_math_question("", "OpenAI", "model", "key")

        with patch("ai_math.urlopen") as urlopen:
            urlopen.return_value = response_with_json(
                {"choices": [{"message": {"content": ""}}]}
            )
            with self.assertRaises(AIProviderError):
                ask_math_question("Question", "OpenAI", "model", "key")

    @patch("ai_math.keyring.delete_password")
    @patch("ai_math.keyring.get_password", return_value="stored-key")
    @patch("ai_math.keyring.set_password")
    def test_api_keys_are_managed_by_the_credential_store(
        self,
        set_password,
        get_password,
        delete_password,
    ):
        store_api_key("OpenAI", " new-key ")
        self.assertEqual(get_api_key("OpenAI"), "stored-key")
        remove_api_key("OpenAI")

        set_password.assert_called_once_with("ModernPythonCalculator", "OpenAI", "new-key")
        get_password.assert_called_with("ModernPythonCalculator", "OpenAI")
        delete_password.assert_called_once_with("ModernPythonCalculator", "OpenAI")


if __name__ == "__main__":
    unittest.main()
