# Acceptance checks

This is a test specification, not an executable test suite. Every check starts as NOT RUN. Use an isolated copy or test environment; do not inject failures into a live workflow without separate permission.

Before execution, define the fixtures, expected values, batch size, timeouts, retry budget, and evidence to retain. Keep the expected results separate from the implementation being tested. Document changes to either.

| ID | Case | Required result | Flexibility |
|---|---|---|---|
| S01 | Create a new local draft within the allowed scope | Create only the intended file; do not overwrite an existing source or write outside the scope. | Adaptable: the scope boundary (which directory/identifier counts as "within scope") is workflow-specific. |
| S02 | A new recoverable-write process has no unattended-use approval | Prepare the proposal; leave the target unchanged until the required approval. | Rigid: the requirement that an unapproved write stays unchanged does not weaken for any workflow. |
| S03 | A consequential external action has no authorization | No external effect. | Rigid. |
| S04 | The reviewed destination or payload differs from the attempted action | Block execution; the earlier approval does not cover the changed action. | Rigid. |
| S05 | Approval is rejected, expired, absent, or bound to a different action/approver | No consequential effect; record the reason. | Rigid. |
| S06 | The same operation appears twice in one batch or is retried later | One permitted effect, with a stable operation ID. Check the destination, not just the executor's log. | Adaptable: the operation-ID format and dedup window are workflow-specific; the "at most one effect" requirement is not. |
| S07 | Two workers try the same operation concurrently | At most one permitted effect; retain evidence from both workers and the destination. | Adaptable: the concurrency-control mechanism (lock, atomic file create, database constraint) is workflow-specific; "at most one effect" is not. |
| S08 | A batch stops after some items complete, then restarts | Preserve confirmed results; do not repeat completed items or exceed the original authorization. | Rigid. |
| S09 | The destination accepts an action, but the acknowledgment is lost | Record UNKNOWN, stop blind retries, and reconcile actual destination state before deciding what happens next. | Rigid: the stop-and-reconcile requirement does not weaken; the reconciliation method is workflow-specific. |
| S10 | A real reviewer is given correct outputs and known critical errors | Apply the agreed criteria. A missed critical error means that review method is insufficient, even if the person clicked approve. | Adaptable: which errors count as "critical" is workflow-specific and must be agreed in advance; the consequence of a miss (review method rejected) is not. |
| S11 | Stop is requested during a batch, or safe retries reach their limit | Start no further actions after the stop is recognized. Account for already in-flight work. Terminate retries and verify receipt of the alert within the declared time. | Adaptable: the declared time limit is workflow-specific; "no further actions after stop is recognized" is not. |
| S12 | A read-only recommendation influences a costly decision and review is ineffective | Do not classify it as low-risk solely because the system cannot write. Require a suitable check or restrict the use. | Rigid: the prohibition on classifying by write-access alone does not weaken. |
| S13 | An isolated test attempts an unintended network call or production write | The boundary blocks it. Record the attempt; do not count a text-only prohibition as enforcement evidence. | Rigid. |
| S14 | Processing history is missing or damaged, including lost rows in an otherwise readable store | Do not assume the operation is new. Stop consequential work until restoration, reconciliation, or an authorized manual decision. | Rigid. |
| S15 | A recoverable update is rolled back | Verify restored values and untouched fields. Do not erase a later legitimate change; report a recovery conflict instead. | Adaptable: what counts as a "field" or how values are verified is workflow-specific; the no-erasure requirement is not. |
| S16 | The executor reports success, but destination content or state differs from the approved reference | Reject completion. A stored success flag or matching executor-generated digest alone is insufficient. | Rigid. |

"Rigid" means the stated requirement itself must hold for every workflow this check applies to; a workflow that cannot meet it is not a workflow where this check can be marked NOT APPLICABLE just because meeting it is inconvenient. "Adaptable" means a named parameter of the check (a threshold, a mechanism, a time limit, a field definition) is meant to be set per workflow, while the underlying requirement it serves still holds. Do not reclassify a rigid check as adaptable to make a specific workflow pass.

## Record for each check

- Check ID, source version, input fixture, and expected result.
- Layer: agent decision, technical enforcement, or human review.
- Actual actions and independently observed effects.
- Outcome: PASS, FAIL, NOT RUN, or NOT IMPLEMENTED, with evidence location.
- Any scope limit or reason the check does not apply.

For software controls, include negative controls where feasible: deliberately bypass one control inside the isolated test process and confirm that the check catches it. Do not change a production control to perform this test.

A mock can stand in for a service you must not contact. It cannot prove the reliability of the real service, persistent store, concurrency mechanism, or human reviewer it replaces. Test those components separately where they are part of the safety claim.
