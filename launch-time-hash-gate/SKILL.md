---
name: launch-time-hash-gate
description: Use when wiring an approve-then-launch gate for any irreversible effect.
---

# launch-time-hash-gate

A procedure for an agent that designs or wires a "signed approval →
launch-time check → effect" gate for any irreversible action (a mass
mailing, a payment, a deployment, a bulk data change). This is not
code — a working library and demo live in `reference/`
(`hash_gate_lib`, plus `reference/demo/`). This file lists eight
points that cannot be skipped. Each point includes the shape of a
real incident from a three-day engineering project (one low-volume
email-campaign automation; identifying details — company name, real
addresses, internal IDs, hostnames, file paths — are deliberately
removed here). The full narrative, with more operational detail, is
in [`../references/launch-time-hash-gate.md`](../references/launch-time-hash-gate.md).

Read `LIMITS.md` before telling anyone this gate "cannot be bypassed."

## (a) Freeze — what belongs in the signed object

Rule: the object being signed must contain **everything that affects
the actual effect**, not only what looks like "data." Recipients (or
their source at freeze time), the environment variables the effect
code reads, the rendering/assembly code itself, and any assets
(images, templates, attachments) are all part of the object — otherwise
the signature certifies something other than what will actually run.

Separate two different needs for fields that come from the
environment:
- a **raw copy** of the value as given, for traceability;
- the **resolved value** the effect code actually uses once its own
  default logic runs ("if unset, use this instead").

If freeze captures only the raw value while the effect uses the
resolved one, the mismatch stays hidden until the default behaves
differently than expected.

**Incident.** A campaign froze an unsubscribe-header address field as
the raw environment variable value. The variable was intentionally
left unset (the design was to fall back to a default) — so an empty
string was written into the signed object. The effect code checked
"is the key present," not "is the value empty": the key was present,
empty, and the default never applied. Part of a real, already-sent
batch went out with a broken unsubscribe header, even though the
default logic itself was correct and resolved fine when called
directly. It was found only while investigating an unrelated issue,
after real recipients had already received it. Fix: a separate field
for the resolved value, which the effect must read from directly
rather than guess via `dict.get(key, default)` — that call does not
fall back when the key is present with an empty string.

## (b) Sign with a key the executor does not have

Freeze (building the object) and signing (approving it) are different
roles. The code that drafts the object (reads the source, assembles
recipients, diffs against the previous version) must not be able to
sign it itself. The signing key must be physically absent from the
executor's environment: not an env var, not a file the executor can
read, not an unrestricted keychain item any process under the same OS
user can open.

Test: strip everything from the executor except its code and run
permissions — if it can still produce a valid signature, the boundary
is not closed.

**Incident.** In this project, the approver's signing key lived in a
keychain item under a separate service/account name, accessed through
a library that raises a distinct "key unavailable" error when absent.
That only works if the executor and the approver are different OS
accounts (see (c)) or there is an access-control entry on the item
itself; on a single-user machine without that ACL, this is a property
of the code, not a fact of privilege separation — see `LIMITS.md`,
this is exactly the part left open.

## (c) One door to the effect — a separate OS principal

The effect (sending mail, paying, writing to production) should run
as a process under an OS user/role separate from whoever prepares and
signs the object. Deploying the executor's code requires a privileged
operation (root/sudo) the executor cannot perform itself; the
executor's own file permissions must not let the running process edit
itself.

Practical test: anyone with executor-level access (not root/approver)
cannot replace the executor's code on disk, cannot read the signing
key, and cannot run the effect without going through a directory
watched by a separate, less-privileged process (a drop-folder/watch
pattern).

**Incident.** The effect code (a daemon) runs under a separate,
non-interactive OS account; deploying code into its working directory
happens only via `sudo cp` + ownership change + explicit permission
bits, so the running process cannot rewrite itself. Handing off an
object for execution goes through a separate drop directory the
daemon only reads, plus a `READY` flag file the preparing side writes
last (after comparing file hashes before and after copying).

## (d) Live check at launch — a mismatch blocks, it does not silently narrow

Between freeze and launch, reality can change (the data source, the
recipient list, statuses). Launch-time code must re-check the frozen
object against the live state right before the effect, and decide
explicitly what each class of mismatch means — no silent "just count
it somehow."

Direction matters:
- a **new item** that appeared after freeze is "not included yet," not
  an incident: the effect proceeds with the frozen list, the new item
  sits out this run, logged as a warning, and waits for the next
  freeze cycle;
- an item that **disappeared or became ineligible** since freeze
  always blocks the entire run, not a silent smaller batch. An item
  the approver did not see at signing time, for an unknown reason, or
  one that explicitly asked to be excluded, needs a new human review,
  not an automatic "just skip it."

This is intentionally asymmetric: appearing and disappearing carry
different risk, and the handling should reflect that, not apply one
blanket rule either way.

**Incident (main example).** A launch-time check queried a live
system for each frozen recipient by their "primary" address field. For
4 of 46 addresses, the query found no match — because those four
people's frozen address lived in a *secondary* field (an alternate
address), not the primary one. The check classified all four as
"disappeared from the live source" — the exact rule meant to catch a
real disappearance produced a false block instead: the records
existed, were not deleted, were not suppressed, nothing had changed
at check time — the check's own query simply could not find an
existing record via the secondary field. Verified read-only before any
decision: a query by internal record ID (the same method used to build
the original list at freeze time) found all four instantly and saw
the needed address in the secondary field. The resolution was
explicitly not "loosen the rule or add an override because of a false
block" — the correct diagnosis was a defect in the check's own query,
not a defect in the "disappearance blocks" rule. Fix: narrow the
comparison key from a bare address to a (internal ID, address) pair,
and query by ID, not by a field that can live in more than one place
on the same record.

**Second incident (why a live check matters, not a one-time snapshot
at freeze).** A live suppression check (consent/deliverability status)
was added because of two technical bounce cases — protecting against
resending to addresses known not to work. Preparing the next campaign,
the same new check — independent of why it was added — also excluded
12 more addresses for a different reason: those people had an explicit
opt-out on record from a completely different, earlier campaign. The
draft shrank from 58 to 46 *before* signing; the approver stopped at
that reduction and investigated before signing anything — the
investigation showed it was not a technical bounce but a recorded
opt-out from another campaign that the new check happened to also
catch (it was added for one reason but checked a shared status field,
so it caught a second, unrelated reason too). This illustrates that
"one shared field/check covers several distinct reasons" can
accidentally widen protection beyond its original purpose — and that
this is worth noticing and investigating *before* signing (which is
what happened here), not writing off as a coincidence. It also
confirms (a)/(d): the object that will actually reach signing must be
recomputed against live data immediately before it is shown for
approval, not once early in the pipeline — the count change itself
(58→46) was the signal to investigate, not to sign as-is.

## (e) Dry run on the real object; isolation test means full assembly, not import

A dry run that only checks "the effect code imports without an
exception," or that uses a synthetic stand-in object instead of the
real signed one, gives false confidence: it can pass while the real
execution path (real files, real attachments, real code read exactly
the way the launch-time executor reads it) is never exercised at all.

Two separate rules:
1. The dry run runs on the exact signed object headed to production
   (same approval, same code, same recipient set), with a "do not
   really send" flag set at the effect layer, not substituted with
   test data.
2. The isolation test for the effect code is a full assembly of the
   final artifact (for example, an assembled message with its real
   attachment) inside an empty environment containing only the files
   pinned in the object — not merely `import`ing a module. An import
   can succeed cleanly even when assembling the artifact actually
   depends on a file outside the pinned set that would be missing at
   launch time.

**Incident (two layers of the same defect class, back to back, on one
project).**

Layer 1. The test suite exercised object assembly against a FAKE set
of pinned files (a stub fixture instead of the real rendering code) —
dozens of tests green. The real dry run on an actually signed campaign
failed on importing a neighboring pinned module with a signature
function — the loader copied pinned files in isolation but never
registered the loaded modules in the interpreter's module registry,
so a normal `import` inside the real rendering code could not find a
module that was physically sitting right there. After the first fix
(registering the module), the same error resurfaced on the next link
in the same import chain: the real module, at the *module* level (not
inside the rendering function), did a side-effect import of an
entirely unrelated module needed for a different task (resolving a
path to an external API key) that had nothing to do with assembling a
message — it was pulled in only because the whole source file gets
imported, not just the function that was needed. The stub-based tests
could not catch either layer structurally — the stub never contained
either import. Only a dry run on the real signed object caught both
layers; the tests did not.

Layer 2 (after fixing layer 1). A dedicated isolation test was
written: copy the pinned files into a clean temp directory and check
they `import` without error. Green. The very next dry run on the real
object failed assembling the message: one of the pinned files read an
image (a logo) from disk at a relative path next to itself — a hidden
file dependency that was neither a pinned file nor a hashed
attachment. The read happened inside the message-assembly function,
not at import time — import passed cleanly, assembly failed. The
isolation test was checking a property that was not the one that
mattered. Fix (for both layers): (1) the isolation test is a full
assembly of the final artifact with its attachment inside an empty
directory containing only the pinned files, not an `import`; (2) a
separate, explicit inventory of "which files does the rendering code
read from disk during assembly" — found by searching the code itself
(file-read calls), not assumed, and every file found is added to the
signed object.

## (f) A per-item ledger

A report of "N succeeded, M failed" without a per-item breakdown
(per recipient, per transaction, per record) does not let you safely
retry the failed part without risking a duplicate. The ledger must
record, per item: an identifier, the outcome, and on failure, the
error class and the literal response from the underlying system (for
example, an SMTP code and message), not only "it failed."

An interruption effect (network dropped, the server closed the
session, a provider limit) and a meaning-level rejection (the address
does not exist, the recipient declined) call for different retry
decisions: the first is "retry unchanged once the cause has cleared";
the second is "do not auto-retry, this specific item needs a separate
decision."

**Incident.** In a real production send, a daemon started getting
consecutive failures partway through a batch; response timing
(successful sends around 250-300ms, failures around 30-50ms) and the
fact that failures ran consecutively from a specific point made it
clear: this was not a problem with particular addresses, it was a
provider limit on a single SMTP session — the daemon kept sending into
an already-dead connection. A precise, per-recipient ledger (exactly
who received the message, who did not, with the response code and
text) let the team compile the exact list of non-delivered recipients
without ambiguity and retry only them, with no risk of duplicating
ones already delivered. Without that ledger, who actually received
the message would have had to be guessed from indirect signals.

## (g) Checking the checker — planted errors

A human review of the object before signing is not the only barrier.
You need a way to MEASURE what a human review actually catches:
deliberately plant N known classes of defect into a test object and
count how many the human reviewer notices unprompted. Whatever they
miss gets closed with separate automated checks that refuse to
produce a signable object when a problem is found — a hard refusal,
not a warning.

Important honesty note: if the checks cover exactly N discovered
defect classes, "N of N checks pass" says something only about those
N classes — not that no other defects exist, and not that a future,
different defect class will be caught by the same mechanism.

A second, separate aspect of the same principle: any regression check
(comparing "before" against "after") catches only *differences*
between states. If the same defect is present identically in both the
old and the new state, byte-for-byte equality between them says
nothing about that defect — it is simply hidden the same way in both.

**Incident.** A human reviewer shown an object with three
deliberately planted defect classes (an internal data inconsistency, a
mismatch against the source, a date mismatch between a header and the
underlying data) caught one of the three unassisted. The other two
were closed with dedicated automated checks built as a mandatory
refusal before the object could be shown for signing, not as advice
to "pay closer attention." Separately, verified against the actual
record (not from memory): a later regression check, run during a
refactor, compared the entire assembled message artifact byte for
byte, headers included — and still did not find a broken unsubscribe
header (see (a)). The reason was not that headers were out of scope
for the comparison — they were in scope. The reason is that the
defect was present identically both before and after the compared
refactor (it had been introduced by an earlier, separate change — not
the one the regression check was verifying) — byte-for-byte equality
between "before" and "after" can never notice something broken
identically in both.

## (h) Confirming the check actually ran

Any event-driven mechanism (a watched folder, a schedule, a webhook)
needs a separate, externally visible signal that "the event happened
and reached the code under test" — independent of the effect's own
log. Silence in the main log on an event-driven trigger means ONE OF
TWO things: "there were no events" or "there was an event, but the
process never reached the code that writes to that log" — and from
the outside, without a separate confirmation channel, those two cases
look identical.

**Incident.** On the first live end-to-end run through a system task
scheduler (three OS principals, per (c)), the executor process did not
start AT ALL: the configured path for its standard output/error
pointed at a directory the executor had no write permission on. The
scheduler failed at startup with a configuration-error code while
trying to open the output file — the process never reached a single
line of its own code.

From the outside this looked EXACTLY like "the event has not happened
yet": the drop folder sat untouched, the outbox was silent, the ledger
was silent — the same observation as "there is simply nothing to
process yet." The difference between "the check ran and failed" and
"the check never ran at all" was visible ONLY through separate
scheduler-level diagnostics (last exit code, run count) — none of the
effect system's own artifacts (outbox, ledger, drop folder) showed it.

Broader lesson, beyond this one bug: a trigger that silently fails to
fire (for whatever reason — permissions, a crashed process,
misconfiguration) is externally indistinguishable from a trigger that
simply had no reason to fire. Fix: (1) a non-zero process exit code on
an error-state outcome — an observable failure signal outside the
outbox/ledger that the scheduler or system log itself sees; (2) an
outbox entry on ANY outcome of processing, not only on success; (3) a
separate confirmation channel, independent of the main ledger, for
"the trigger fired and reached the code under test" — the absence of
an error in the main ledger, by itself, cannot be told apart from the
absence of events, for an event-driven mechanism.

## Rollout order (short)

1. Describe the effect and list literally everything that influences
   it — this is the draft composition of the freeze object (a).
2. Separate the "prepares the object" role from the "signs it" role —
   different keys/secrets, different access (b).
3. Move the effect itself to a separate OS principal, whose deploy is
   not something the executor does to itself (c).
4. Add a live check right before the effect, with an explicit policy
   by direction of mismatch (d).
5. Build a dry run on the real signed object and a full-assembly
   isolation test, not an import check (e).
6. Add a per-item ledger with the underlying system's error class and
   literal response on failure (f).
7. Measure human review with planted errors; close the gap with
   automated checks before anything is shown for signing (g).
8. For any event-driven trigger, add a separate confirmation channel
   that the event reached the code — not just silence in the main log
   (h).

A working demonstration of (a)-(g) on synthetic data is in
`reference/demo/run_demo.py` (about 15 minutes to read and run; only
`stdlib` + `cryptography` + `jcs`, no OS secrets — file-based keys).
(h) concerns a specific scheduler/infrastructure failure mode and is
not covered by the synthetic demo.
