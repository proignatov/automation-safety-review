"""Demo "effect code": assembles the final message from pinned files.

Deliberately mirrors the shape of a real incident (see SKILL.md (e)):
the neighboring pinned module is imported NOT at module level, but
inside the assembly function. So `import message_render` by itself
says nothing about whether enough files were copied for a real
assembly -- only the build_message() call actually checks that.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def build_message(recipient_id: str, subject: str, asset_path: Path) -> dict:
    import signature_module  # a local import -- see the module docstring

    attachment_bytes = Path(asset_path).read_bytes()
    body = f"Hello, {recipient_id}.\n\n{signature_module.SIGNATURE_TEXT}"
    return {
        "to": recipient_id,
        "subject": subject,
        "body": body,
        "attachment_filename": Path(asset_path).name,
        "attachment_sha256": hashlib.sha256(attachment_bytes).hexdigest(),
    }
