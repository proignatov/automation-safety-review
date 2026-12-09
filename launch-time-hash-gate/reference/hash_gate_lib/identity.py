"""identity.py (demo version): Ed25519, file-based key, no Keychain/keyring.

The approver's identity = possession of a private key (a file), not a
text field. In production, a separate OS principal holds this key
(SKILL.md (b)/(c)); here it is just a file in a separate demo folder
that run_demo.py deliberately does not copy into the "executor's
working directory," showing the same path separation at the
filesystem level.
"""
from __future__ import annotations

from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PrivateFormat,
    PublicFormat,
    NoEncryption,
)


class SigningKeyUnavailableError(RuntimeError):
    """No private-key file found — the expected error for code that has
    no access to the approver's key."""


def generate_file_keypair(key_path: Path, *, overwrite: bool = False) -> bytes:
    """An Ed25519 key pair; the private key is raw bytes in a plain file.

    Returns the public key's raw bytes (32 bytes, not a secret). File
    permissions (0600) are the calling code's responsibility, not this
    module's (in production: a deploy script/sudo, see SKILL.md (c)).
    """
    key_path = Path(key_path)
    if not overwrite and key_path.exists():
        raise SigningKeyUnavailableError(
            f"key file already exists: {key_path}; pass overwrite=True to replace it"
        )
    private_key = Ed25519PrivateKey.generate()
    raw_private = private_key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(raw_private)
    public_key = private_key.public_key()
    return public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def _load_file_private_key(key_path: Path) -> Ed25519PrivateKey:
    key_path = Path(key_path)
    if not key_path.exists():
        raise SigningKeyUnavailableError(f"no private-key file found: {key_path}")
    raw = key_path.read_bytes()
    return Ed25519PrivateKey.from_private_bytes(raw)


def sign_with_file_key(message: bytes, key_path: Path) -> bytes:
    """Signs message with the private key read from a file. Raises
    SigningKeyUnavailableError if the file is absent — this is exactly
    the mechanism behind 'the executor cannot approve itself' (as long
    as the key is physically unreachable by the executor, see
    SKILL.md (b))."""
    private_key = _load_file_private_key(key_path)
    return private_key.sign(message)


def load_public_key(path: Path) -> Ed25519PublicKey:
    raw = Path(path).read_bytes()
    return Ed25519PublicKey.from_public_bytes(raw)


def verify(message: bytes, signature: bytes, public_key: Ed25519PublicKey) -> bool:
    try:
        public_key.verify(signature, message)
        return True
    except InvalidSignature:
        return False
