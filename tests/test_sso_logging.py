from __future__ import annotations

import io
import base64
import sys
import types
import unittest
from urllib.error import HTTPError


class _HTTPException(Exception):
    def __init__(self, status_code: int, detail: object):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _install_import_stubs() -> None:
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda: None
    sys.modules["dotenv"] = dotenv

    fastapi = types.ModuleType("fastapi")
    fastapi.HTTPException = _HTTPException
    fastapi.Request = object
    fastapi.Response = object
    fastapi.status = types.SimpleNamespace(
        HTTP_401_UNAUTHORIZED=401,
        HTTP_403_FORBIDDEN=403,
        HTTP_503_SERVICE_UNAVAILABLE=503,
    )
    sys.modules["fastapi"] = fastapi


class SsoRequestLoggingTests(unittest.TestCase):
    def test_token_exchange_uses_standard_basic_auth_encoding(self) -> None:
        _install_import_stubs()
        from app.modules.auth import service as sso_auth

        requests = []

        class Response:
            def __init__(self, payload: bytes):
                self.payload = payload

            def __enter__(self) -> "Response":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def read(self) -> bytes:
                return self.payload

        def fake_urlopen(request: object, *_args: object, **_kwargs: object) -> Response:
            requests.append(request)
            if len(requests) == 1:
                return Response(b'{"access_token":"token-value"}')
            return Response(b'{"id":"user-id"}')

        original_urlopen = sso_auth.urlopen
        original_client_id = sso_auth.settings.SSO_CLIENT_ID
        original_client_secret = sso_auth.settings.SSO_CLIENT_SECRET
        sso_auth.urlopen = fake_urlopen
        sso_auth.settings.SSO_CLIENT_ID = "client"
        sso_auth.settings.SSO_CLIENT_SECRET = "secret"
        try:
            sso_auth._exchange_code_for_user_sync("code-value", "https://app.example/callback")
        finally:
            sso_auth.urlopen = original_urlopen
            sso_auth.settings.SSO_CLIENT_ID = original_client_id
            sso_auth.settings.SSO_CLIENT_SECRET = original_client_secret

        expected = base64.b64encode(b"client:secret").decode("ascii")
        self.assertEqual(requests[0].get_header("Authorization"), f"Basic {expected}")

    def test_logs_http_error_status_and_endpoint(self) -> None:
        _install_import_stubs()
        from app.modules.auth import service as sso_auth

        def raise_http_error(*_args: object, **_kwargs: object) -> object:
            raise HTTPError(
                "https://sso.example.test/oauth/token",
                400,
                "Bad Request",
                None,
                io.BytesIO(b'{"error":"invalid_grant"}'),
            )

        original_urlopen = sso_auth.urlopen
        sso_auth.urlopen = raise_http_error
        try:
            with self.assertLogs("app.modules.auth.service", level="WARNING") as logs:
                with self.assertRaises(sso_auth.HTTPException):
                    sso_auth._request_json(
                        "https://sso.example.test/oauth/token",
                        method="POST",
                        headers={"Authorization": "Basic secret"},
                        data={"code": "sensitive-code"},
                    )
        finally:
            sso_auth.urlopen = original_urlopen

        output = "\n".join(logs.output)
        self.assertIn("/oauth/token", output)
        self.assertIn("400", output)
        self.assertIn("invalid_grant", output)
        self.assertNotIn("sensitive-code", output)
        self.assertNotIn("secret", output)


if __name__ == "__main__":
    unittest.main()
