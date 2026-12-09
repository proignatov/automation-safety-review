"""review_checks.py: programmatic checks on the object BEFORE it is shown for signing.

See SKILL.md (g): these close what a human review measurably missed --
specific, named defect classes, not "object quality" in general. Each
function raises ReviewCheckError when it finds a problem -- a refusal
to assemble the object for signing, not a warning.

Honesty note: a result of "N of N checks pass" says something only
about those N named classes. It says nothing about defect classes
outside that list -- neither that they are covered, nor that they do
not exist.
"""
from __future__ import annotations

import re
from datetime import date


class ReviewCheckError(Exception):
    """The object failed a programmatic check -- refusing to assemble it
    for signing. check is a machine-readable category name; reason is
    for a human reader; details is what exactly is wrong (for the
    ledger/report)."""

    def __init__(self, check: str, reason: str, details: dict | None = None):
        self.check = check
        self.reason = reason
        self.details = details or {}
        super().__init__(f"{check}: {reason}")


def check_recipients_not_suppressed(recipients, suppressed) -> None:
    """recipients, suppressed -- iterables of ids. A non-empty
    intersection -> refusal. A second, independent barrier on top of
    excluding suppressed entries from the audience at earlier steps of
    building the object."""
    overlap = sorted(set(recipients) & set(suppressed))
    if overlap:
        raise ReviewCheckError(
            "suppression",
            f"{len(overlap)} recipients from the suppression list are in the object being signed",
            {"ids": overlap},
        )


def check_value_consistency(items, *, key_field: str, value_field: str) -> None:
    """items -- an iterable of dicts with a key_field (an item
    identifier) and a value_field (a value, e.g. a quantity/amount).
    The same key_field with different value_field entries inside ONE
    object is an internal contradiction (someone fixed one
    representation and not the other)."""
    by_key: dict[str, set] = {}
    for item in items:
        by_key.setdefault(item[key_field], set()).add(item[value_field])
    conflicts = {k: sorted(v) for k, v in by_key.items() if len(v) > 1}
    if conflicts:
        raise ReviewCheckError(
            "value_consistency",
            f"conflicting {value_field!r} for one item inside a single object",
            conflicts,
        )


def check_values_match_source(items, source: dict, *, key_field: str, value_field: str) -> None:
    """source -- {key: value} taken from the original data. Every item
    whose key_field exists in source must match it on value_field. A
    key_field that is not in source at all is a separate kind of
    error: not 'a value mismatch,' but 'this item does not exist in
    the source.'"""
    mismatches: dict[str, dict] = {}
    unknown_keys: list[str] = []
    for item in items:
        key = item[key_field]
        if key not in source:
            if key not in unknown_keys:
                unknown_keys.append(key)
            continue
        if source[key] != item[value_field]:
            mismatches[key] = {"object": item[value_field], "source": source[key]}
    if mismatches or unknown_keys:
        raise ReviewCheckError(
            "value_vs_source",
            "a value, or the item itself, does not match the source",
            {"mismatches": mismatches, "unknown_keys": unknown_keys},
        )


_MONTHS = {
    "January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
    "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12,
}
_SUBJECT_DATE_RE = re.compile(r"(" + "|".join(_MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})")


def _parse_subject_date(subject: str) -> date | None:
    match = _SUBJECT_DATE_RE.search(subject)
    if not match:
        return None
    month_name, day, year = match.groups()
    return date(int(year), _MONTHS[month_name], int(day))


def check_snapshot_date_matches_subject(subject: str, snapshot_date: str) -> None:
    """subject -- a header line ("... for December 10, 2026"); snapshot_date
    -- the data snapshot's date as DD.MM.YYYY. If no date is found in
    the subject, the function does not fail -- it simply cannot
    confirm a match."""
    subject_date = _parse_subject_date(subject)
    if subject_date is None:
        return
    day, month, year = snapshot_date.split(".")
    parsed_snapshot = date(int(year), int(month), int(day))
    if subject_date != parsed_snapshot:
        raise ReviewCheckError(
            "snapshot_date_mismatch",
            "the date in the subject line does not match the data snapshot date",
            {"subject_date": subject_date.isoformat(), "snapshot_date": parsed_snapshot.isoformat()},
        )
