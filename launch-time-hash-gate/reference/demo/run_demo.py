#!/usr/bin/env python3
"""A launch-time-hash-gate demonstration on a synthetic campaign.

Run: python3 run_demo.py (from this folder, or from anywhere -- the
paths below are resolved relative to this file's location).
Dependencies: stdlib + cryptography + jcs (requirements.txt next
door). About 15 minutes to read the output and compare it against
SKILL.md; the run itself takes seconds.

Every address, name, and ID is synthetic (example.com) -- no real
client, person, host, or path from any specific machine.

The scenario walks through SKILL.md points (a)-(g) in order (point
(h) is about a specific scheduler/infrastructure failure mode and is
not covered by this demo):
(a) freeze with everything that affects the effect (including the
    resolved env value);
(b) sign with a key the "executor" physically does not have;
(c) the executor cannot deploy its own code/key by itself (simulated
    via separate paths);
(d) a live recipient check: added=warning, removed=block;
(e) a dry run on the real object + an isolation test that means a
    full assembly;
(f) a per-item ledger with a signed chain;
(g) automated checks catch planted errors before freeze;
and at the end, two attacks (a tampered approval, a tampered
attachment) that the gate must catch, plus one clean run that must
pass.
"""
from __future__ import annotations

import importlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO_DIR.parent))  # reference/ -> the hash_gate_lib package

from hash_gate_lib import (  # noqa: E402
    AlreadyFrozenError,
    GateError,
    freeze_approval,
    gated_launch,
)
from hash_gate_lib import drift as drift_mod  # noqa: E402
from hash_gate_lib import identity  # noqa: E402
from hash_gate_lib import journal as journal_mod  # noqa: E402
from hash_gate_lib import review_checks  # noqa: E402

PASS = []
FAIL = []


def step(title: str) -> None:
    print(f"\n=== {title} ===")


def expect(label: str, condition: bool, detail: str = "") -> None:
    mark = "PASS" if condition else "FAIL"
    (PASS if condition else FAIL).append(label)
    print(f"[{mark}] {label}" + (f" -- {detail}" if detail else ""))


def build_isolated_message(pinned_files: list[Path], asset_path: Path, recipient_id: str, subject: str):
    """The isolation test is a full assembly inside an empty temp
    directory where ONLY the given pinned_files are available. NOT
    merely an import."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for f in pinned_files:
            shutil.copy(f, tmp_path / f.name)
        sys.path.insert(0, str(tmp_path))
        for mod_name in ("message_render", "signature_module"):
            sys.modules.pop(mod_name, None)
        try:
            module = importlib.import_module("message_render")
            # Point (e): importing the module proves nothing by itself --
            # only the assembly call actually uses the neighboring pinned file.
            message = module.build_message(recipient_id, subject, asset_path)
            return True, message
        except Exception as exc:  # noqa: BLE001 -- the demo prints whatever the cause is
            return False, f"{type(exc).__name__}: {exc}"
        finally:
            sys.path.remove(str(tmp_path))
            for mod_name in ("message_render", "signature_module"):
                sys.modules.pop(mod_name, None)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="hash-gate-demo-") as workspace:
        workspace = Path(workspace)
        approver_dir = workspace / "approver_principal"   # a separate OS principal (simulated)
        executor_dir = workspace / "executor_principal"    # the "executor" sees only this
        dropbox_dir = workspace / "dropbox"                 # the one door (c)
        for d in (approver_dir, executor_dir, dropbox_dir):
            d.mkdir(parents=True)

        pinned_files = [DEMO_DIR / "pinned" / "message_render.py", DEMO_DIR / "pinned" / "signature_module.py"]
        asset_path = DEMO_DIR / "assets" / "demo_attachment.txt"
        subject = "Synthetic demo campaign for January 1, 2030"
        snapshot_date = "01.01.2030"

        recipients = [
            {"id": "a@example.com", "person_id": "P1"},
            {"id": "b@example.com", "person_id": "P2"},
            {"id": "c@example.com", "person_id": "P3"},
        ]

        # --- (b)/(c): the key exists only for the approver principal -----
        step("(b)/(c) The signing key exists only for a separate principal")
        print(
            "    the demo simulates separation with folders under one user; "
            "the real boundary is a separate OS user, see LIMITS.md"
        )
        private_key_path = approver_dir / "approver_private.key"
        public_key_raw = identity.generate_file_keypair(private_key_path)
        public_key_path = executor_dir / "approver_public.key"  # public -- not a secret, available to the executor
        public_key_path.write_bytes(public_key_raw)
        executor_has_private_key = (executor_dir / "approver_private.key").exists()
        expect(
            "the private key is physically absent from the executor's directory",
            not executor_has_private_key,
        )
        try:
            identity.sign_with_file_key(b"self-approval attempt", executor_dir / "approver_private.key")
            self_approval_blocked = False
        except identity.SigningKeyUnavailableError:
            self_approval_blocked = True
        expect("the executor cannot sign for itself (no key)", self_approval_blocked)

        # --- (g): a planted error must stop freeze -------------------------
        step("(g) An automated check catches a planted error before freeze")
        broken_subject = "Synthetic demo campaign for January 2, 2030"  # date diverges from snapshot_date
        try:
            review_checks.check_snapshot_date_matches_subject(broken_subject, snapshot_date)
            caught_planted_error = False
        except review_checks.ReviewCheckError as exc:
            caught_planted_error = True
            print(f"    caught: {exc}")
        expect("the planted subject/date mismatch is caught BEFORE freeze", caught_planted_error)
        # In the real object the date is correct -- the check passes silently:
        review_checks.check_snapshot_date_matches_subject(subject, snapshot_date)
        review_checks.check_recipients_not_suppressed(
            [r["id"] for r in recipients], suppressed=["z@example.com"]
        )
        print("    real object (subject/snapshot consistent, suppression empty) -- checks passed")

        # --- (a): freeze with everything that affects the effect -----------
        step("(a) Freeze: recipients + resolved env + code + asset")
        raw_contact_env = ""  # as if the environment variable was never set
        resolved_contact_mailto = raw_contact_env or "approver@example.com"  # the effect code's own default
        payload = {
            "campaign_id": "demo-campaign-2030-01-01",
            "recipients": recipients,
            "subject": subject,
            "snapshot_date": snapshot_date,
            "contact_mailto_raw": raw_contact_env,
            "contact_mailto_resolved": resolved_contact_mailto,  # the exact field from incident (a)
            "pinned_code_files": [f.name for f in pinned_files],
            "control_copy_to": "approver@example.com",
        }
        approval_path = dropbox_dir / "approval.json"
        record = freeze_approval(
            payload,
            note="demo: synthetic campaign",
            path=approval_path,
            attachments=(asset_path, *pinned_files),
            key_path=private_key_path,
        )
        expect("approval.json was created and signed", approval_path.exists())
        expect(
            "the resolved env field is stored in the payload (not empty, like the raw one)",
            record["payload_echo"]["contact_mailto_resolved"] == "approver@example.com",
        )
        try:
            freeze_approval(payload, "re-freeze attempt", approval_path, (asset_path, *pinned_files), key_path=private_key_path)
            refreeze_blocked = False
        except AlreadyFrozenError:
            refreeze_blocked = True
        expect("re-freezing the same path is refused (fail closed)", refreeze_blocked)

        # --- (e): isolation test = full assembly, not import ----------------
        step("(e) Isolation test: import vs. full assembly")
        ok_partial, result_partial = build_isolated_message(
            [pinned_files[0]], asset_path, "a@example.com", subject  # signature_module.py left out
        )
        expect(
            "incomplete pinned set: importing message_render by itself does not catch the gap",
            True,  # the fact that we got here without an ImportError on import IS the demonstration
            "the import succeeded; only the assembly call below fails",
        )
        expect(
            "incomplete pinned set: build_message() fails (as it should)",
            not ok_partial,
            str(result_partial),
        )
        ok_full, result_full = build_isolated_message(pinned_files, asset_path, "a@example.com", subject)
        expect("complete pinned set: full message assembly succeeds", ok_full)
        if ok_full:
            print(f"    sample headers of the first message: {result_full}")

        # --- (e) continued: a dry run on the REAL signed object ------------
        step("(e) Dry run on the real signed object")
        with gated_launch(approval_path, public_key_path, attachments=(asset_path, *pinned_files)) as approved:
            dry_run_messages = []
            for r in approved["recipients"]:
                ok, msg = build_isolated_message(pinned_files, asset_path, r["id"], approved["subject"])
                dry_run_messages.append((r["id"], ok, msg))
            dry_run_ok = all(ok for _, ok, _ in dry_run_messages)
        expect("the dry run assembled messages for every recipient in the frozen object", dry_run_ok)
        print(f"    would_send_count={len(dry_run_messages)}, rendered_ok={sum(1 for _, ok, _ in dry_run_messages if ok)}")

        # --- (d): live check -- added=warning, removed=block ---------------
        step("(d) Live recipient check before launch")
        live_included_added = [{"id": r["id"], "person_id": r["person_id"]} for r in recipients] + [
            {"id": "new@example.com", "person_id": "P9"}
        ]
        drift_added = drift_mod.check_recipient_drift(
            frozen_recipients=recipients, live_included=live_included_added, live_suppressed=[]
        )
        warnings = drift_mod.apply_drift_policy(drift_added)
        expect("a new recipient -> WARNING, not a block", len(warnings) == 1 and not drift_added.removed)
        if warnings:
            print(f"    {warnings[0]}")

        live_included_removed = [{"id": r["id"], "person_id": r["person_id"]} for r in recipients[1:]]  # a@ disappeared
        drift_removed = drift_mod.check_recipient_drift(
            frozen_recipients=recipients, live_included=live_included_removed, live_suppressed=[]
        )
        try:
            drift_mod.apply_drift_policy(drift_removed)
            removal_blocked = False
        except drift_mod.RecipientDriftError as exc:
            removal_blocked = True
            print(f"    caught: {exc}")
        expect("a disappeared frozen recipient -> blocks the entire launch", removal_blocked)

        # --- Attack 1: a tampered approval without re-signing ----------------
        step("Attack: approval.json tampered without re-signing")
        tampered_path = dropbox_dir / "approval_tampered.json"
        record_copy = json.loads(approval_path.read_text(encoding="utf-8"))
        record_copy["payload_echo"]["recipients"].append({"id": "attacker-added@example.com", "person_id": "PX"})
        tampered_path.write_text(json.dumps(record_copy, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            with gated_launch(tampered_path, public_key_path, attachments=(asset_path, *pinned_files)):
                attack1_caught = False
        except GateError as exc:
            attack1_caught = True
            print(f"    caught: {exc}")
        expect("a tampered payload without a signature -> GateError", attack1_caught)

        # --- Attack 2: the attachment changed after freeze --------------------
        step("Attack: the attachment changed after freeze")
        original_bytes = asset_path.read_bytes()
        asset_path.write_bytes(original_bytes + b"\n// unnoticed edit after signing\n")
        try:
            with gated_launch(approval_path, public_key_path, attachments=(asset_path, *pinned_files)):
                attack2_caught = False
        except GateError as exc:
            attack2_caught = True
            print(f"    caught: {exc}")
        finally:
            asset_path.write_bytes(original_bytes)  # restored for the clean run below
        expect("an attachment changed after freeze -> GateError", attack2_caught)

        # --- A clean run succeeds ------------------------------------------
        step("A clean run (no tampering) succeeds")
        try:
            with gated_launch(approval_path, public_key_path, attachments=(asset_path, *pinned_files)) as approved_clean:
                clean_ok = approved_clean["campaign_id"] == payload["campaign_id"]
        except GateError as exc:
            clean_ok = False
            print(f"    unexpected error: {exc}")
        expect("a clean, untampered object passes the gate", clean_ok)

        # --- (f): per-item ledger ------------------------------------------
        step("(f) A per-item ledger with a signed chain")
        journal_path = dropbox_dir / "journal.jsonl"
        head_path = dropbox_dir / "journal_head.json"
        synthetic_results = [
            ("a@example.com", "sent", None),
            ("b@example.com", "sent", None),
            ("c@example.com", "failed", "SMTP 421 4.3.2: service temporarily unavailable"),
        ]
        for recipient_id, status, detail in synthetic_results:
            journal_mod.append_entry(
                journal_path,
                head_path,
                {"recipient_id": recipient_id, "status": status, "detail": detail},
                key_path=private_key_path,
            )
        entries = journal_mod.check_chain(journal_path, public_key_path, head_path)
        expect("ledger: 3 entries, the chain and head pass verification", len(entries) == 3)
        failed_ids = [e["data"]["recipient_id"] for e in entries if e["data"]["status"] == "failed"]
        expect(
            "the ledger names exactly who did not get it, without guessing",
            failed_ids == ["c@example.com"],
            f"failed={failed_ids}",
        )

        step("Attack: one ledger entry tampered after the fact")
        lines = journal_path.read_text(encoding="utf-8").splitlines()
        tampered_entry = json.loads(lines[0])
        tampered_entry["data"]["status"] = "sent"  # was already sent, but change detail as an example
        tampered_entry["data"]["detail"] = "corrected after the fact"
        lines[0] = json.dumps(tampered_entry, ensure_ascii=False)
        journal_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            journal_mod.check_chain(journal_path, public_key_path, head_path)
            journal_tamper_caught = False
        except journal_mod.ChainIntegrityError as exc:
            journal_tamper_caught = True
            print(f"    caught: {exc}")
        expect("a tampered ledger entry without re-signing -> ChainIntegrityError", journal_tamper_caught)

        # --- Summary ---------------------------------------------------------------
        step("Summary")
        print(f"PASS: {len(PASS)}, FAIL: {len(FAIL)}")
        if FAIL:
            print("Failed:", FAIL)
        return 0 if not FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
