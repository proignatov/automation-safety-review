"""hash_gate_lib: a minimal launch-time hash-gate library for the demo.

Adapted from this project's internal library (the production version
uses the macOS Keychain for the approver's signing key — here it is
deliberately a plain file, so the demo runs from a clean clone with no
OS-specific dependencies: only stdlib + cryptography + jcs).

Same "one door to the effect" logic: gated_launch() either yields the
frozen payload or raises GateError, and the effect inside `with` is
never physically executed on failure.
"""
from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import jcs  # RFC 8785 (JSON Canonicalization Scheme)

from . import identity

ATTACHMENTS_KEY = "_attachments"  # reserved; calling code must not set it itself


def _normalize_nfc(value: Any) -> Any:
    """Normalize strings to Unicode NFC. Numbers and array order are untouched."""
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, dict):
        return {_normalize_nfc(k): _normalize_nfc(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_nfc(v) for v in value]
    return value


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    """NFC-normalize strings, then canonicalize per RFC 8785 (JCS)."""
    return jcs.canonicalize(_normalize_nfc(payload))


def compute_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_bytes(payload)).hexdigest()


class AlreadyFrozenError(RuntimeError):
    """An approval file already exists — re-freezing is refused (fail closed)."""


class GateError(RuntimeError):
    """The gate blocked the launch. The effect was NOT invoked."""

    def __init__(self, reason: str, diff: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.diff = diff


def _hash_file_bytes(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _attachments_descriptor(attachments: tuple[Path, ...]) -> list[dict[str, str]]:
    """The gate reads the files itself and hashes the real bytes — there is
    no room here for a caller-supplied, merely claimed sha256."""
    return [
        {"filename": Path(p).name, "sha256": _hash_file_bytes(p)}
        for p in attachments
    ]


def freeze_approval(
    payload: dict[str, Any],
    note: str,
    path: Path,
    attachments: tuple[Path, ...] = (),
    *,
    key_path: Path,
) -> dict[str, Any]:
    """Signs the payload with the approver's file-based private key (key_path).

    The demo approver code passes key_path explicitly; in production a
    separate OS principal holds the key so the effect executor never
    physically reads it (SKILL.md (b)/(c)).
    """
    if ATTACHMENTS_KEY in payload:
        raise ValueError(
            f"{ATTACHMENTS_KEY!r} is a reserved key computed by the gate itself; "
            "pass files via attachments=, not as a payload field"
        )
    full_payload = {**payload, ATTACHMENTS_KEY: _attachments_descriptor(attachments)}
    message = canonical_bytes(full_payload)
    signature = identity.sign_with_file_key(message, key_path)

    record = {
        "signature": signature.hex(),
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "note": note,
        "payload_echo": full_payload,
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # "x" = O_CREAT|O_EXCL: an atomic OS-level check-and-create, not
        # check-then-act — closes the "who re-signed first" race.
        with path.open("x", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, indent=1))
    except FileExistsError as exc:
        raise AlreadyFrozenError(
            f"{path} already exists — re-freezing is refused; "
            "delete it explicitly or choose a new path"
        ) from exc
    return record


def _diff_payloads(approved: dict, current: dict) -> str:
    return "\n".join(
        difflib.unified_diff(
            json.dumps(approved, sort_keys=True, ensure_ascii=False, indent=1).splitlines(),
            json.dumps(current, sort_keys=True, ensure_ascii=False, indent=1).splitlines(),
            fromfile="approved",
            tofile="now",
            lineterm="",
        )
    )


@contextlib.contextmanager
def gated_launch(
    approval_path: Path,
    public_key_path: Path,
    attachments: tuple[Path, ...] = (),
) -> Iterator[dict[str, Any]]:
    """The single entry point to the effect. Verifies the approval record's
    signature and the real bytes of any attachments RIGHT NOW:
    - success -> yields the FROZEN payload (the effect must use only this,
      never live env vars/sources);
    - failure -> raises GateError, the code inside `with` never runs at all.
    """
    approval_path = Path(approval_path)
    if not approval_path.exists():
        raise GateError(f"no approval file found: {approval_path}")
    try:
        record = json.loads(approval_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GateError(f"approval file is corrupted: {exc}")

    full_payload = record.get("payload_echo", {})
    signature_hex = record.get("signature")
    if not signature_hex:
        raise GateError("approval record has no signature — treated as invalid")

    public_key = identity.load_public_key(public_key_path)
    message = canonical_bytes(full_payload)
    if not identity.verify(message, bytes.fromhex(signature_hex), public_key):
        raise GateError(
            "approval record signature failed verification: the record was "
            "forged or modified after signing"
        )

    live_attachments = _attachments_descriptor(attachments)
    frozen_attachments = full_payload.get(ATTACHMENTS_KEY, [])
    if live_attachments != frozen_attachments:
        raise GateError(
            "an attachment changed after approval: the real bytes on disk "
            "do not match what was hashed at freeze time",
            diff=_diff_payloads(
                {"attachments": frozen_attachments}, {"attachments": live_attachments}
            ),
        )

    yield full_payload
