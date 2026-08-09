from __future__ import annotations

import base64
import json
from typing import Any, Mapping

from nacl.exceptions import CryptoError
from nacl.secret import SecretBox
from nacl.utils import random as random_bytes


class AgentPayloadEncryptionError(RuntimeError):
    pass


class AgentPayloadCodec:
    """Encrypt dispatch-only payloads while keeping audit metadata readable."""

    def __init__(self, encoded_key: str) -> None:
        try:
            key = base64.b64decode(str(encoded_key or ""), validate=True)
        except (ValueError, TypeError) as exc:
            raise AgentPayloadEncryptionError(
                "DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY must be valid base64"
            ) from exc
        if len(key) != SecretBox.KEY_SIZE:
            raise AgentPayloadEncryptionError(
                "DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY must decode to 32 bytes"
            )
        self._box = SecretBox(key)

    def encrypt(self, payload: Mapping[str, Any]) -> str:
        encoded = json.dumps(
            dict(payload), separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        nonce = random_bytes(SecretBox.NONCE_SIZE)
        return base64.b64encode(self._box.encrypt(encoded, nonce)).decode("ascii")

    def decrypt(self, value: str) -> dict[str, Any]:
        try:
            decoded = self._box.decrypt(base64.b64decode(value, validate=True))
            payload = json.loads(decoded.decode("utf-8"))
        except (ValueError, TypeError, CryptoError, json.JSONDecodeError) as exc:
            raise AgentPayloadEncryptionError("agent command payload cannot be decrypted") from exc
        if not isinstance(payload, dict):
            raise AgentPayloadEncryptionError("agent command payload must be an object")
        return payload
