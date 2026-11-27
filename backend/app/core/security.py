import hmac
import re
from pathlib import PurePosixPath

from fastapi import HTTPException, Request

SENSITIVE_PARTS = {".git", ".aws", ".ssh", ".gnupg", ".azure", ".kube", "secrets"}
SENSITIVE_NAMES = {"credentials", "credentials.json", "id_rsa", "id_ed25519", "config.json"}


def validate_file_path(value: str) -> str:
    if (
        not value
        or len(value) > 512
        or "\\" in value
        or ":" in value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or value.startswith("/")
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise ValueError("Expected a safe repository-relative POSIX file path")
    return value


def is_sensitive_path(value: str) -> bool:
    path = PurePosixPath(value.lower())
    return (
        any(part in SENSITIVE_PARTS for part in path.parts)
        or any(part.startswith(".env") for part in path.parts)
        or path.name in SENSITIVE_NAMES
        or path.suffix in {".pem", ".key", ".p12", ".pfx", ".keystore"}
        or bool(re.search(r"(?:secret|credential|password|token)[s._-]", path.name))
    )


async def require_api_key(request: Request) -> None:
    expected = request.app.state.settings.api_key.get_secret_value()
    supplied = request.headers.get("x-api-key", "")
    if expected and not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
