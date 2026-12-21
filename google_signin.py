import base64
import hashlib
import hmac
import json
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request as URLRequest, urlopen

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token


AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
CALLBACK_TIMEOUT_SECONDS = 300


class GoogleSignInError(Exception):
    """A safe, user-facing Google sign-in error."""


def create_pkce_pair():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorization_url(client_id, redirect_uri, state, challenge, nonce):
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{AUTHORIZATION_ENDPOINT}?{query}"


class _CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path != "/":
            self.send_error(404)
            return

        query = parse_qs(urlsplit(self.path).query)
        received_state = query.get("state", [""])[0]
        if not hmac.compare_digest(received_state, self.server.expected_state):
            self._respond(400, "Sign-in state did not match. Return to the app and try again.")
            return

        error = query.get("error", [""])[0]
        if error:
            self.server.oauth_error = error
            self.server.callback_complete = True
            self._respond(400, "Google sign-in was not completed. You can close this tab.")
            return

        code = query.get("code", [""])[0]
        if not code:
            self._respond(400, "Google did not return an authorization code.")
            return

        self.server.authorization_code = code
        self.server.callback_complete = True
        self._respond(200, "Google sign-in is complete. You can return to the calculator.")

    def _respond(self, status, message):
        body = (
            "<!doctype html><html><head><meta charset=\"utf-8\">"
            "<title>Calculator sign-in</title></head><body>"
            f"<p>{message}</p></body></html>"
        ).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        return


class _OAuthCallbackServer(HTTPServer):
    def __init__(self, server_address, expected_state):
        super().__init__(server_address, _CallbackHandler)
        self.expected_state = expected_state
        self.authorization_code = None
        self.oauth_error = None
        self.callback_complete = False


def _exchange_code(code, client_id, redirect_uri, verifier, expected_nonce):
    body = urlencode(
        {
            "code": code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        }
    ).encode("ascii")
    request = URLRequest(
        TOKEN_ENDPOINT,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.loads(response.read(256 * 1024).decode("utf-8"))
    except HTTPError as error:
        raise GoogleSignInError(
            f"Google token exchange failed with HTTP {error.code}."
        ) from error
    except (
        TimeoutError,
        URLError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as error:
        raise GoogleSignInError("Could not complete Google sign-in.") from error

    token = payload.get("id_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token:
        raise GoogleSignInError("Google did not return a valid identity token.")
    try:
        claims = id_token.verify_oauth2_token(
            token,
            Request(),
            audience=client_id,
        )
    except (ValueError, GoogleAuthError) as error:
        raise GoogleSignInError("Google identity token could not be verified.") from error

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(
        token_nonce,
        expected_nonce,
    ):
        raise GoogleSignInError("Google identity token did not match this sign-in request.")
    if claims.get("email_verified") is not True:
        raise GoogleSignInError("Google account email is not verified.")
    subject = claims.get("sub")
    email = claims.get("email")
    name = claims.get("name", "")
    if not isinstance(subject, str) or not isinstance(email, str):
        raise GoogleSignInError("Google returned an incomplete account profile.")
    if not isinstance(name, str):
        name = ""
    return {"sub": subject, "email": email, "name": name}


def sign_in_with_google(client_id, open_browser=webbrowser.open):
    if not isinstance(client_id, str) or not client_id.strip():
        raise ValueError("Configure a Google OAuth Desktop client ID first.")
    client_id = client_id.strip()
    verifier, challenge = create_pkce_pair()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)

    try:
        server = _OAuthCallbackServer(("127.0.0.1", 0), state)
    except OSError as error:
        raise GoogleSignInError("Could not start the local Google sign-in callback.") from error

    with server:
        server.timeout = 1
        redirect_uri = f"http://127.0.0.1:{server.server_port}/"
        authorization_url = build_authorization_url(
            client_id,
            redirect_uri,
            state,
            challenge,
            nonce,
        )
        try:
            opened = open_browser(authorization_url, new=1, autoraise=True)
        except webbrowser.Error as error:
            raise GoogleSignInError("Could not open a browser for Google sign-in.") from error
        if not opened:
            raise GoogleSignInError("Could not open a browser for Google sign-in.")

        deadline = time.monotonic() + CALLBACK_TIMEOUT_SECONDS
        while not server.callback_complete and time.monotonic() < deadline:
            server.handle_request()

        if not server.callback_complete:
            raise GoogleSignInError("Google sign-in timed out. Please try again.")
        if server.oauth_error:
            raise GoogleSignInError("Google sign-in was cancelled or denied.")
        if not server.authorization_code:
            raise GoogleSignInError("Google did not return an authorization code.")

        return _exchange_code(
            server.authorization_code,
            client_id,
            redirect_uri,
            verifier,
            nonce,
        )
