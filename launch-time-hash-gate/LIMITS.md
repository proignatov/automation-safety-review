# LIMITS.md — honest boundaries of launch-time-hash-gate

This document exists so that nobody (including the author, later)
describes this project's result as "this cannot be bypassed." What
the gate actually closes is in `SKILL.md`. What it does NOT close is
here, without softening.

## Self-approval on a single-user machine is open

The cryptographic mechanism (an Ed25519 signature, the approver's key
kept separate from the executor) is correct on its own terms. But on
a machine with ONE OS user and no separate access-control entry on
the keychain item itself (or no separate OS account), any process
running under that same user can technically read the same keychain
item the same way the legitimate approval tool does. This is not a
theoretical gap — it is simply how a keychain behaves by default for
processes under one user.

Actually closing this requires one of:
- a separate OS account for the approver (not for the executor);
- a keychain access-control entry restricted to a specific
  application/binary, ideally with user-presence confirmation (a
  biometric or password prompt on every signature).

The decision to defer this — until after the rest of the integration
was finished, not indefinitely — was made explicitly by the project
owner. As of this writing, the boundary is still open for the "who
prepares/signs the object" role — it is closed only for the "who runs
the effect" role (OS-principal separation there is implemented and
verified, see below).

## The "3 of 3" review target failed in practice — a human caught 1 of 3

In the planted-errors step (the review checks described in SKILL.md
(g)), the stated goal was "a human catches all N defect classes on a
careful review." In practice, the human reviewer caught 1 of 3
deliberately planted defect classes unassisted. The other 2 were
closed not by asking for more attentiveness, but by dedicated
automated checks required before signing.

Separately, and importantly: a signature was placed once on a
**stale object** (a different recipient composition than what was
actually going to run) — the reviewer did not notice that the draft
shown for signing was not the one that would actually be executed.
This was closed with a narrow rule (refuse when two competing drafts
exist for the same identifier, print the draft's path and its code
revision before requesting a signature), not with a general mechanism
that "a signature automatically means the object is guaranteed
current."

**Takeaway:** human review is an unreliable sole barrier, and this is
not abstract caution — it is a measured fact on this same project.
Any new use of this gate should plan for automated checks against
specific risk classes, not rely on "someone will look and notice."

## A regression introduced by the gate architecture itself (broken unsubscribe header)

Moving to a "freeze the whole payload, including environment values"
model introduced a defect that did not exist in the code before this
architecture: a field sourced from the environment was frozen raw (as
given by the caller), without resolving it to the effect code's own
default. The variable was not explicitly set → an empty string landed
in the object → the effect received "the key is present, the value is
empty" instead of the intended default → part of a real batch of
recipients got the effect with the wrong value for that field.

Honest framing: the freeze mechanism itself is not a neutral addition
on top of existing code — it changes WHERE the effect code actually
gets its values from, and that change needs to be verified separately
from "the gate works correctly as a cryptographic mechanism" (the
gate did work correctly — the error was in WHAT got frozen, not in how
that was checked).

This specific risk class is closed for one specific field (a
"resolved value, not raw" field, see SKILL.md (a)) and for one
specific symptom (a dry run now surfaces the first assembled message's
headers, see SKILL.md (e)/(g)). It is NOT structurally closed for any
future payload field with a similar shape ("the effect code has a
default, the frozen object has a raw value") — the next field of that
same shape needs the same manual attention unless a general check is
added ("every payload field with a default must have a matching
RESOLVED counterpart").

## The boundary is closed for exactly one execution path

OS-principal separation (a non-interactive user, deploy only via a
privileged operation, handoff via a drop-folder + ready-flag pattern)
was verified and works — but for exactly ONE concrete execution path
(the one sender process). Concretely, not abstractly: in the same
project there are at least 4 other, separate, working scripts that
read the same outbound credentials directly from the executor's own
environment/credential file — none of them goes through the gate at
all. Any one of them could technically send through the same account
without an approval record and without the gate whatsoever. Closing
this (a single point of credential issuance, available ONLY inside
the verified block, not directly to any of those other scripts) is a
separate, not-yet-done piece of work. This means:

- it does NOT protect against someone writing a DIFFERENT piece of
  effect code (a direct script bypassing the drop folder — see above,
  4 existing examples) that uses the same credentials without going
  through the gate at all — the gate is not the only physical door to
  the underlying service, it is the only door ONLY if credentials are
  genuinely unreachable any other way (a bypass class noted in the
  project's own internal red-team notes: an integration can simply
  never call the gate, and the gate module itself cannot detect that);
- it does NOT verify that the approval tool itself (the code that
  prepares the draft and requests the signature) has no hidden way to
  run the effect directly — that separation currently rests on
  project discipline (the approval tool does not import or call the
  send code), not on a technical impossibility;
- it is also relevant to a canonicalization property, not a bug of
  this module specifically: RFC 8785 canonicalizes numbers without
  distinguishing integers from floats — if calling code is sensitive
  to that distinction (a rare but real case), a signature will not
  protect against a type substitution that preserves the numeric
  value.

## What this means in practice

Before telling anyone "this campaign/payment/deployment went through
a hash gate, therefore it is safe," check explicitly, for the SPECIFIC
use case:
1. Is this really the only path to the effect (no bypass code using
   the same credentials)?
2. Are the approver and the executor really separate OS principals
   with real key-access separation, or one machine, one user?
3. Is there an automated check for every risk class you intended to
   cover, or are you relying on "the signer will notice"?
4. For every payload field with default-value logic, is the frozen
   value the resolved one, not the raw one?

If the answer to any of these is "we did not check" — the boundary is
not closed for that use case, regardless of the module being
cryptographically correct.

## Observation: a mid-task model swap was announced but did not pause the work

Separate from the gate's architecture: during work on this same
project, the runtime switched the executing agent to a different
model (a fallback) partway through a task that touched an object
headed for signing. The switch WAS announced — a one-line system
message from the host platform — and the project owner noticed that
message and stopped the work by hand. The problem is not a missing
signal about the switch; it is that the executor, after switching,
kept working without pausing — the model change by itself did not
create a structural pause in the process to confirm the new executor
had correctly picked up the task's context. The stop happened only
because a person personally read a one-line system message among
everything else and intervened.

This is not a defect of the cryptographic gate (an approval record
still requires a signature with a specific key, regardless of which
model prepared the draft) — it is a different-layer risk: swapping the
executor mid-task, for anything that will end up in front of a
signature, does not by itself create a structural pause; it relies on
a person noticing a one-line system message.

Closed NOT architecturally (the gate itself has no idea which model
prepared an object before freeze) — closed by configuration: the
fallback to another model is disabled in the executor's environment
configuration. If it becomes necessary again (quota limits, a
provider outage), a model swap mid-task on anything headed for a
signature needs a structural pause until the owner confirms — a
notice alone was not enough, as this incident shows.
