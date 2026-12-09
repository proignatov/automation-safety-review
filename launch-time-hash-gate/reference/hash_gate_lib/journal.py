"""journal.py: an append-only, per-item ledger for the launch-time receiver.

See SKILL.md (f): each entry is one unit of effect (one recipient/one
transaction), with an outcome and, on failure, an error class and the
underlying system's literal response. A hash chain plus a signature on
each entry and on a separate "head" file protect against a silent
third-party tamper/truncation without the ledger's key (see the
warning below about what this does NOT protect against).

WHAT THIS DOES NOT PROTECT AGAINST: if the ledger's key is available
to the same process that runs the effect (rather than to a separate
principal controlled only by the approver), the holder of that key can
recompute the entire chain and head from scratch -- check_chain()
cannot tell that apart from an honest chain. A real integrity
guarantee for the ledger needs the same boundary as SKILL.md (b)/(c):
the ledger's key is physically unreachable by the effect executor.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import canonical_bytes, identity

GENESIS_PREV_HASH = "0" * 64


class JournalError(RuntimeError):
    """Base ledger error."""


class ChainIntegrityError(JournalError):
    """The ledger chain failed verification (tamper, broken link, truncation)."""


def _entry_hash(entry_core: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_bytes(entry_core)).hexdigest()


def _read_entries(journal_path: Path) -> list[dict[str, Any]]:
    journal_path = Path(journal_path)
    if not journal_path.exists():
        return []
    entries = []
    for line in journal_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries


def append_entry(
    journal_path: Path,
    head_path: Path,
    data: dict[str, Any],
    *,
    key_path: Path,
) -> dict[str, Any]:
    """Appends one signed entry (for example, one recipient and the
    outcome of sending to them) to the end of the ledger and updates
    the signed head file."""
    journal_path = Path(journal_path)
    head_path = Path(head_path)
    existing = _read_entries(journal_path)

    seq = len(existing)
    prev_hash = existing[-1]["entry_hash"] if existing else GENESIS_PREV_HASH

    entry_core = {
        "seq": seq,
        "prev_hash": prev_hash,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    entry_hash = _entry_hash(entry_core)
    signature = identity.sign_with_file_key(canonical_bytes(entry_core), key_path)
    full_entry = {**entry_core, "entry_hash": entry_hash, "signature": signature.hex()}

    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with journal_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(full_entry, ensure_ascii=False) + "\n")

    head_record = {"seq": seq, "entry_hash": entry_hash}
    head_signature = identity.sign_with_file_key(canonical_bytes(head_record), key_path)
    full_head = {**head_record, "signature": head_signature.hex()}
    head_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_head_path = head_path.with_suffix(head_path.suffix + ".tmp")
    tmp_head_path.write_text(json.dumps(full_head, ensure_ascii=False), encoding="utf-8")
    tmp_head_path.replace(head_path)  # atomic replace, not an append

    return full_entry


def check_chain(
    journal_path: Path,
    public_key_path: Path,
    head_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Verifies the seq sequence, the prev_hash->entry_hash linkage, every
    entry's signature, and (if head_path is given) that the ledger is
    not truncated relative to the signed head. Raises
    ChainIntegrityError on the first mismatch found."""
    public_key = identity.load_public_key(public_key_path)
    entries = _read_entries(journal_path)

    expected_prev_hash = GENESIS_PREV_HASH
    for i, entry in enumerate(entries):
        if entry.get("seq") != i:
            raise ChainIntegrityError(f"entry {i}: expected seq={i}, entry has seq={entry.get('seq')!r}")
        if entry.get("prev_hash") != expected_prev_hash:
            raise ChainIntegrityError(
                f"entry {i}: prev_hash does not match the previous entry_hash -- the chain is broken"
            )

        entry_core = {
            "seq": entry["seq"],
            "prev_hash": entry["prev_hash"],
            "timestamp": entry["timestamp"],
            "data": entry["data"],
        }
        recomputed_hash = _entry_hash(entry_core)
        if recomputed_hash != entry.get("entry_hash"):
            raise ChainIntegrityError(f"entry {i}: entry_hash does not match the recomputed value -- data was changed")

        signature_hex = entry.get("signature")
        if not signature_hex:
            raise ChainIntegrityError(f"entry {i}: no signature")
        if not identity.verify(canonical_bytes(entry_core), bytes.fromhex(signature_hex), public_key):
            raise ChainIntegrityError(f"entry {i}: signature failed verification")

        expected_prev_hash = recomputed_hash

    if head_path is not None:
        head_path = Path(head_path)
        if not head_path.exists():
            raise ChainIntegrityError(f"no head file found: {head_path}")
        head_record = json.loads(head_path.read_text(encoding="utf-8"))
        head_signature_hex = head_record.get("signature")
        head_core = {"seq": head_record.get("seq"), "entry_hash": head_record.get("entry_hash")}
        if not head_signature_hex or not identity.verify(
            canonical_bytes(head_core), bytes.fromhex(head_signature_hex), public_key
        ):
            raise ChainIntegrityError("head file: signature failed verification")

        last_entry = entries[-1] if entries else None
        last_seq = last_entry["seq"] if last_entry else None
        last_hash = last_entry["entry_hash"] if last_entry else None
        if head_core["seq"] != last_seq or head_core["entry_hash"] != last_hash:
            raise ChainIntegrityError(
                "the ledger does not match the signed head file -- the tail was truncated or swapped"
            )

    return entries
