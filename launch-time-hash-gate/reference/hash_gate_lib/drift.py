"""drift.py: recipient-drift policy between freeze and launch.

Rule (see SKILL.md (d)):
- a new item in the live source that was not in the frozen list ->
  a WARNING in the ledger, the run proceeds with the FROZEN list (the
  new item does not take part in this run -- it waits for the next
  freeze cycle);
- an item FROM the frozen list that disappeared from the live source
  or became suppressed -> GateError, a new freeze is required (the
  entire run is blocked, not silently shrunk).

Intentionally asymmetric: appearing is "not included yet" (not an
incident), disappearing/suppression is "we would have acted on
someone the approver never saw" (needs a fresh human review).
"""
from __future__ import annotations

from dataclasses import dataclass, field

Pair = tuple[str, str | None]  # (id, person_id) -- id can be an email, account id, etc.


def _as_pair(item) -> Pair:
    if isinstance(item, dict):
        return (item["id"], item.get("person_id"))
    if isinstance(item, (tuple, list)):
        id_, person_id = item
        return (id_, person_id)
    return (item, None)  # a bare id string -- backward compatibility


def _format_pair(pair: Pair) -> str:
    id_, person_id = pair
    return id_ if person_id is None else f"{id_} ({person_id})"


class RecipientDriftError(RuntimeError):
    """A frozen recipient is no longer valid in the live source, or is now
    suppressed. Blocks the entire run -- a new freeze is required."""


@dataclass
class RecipientDrift:
    added: list[Pair] = field(default_factory=list)
    removed: list[Pair] = field(default_factory=list)
    newly_suppressed: list[Pair] = field(default_factory=list)


def check_recipient_drift(frozen_recipients, live_included, live_suppressed) -> RecipientDrift:
    frozen_set = {_as_pair(r) for r in frozen_recipients}
    included_set = {_as_pair(r) for r in live_included}
    suppressed_set = {_as_pair(r) for r in live_suppressed}

    added = sorted(included_set - frozen_set)
    newly_suppressed = sorted(frozen_set & suppressed_set)
    removed = sorted(frozen_set - included_set - suppressed_set)

    return RecipientDrift(added=added, removed=removed, newly_suppressed=newly_suppressed)


def apply_drift_policy(drift: RecipientDrift) -> list[str]:
    """A list of WARNING texts for `added`. Raises RecipientDriftError if
    there is any `removed` or `newly_suppressed` entry."""
    blocking = drift.removed + drift.newly_suppressed
    if blocking:
        reasons = []
        if drift.removed:
            reasons.append(f"disappeared from the source without suppression: {[_format_pair(p) for p in drift.removed]}")
        if drift.newly_suppressed:
            reasons.append(f"became suppressed after freeze: {[_format_pair(p) for p in drift.newly_suppressed]}")
        raise RecipientDriftError(
            "a frozen recipient is no longer valid -- a new freeze is required. " + "; ".join(reasons)
        )
    warnings = []
    if drift.added:
        warnings.append(
            f"new recipients since freeze (NOT included in this run, "
            f"waiting for the next freeze): {[_format_pair(p) for p in drift.added]}"
        )
    return warnings
