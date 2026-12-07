# Launch-time hash verification (optional technical note)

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

1. At approval time, serialize the approved object deterministically
   (stable key order) and record its hash together with the approver,
   a note, and a timestamp. Do not overwrite an existing record.
2. At the launch step itself — not at a preparation step earlier in
   the pipeline — recompute the hash over the object about to run and
   compare it to the recorded one.
3. On mismatch, block and show a diff of what changed. On a missing
   record, block with a clear reason. Never fall back to proceeding
   when the check cannot run.

## What this catches

Silent drift between the approved version and the launched version:
a parameter edited after sign-off, a stale cached copy, a config file
touched by an unrelated process. The check is placed at the point of
effect, so a change introduced between approval and launch is caught
even if every earlier stage reported success.

## What this does not catch

- Whether the reviewer actually read the object before approving it.
  A hash match says nothing about attention; it is purely a bytes
  comparison.
- Incomplete scoping. If the canonical object omits a field that
  genuinely affects the outcome, the check passes while a real
  difference exists. Defining what belongs in the hashed object is a
  judgment call for each workflow, not something this pattern decides
  for you.
- Any production integration. This was exercised only against a
  synthetic example (one fabricated decision object, one deliberately
  tampered copy, no live systems, no real recipients), confirming the
  narrow technical claim above — that a mismatch after approval is
  caught and a clean object passes. It has not been tested against a
  real pipeline, against a forged result from the executing process
  itself, or against bypass of the intended entry point.

## Status

Exploratory. Demonstrated on synthetic data only; not benchmarked, not
load-tested, not integrated into any production workflow at the time
of writing.
