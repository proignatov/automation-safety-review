# Launch-time hash verification (technical note, updated)

This note describes one concrete technical pattern for the procedure's
requirement to "bind approval to what will actually happen" and to
"compare actual effects with an independently specified reference"
rather than accept the executor's own success report.

It does not replace any step of SKILL.md. A matching hash is evidence
that the object launched is byte-identical to the object approved. It
is not evidence that the approval was informed, and it is not
authorization by itself — see the warning in SKILL.md: never treat a
payload hash as permission.

## Pattern

1. At approval time, canonicalize the approved object deterministically
   (RFC 8785 JSON Canonicalization Scheme or an equivalent stable
   serialization) and sign its hash with a key the executor does not
   have access to. Do not overwrite an existing approval record for
   the same identifier (reject on conflict, not on best effort).
2. At the launch step itself — not at a preparation step earlier in
   the pipeline — the launch code verifies the signature and recomputes
   the hash of any attachments by reading their real bytes, then
   yields the approved object only on success. There is no separate,
   ignorable "check" call: a failed verification raises and the effect
   code path is never reached.
3. On mismatch, block and show a diff of what changed. On a missing or
   unsigned record, block with a clear reason. Never fall back to
   proceeding when the check cannot run.
4. Immediately before the effect, re-read the live source the approved
   object was built from (recipients, consent/eligibility flags, and
   so on) and compare it to the approved snapshot. An item that newly
   *appeared* in the live source and was not in the approved object is
   not included in this run (it waits for the next approval cycle) —
   that is treated as a non-incident. An item that was in the approved
   object but has since *disappeared* or become ineligible in the live
   source blocks the entire run; it requires a new approval cycle, not
   a silently smaller batch. The two directions carry different risk
   and should not share one policy.

## What this catches

Silent drift between the approved version and the launched version: a
parameter edited after sign-off, a stale cached copy, a config file
touched by an unrelated process, or an approved recipient who revoked
consent (or became undeliverable) between approval and launch.

## What this does not catch, demonstrated against a real pipeline

An author-run technical trial (three days, one real but low-volume
email campaign, full write-up kept privately — this page summarizes
only the generalizable findings, not the operational details) moved
this pattern from "exercised against one synthetic example" to
"exercised against one real send, including real defects found along
the way." Three predefined failure conditions were tracked
(Bypass: can the entry point be skipped; Degradation: does the live
check produce false blocks or false passes; Reviewer: does a human
reviewer catch planted errors). None was fully closed; each is listed
below with what it actually means in practice, not only as a label.

- **Bypass — found, partially closed.** An early version of this
  pattern existed in the codebase in parallel with the actual send
  path, which did not call it at all; a credential load and an SMTP
  connection happened directly inside the send function, outside any
  verified block. Wrapping the real send path closed that specific
  instance. It does **not** close the general case: any other code
  with access to the same outbound credentials (and in the trial
  environment, several other utility scripts did) can still cause the
  same effect without going through this pattern at all. "This
  pipeline uses the pattern" is not the same claim as "this is the
  only way to cause the effect," and the write-up should not blur that
  distinction.
- **Degradation — found in both directions, same root cause.** (1)
  False negative: before a live-source check existed at all, a batch
  was sent to several recipients who had already opted out in an
  unrelated earlier interaction, because the only suppression source
  checked was specific to the current batch, not the authoritative
  live record. (2) False positive: once a live-source check was
  added, it falsely flagged several approved recipients as having
  disappeared from the source, purely because the check happened to
  look up a secondary identifying field instead of the record's
  internal ID — the people were present and eligible the whole time.
  Both directions trace to the same lesson: a live-source check is
  only as good as the specific query it issues: checking an authoritative
  flag is not optional, and checking by the right key matters as much
  as checking at all.
- **Reviewer — measured, not assumed.** A human reviewer shown an
  object with three independently planted defect classes caught one
  of three unassisted. The other two were closed with separate
  automated checks that refuse to produce a signable object in the
  first place, not by asking the reviewer to be more careful. A
  **separate** instance of reviewer failure was recorded outside that
  controlled measurement: on one occasion the human approver was shown
  and signed a stale draft (an out-of-date recipient count) because
  two competing draft files existed for the same identifier and the
  tooling did not refuse that condition; this was caught by the
  approver noticing the discrepancy after signing, not before.
- **A defect introduced by this pattern itself, not caught by its own
  regression test.** Moving a configuration value into the signed,
  frozen object (so launch-time code reads only the frozen copy, not
  live environment variables) introduced a bug: the raw, unset value
  was captured instead of the same default the code applies when
  running normally, so the frozen object silently carried an empty
  value where a default should have been supplied. A regression test
  comparing old and new message output byte-for-byte did not catch it,
  because the defect was present identically on both sides of that
  comparison — a diff against a reference can only ever show
  *differences* between two states, not a flaw common to both. A
  separate dry run on the real, signed object (not a synthetic test
  object) is what caught it. The fix was adding a dry-run report that
  surfaces the exact header values of the first assembled message, so
  this class of silent wrong-value defect is visible before a human
  signs the production run, not only after.
- **A dependency on the trigger mechanism itself.** In one deployment,
  the scheduled watcher process failed to start at all because of a
  file-permission misconfiguration unrelated to this pattern — and
  from the outside, "the trigger never fired because it crashed before
  running any code" was indistinguishable from "the trigger never
  fired because there was nothing to process." Any event-driven
  mechanism needs an explicit, separate confirmation channel that the
  trigger reached the code at all; silence in the normal log is not
  sufficient evidence either way.
- **Incomplete scoping remains a judgment call.** If the canonical
  object omits a field that genuinely affects the outcome — including
  which files on disk the effect code reads, not only the fields the
  author thought to name — the check passes while a real difference
  exists. One such field (an email signature's logo image, read from a
  relative path at message-assembly time rather than passed in as an
  argument) was only found because a dry run on the real object failed
  with a file-not-found error; an isolation test that only checked
  that the code could be *imported* without error, rather than that
  the full message could be *assembled*, missed the same gap for a
  different missing file earlier in the same trial. Defining what
  belongs in the hashed object is still a judgment call for each
  workflow; this pattern does not decide it for you, and getting it
  wrong is not rare.
- **The approval key itself was not isolated from its own operator.**
  In this trial, the signing key lived in the operating-system
  keychain of the same single user account that also prepared the
  draft to be signed, with no separate access-control entry on that
  keychain item. The cryptographic mechanism is correct on its own
  terms (a valid signature still requires the key), but on a
  single-user machine without a separate OS account or a keychain ACL
  tied to a specific binary, any process running as that same user can
  read the same key the same way the legitimate approval tool does.
  This was a known, named, deliberately deferred decision, not an
  oversight discovered after the fact — and it was still open at the
  end of the trial. A pattern description that said only "the
  executor cannot sign for itself" without this caveat would overstate
  what was actually achieved.

## Status

Exercised against one real, low-volume production send (in addition
to synthetic examples) by its author. Not benchmarked, not
load-tested, and not independently audited. The single-OS-user
approval-key weakness noted in the pattern description above was
observed directly in that environment and left open by deliberate,
recorded decision, not fixed; see "What this does not catch." No
claim is made beyond the specific failure classes listed here, in
either direction — this is not evidence that other failure classes do
not exist, and it is not evidence that the ones listed above were the
only ones present.
