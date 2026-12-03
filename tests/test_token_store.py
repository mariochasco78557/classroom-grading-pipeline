from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest
from pyrage import x25519

from classroom_grading.safety import WorktreeError
from classroom_grading.token_store import (
    AgeFileStore,
    KeyringStore,
    TokenStoreError,
    identity_from_credential,
    make_store,
)

TOKEN = '{"refresh_token": "1//0-not-a-real-token", "scopes": []}'


class FakeKeyring:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def set_password(self, service: str, account: str, value: str) -> None:
        self.data[(service, account)] = value

    def get_password(self, service: str, account: str) -> str | None:
        return self.data.get((service, account))

    def delete_password(self, service: str, account: str) -> None:
        if (service, account) not in self.data:
            raise RuntimeError("Item not found")
        del self.data[(service, account)]


def test_keyring_round_trip_and_delete() -> None:
    backend = FakeKeyring()
    store = KeyringStore(backend)
    assert store.load() is None
    store.save(TOKEN)
    assert store.load() == TOKEN
    store.delete()
    assert store.load() is None
    store.delete()  # deleting twice is fine


def test_keyring_delete_propagates_unexpected_errors() -> None:
    class Broken(FakeKeyring):
        def delete_password(self, service: str, account: str) -> None:
            raise RuntimeError("backend exploded")

    with pytest.raises(RuntimeError, match="exploded"):
        KeyringStore(Broken()).delete()


@pytest.fixture
def identity() -> str:
    return str(x25519.Identity.generate())


def test_age_round_trip_with_private_permissions(tmp_path: Path, identity: str) -> None:
    path = tmp_path / "state" / "token.age"
    store = AgeFileStore(path, lambda: identity)
    assert store.load() is None
    store.save(TOKEN)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert store.load() == TOKEN
    raw = path.read_bytes()
    assert b"refresh_token" not in raw and b"1//0" not in raw
    store.delete()
    assert not path.exists()


def test_age_refuses_a_file_readable_by_others(tmp_path: Path, identity: str) -> None:
    path = tmp_path / "token.age"
    store = AgeFileStore(path, lambda: identity)
    store.save(TOKEN)
    os.chmod(path, 0o644)
    with pytest.raises(TokenStoreError, match="chmod 600"):
        store.load()


def test_age_cannot_be_decrypted_with_another_identity(tmp_path: Path, identity: str) -> None:
    path = tmp_path / "token.age"
    AgeFileStore(path, lambda: identity).save(TOKEN)
    other = str(x25519.Identity.generate())
    with pytest.raises(Exception):  # noqa: B017, PT011 - pyrage raises its own DecryptError
        AgeFileStore(path, lambda: other).load()


def test_age_store_refuses_paths_inside_a_git_worktree(tmp_path: Path, identity: str) -> None:
    (tmp_path / ".git").mkdir()
    with pytest.raises(WorktreeError):
        AgeFileStore(tmp_path / "sub" / "token.age", lambda: identity)


def test_identity_comes_from_the_systemd_credentials_directory(
    tmp_path: Path, identity: str
) -> None:
    (tmp_path / "cgp-age-identity").write_text(identity + "\n", encoding="utf-8")
    assert identity_from_credential({"CREDENTIALS_DIRECTORY": str(tmp_path)}) == identity
    with pytest.raises(TokenStoreError):
        identity_from_credential({})


def test_make_store_validates_its_arguments(tmp_path: Path) -> None:
    with pytest.raises(TokenStoreError):
        make_store("plaintext-file")
    with pytest.raises(TokenStoreError):
        make_store("age", None)
    assert make_store("age", tmp_path / "t.age").kind == "age"
