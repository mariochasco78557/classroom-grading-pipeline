"""Encrypted-at-rest storage for the OAuth token: OS keyring by default, age file for headless hosts."""

from __future__ import annotations

import os
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from .safety import assert_outside_worktree, write_private

SERVICE = "classroom-grading-pipeline"
ACCOUNT = "default"
IDENTITY_CREDENTIAL = "cgp-age-identity"


class TokenStoreError(RuntimeError):
    pass


class TokenStore(Protocol):
    kind: str

    def save(self, token_json: str) -> None: ...
    def load(self) -> str | None: ...
    def delete(self) -> None: ...


class KeyringStore:
    """Stores the token in the operating system keyring (Keychain, Secret Service, Credential Locker)."""

    kind = "keyring"

    def __init__(self, backend: Any | None = None) -> None:
        if backend is None:
            try:
                import keyring as backend_module
            except ImportError as exc:  # pragma: no cover - depends on installed extras
                raise TokenStoreError(
                    "install the keyring extra: pip install '.[keyring]'"
                ) from exc
            backend = backend_module
        self._backend = backend

    def save(self, token_json: str) -> None:
        self._backend.set_password(SERVICE, ACCOUNT, token_json)

    def load(self) -> str | None:
        value = self._backend.get_password(SERVICE, ACCOUNT)
        return None if value is None else str(value)

    def delete(self) -> None:
        try:
            self._backend.delete_password(SERVICE, ACCOUNT)
        except Exception as exc:
            if "not found" not in str(exc).lower() and type(exc).__name__ != "PasswordDeleteError":
                raise


def identity_from_credential(env: dict[str, str] | None = None) -> str:
    """Read the age identity from a systemd credential (``$CREDENTIALS_DIRECTORY``)."""
    source = os.environ if env is None else env
    directory = source.get("CREDENTIALS_DIRECTORY")
    if not directory:
        raise TokenStoreError(
            "CREDENTIALS_DIRECTORY is not set; start the service with LoadCredentialEncrypted="
        )
    return (Path(directory) / IDENTITY_CREDENTIAL).read_text(encoding="utf-8").strip()


class AgeFileStore:
    """Token encrypted with age (X25519). The identity never lives next to the ciphertext."""

    kind = "age"

    def __init__(
        self, path: Path, identity_loader: Callable[[], str] = identity_from_credential
    ) -> None:
        assert_outside_worktree(path)
        self._path = path
        self._identity_loader = identity_loader

    def _identity(self) -> Any:
        try:
            from pyrage import x25519
        except ImportError as exc:  # pragma: no cover - depends on installed extras
            raise TokenStoreError("install the age extra: pip install '.[age]'") from exc
        return x25519.Identity.from_str(self._identity_loader())

    def save(self, token_json: str) -> None:
        import pyrage

        recipient = self._identity().to_public()
        write_private(self._path, pyrage.encrypt(token_json.encode("utf-8"), [recipient]))

    def load(self) -> str | None:
        import pyrage

        if not self._path.exists():
            return None
        if stat.S_IMODE(self._path.stat().st_mode) & 0o077:
            raise TokenStoreError("token file is readable by other users; run chmod 600 on it")
        plain: bytes = pyrage.decrypt(self._path.read_bytes(), [self._identity()])
        return plain.decode("utf-8")

    def delete(self) -> None:
        self._path.unlink(missing_ok=True)


def make_store(kind: str, age_path: Path | None = None) -> TokenStore:
    if kind == "keyring":
        return KeyringStore()
    if kind == "age":
        if age_path is None:
            raise TokenStoreError("CGP_AGE_FILE is required when CGP_TOKEN_STORE=age")
        return AgeFileStore(age_path)
    raise TokenStoreError(f"unknown token store: {kind!r} (use keyring or age)")
