import base64
import hashlib
import http.client
import json
import threading
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from google_signin import (
    GoogleSignInError,
    _OAuthCallbackServer,
    _exchange_code,
    build_authorization_url,
    create_pkce_pair,
)


class GoogleSignInTests(unittest.TestCase):
    def test_authorization_url_uses_openid_and_pkce(self):
        verifier, challenge = create_pkce_pair()
        url = build_authorization_url(
            "desktop-client-id",
            "http://127.0.0.1:54321/",
            "state-value",
            challenge,
            "nonce-value",
        )
        query = parse_qs(urlsplit(url).query)

        self.assertEqual(
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii"),
            challenge,
        )
        self.assertEqual(query["client_id"], ["desktop-client-id"])
        self.assertEqual(query["state"], ["state-value"])
        self.assertEqual(query["nonce"], ["nonce-value"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], ["openid email profile"])

    def test_callback_rejects_mismatched_state(self):
        with _OAuthCallbackServer(("127.0.0.1", 0), "expected-state") as server:
            worker = threading.Thread(target=server.handle_request)
            worker.start()
            connection = http.client.HTTPConnection(
                "127.0.0.1",
                server.server_port,
                timeout=5,
            )
            connection.request("GET", "/?code=auth-code&state=wrong-state")
            response = connection.getresponse()
            response.read()
            worker.join(timeout=5)

            self.assertEqual(response.status, 400)
            self.assertIsNone(server.authorization_code)
            self.assertFalse(server.callback_complete)

            connection.close()

    def test_callback_accepts_authorization_code_with_matching_state(self):
        with _OAuthCallbackServer(("127.0.0.1", 0), "expected-state") as server:
            worker = threading.Thread(target=server.handle_request)
            worker.start()
            connection = http.client.HTTPConnection(
                "127.0.0.1",
                server.server_port,
                timeout=5,
            )
            connection.request("GET", "/?code=auth-code&state=expected-state")
            response = connection.getresponse()
            response.read()
            worker.join(timeout=5)

            self.assertEqual(response.status, 200)
            self.assertEqual(server.authorization_code, "auth-code")
            self.assertTrue(server.callback_complete)

            connection.close()

    @patch("google_signin.id_token.verify_oauth2_token")
    @patch("google_signin.urlopen")
    def test_code_exchange_validates_audience_and_verified_profile(
        self,
        urlopen,
        verify_token,
    ):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"id_token": "signed-id-token"}).encode("utf-8")
        urlopen.return_value = response
        verify_token.return_value = {
            "sub": "google-user-id",
            "email": "user@example.test",
            "name": "Test User",
            "email_verified": True,
            "nonce": "request-nonce",
        }

        profile = _exchange_code(
            "authorization-code",
            "desktop-client-id",
            "http://127.0.0.1:54321/",
            "pkce-verifier",
            "request-nonce",
        )

        self.assertEqual(
            profile,
            {
                "sub": "google-user-id",
                "email": "user@example.test",
                "name": "Test User",
            },
        )
        verify_token.assert_called_once()
        self.assertEqual(verify_token.call_args.kwargs["audience"], "desktop-client-id")
        self.assertNotIn("authorization-code", urlopen.call_args.args[0].full_url)

    @patch("google_signin.id_token.verify_oauth2_token")
    @patch("google_signin.urlopen")
    def test_unverified_google_email_is_rejected(self, urlopen, verify_token):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"id_token": "signed-id-token"}).encode("utf-8")
        urlopen.return_value = response
        verify_token.return_value = {
            "sub": "google-user-id",
            "email": "user@example.test",
            "email_verified": False,
            "nonce": "request-nonce",
        }

        with self.assertRaisesRegex(GoogleSignInError, "not verified"):
            _exchange_code(
                "authorization-code",
                "desktop-client-id",
                "http://127.0.0.1:54321/",
                "pkce-verifier",
                "request-nonce",
            )

    @patch("google_signin.id_token.verify_oauth2_token")
    @patch("google_signin.urlopen")
    def test_identity_token_nonce_must_match_sign_in_request(self, urlopen, verify_token):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"id_token": "signed-id-token"}).encode("utf-8")
        urlopen.return_value = response
        verify_token.return_value = {
            "sub": "google-user-id",
            "email": "user@example.test",
            "email_verified": True,
            "nonce": "different-request",
        }

        with self.assertRaisesRegex(GoogleSignInError, "did not match"):
            _exchange_code(
                "authorization-code",
                "desktop-client-id",
                "http://127.0.0.1:54321/",
                "pkce-verifier",
                "expected-request",
            )


if __name__ == "__main__":
    unittest.main()
