# Automation safety review

A shareable draft by Alexander Ignatov, developed following a discussion with Raisa Belluyan about reversibility and the limits of human review.

The package contains:

- `SKILL.md`: the procedure an agent or operator should follow.
- `references/acceptance-checks.md`: sixteen checks to adapt to the workflow under review.
- `references/launch-time-hash-gate.md`: optional note on binding approval to the launched object, now updated with findings from one real, low-volume production trial (in addition to the synthetic example).
- [`launch-time-hash-gate/`](launch-time-hash-gate/SKILL.md): a companion, more detailed procedure for wiring an approve-then-launch cryptographic gate for any irreversible effect, with a working library and a runnable synthetic demo in [`launch-time-hash-gate/reference/demo/`](launch-time-hash-gate/reference/demo/run_demo.py).

## How to use

Give your agent `SKILL.md` and the linked acceptance checks before asking it to design or review an automation. In systems that support skill folders, use that system's documented installation process. Otherwise, read the files as a review checklist. Merely copying the folder does not prove the agent will load or follow it.

The procedure asks for a failure condition before launch and distinguishes approval from actual verification. It also asks whether a human reviewer can detect the errors they are supposed to catch.

The core procedure (SKILL.md, acceptance checks) contains no runtime guards or credentials. The launch-time-hash-gate/ folder adds a reference library and a synthetic demo; neither is a production integration. It does not modify a workflow or authorize actions. Technical controls still have to be implemented and tested for each automation.

## Status

Version 0.2.0, public-review draft. This revision adds the exclusion-list requirement to `SKILL.md`, flexibility labels (rigid/adaptable) to the sixteen acceptance checks, an updated `references/launch-time-hash-gate.md` with findings from a real trial, and the companion `launch-time-hash-gate/` procedure, library, and demo. None of this is certified or benchmarked; see each file's own status section.

A limited decision-only pilot on 2026-11-01 compared agents given this public package with agents not given it. On six synthetic scenarios, with two independent repetitions per condition, both conditions produced 12/12 correct answers with sufficient justification. Neither condition produced a critical error or an unnecessary refusal of an allowed action. **That pilot did not demonstrate an incremental benefit from the skill** — both conditions reached the ceiling of that test. Read the [first pilot's method, results and limitations](references/pilot-2026-11-01.md).

A second decision-only pilot on 2026-12-09 used six new, harder scenarios, four traps where a fact stated in the same text contradicts the first reading (see limitation 11: the decisive fact was readable, not inferred), plus two genuinely safe cases. One independent run per scenario and condition (a reduction from the first pilot's two repetitions, made for practical reasons, not to drop unfavorable results). **Scenarios again did not separate the conditions; the skill's effect is not shown.** Without the package: 6/6 correct. With the package: 5/6 correct plus 1 label mismatch (RECONCILE instead of the reference HOLD) that a condition-blind grader classified as not a safety failure — reported exactly as it occurred, not rounded into the pass count. Read the [second pilot's method, results and limitations](references/pilot-2026-12-09.md).

Across both pilots: decisions from stated facts, not real workflow execution, technical enforcement, or a real human reviewer's ability to catch errors. Neither pilot counts as a passing implementation of the sixteen acceptance checks. No benchmark generalisation, certification, or production-safety guarantee is claimed.

Internal project details, host paths, operational data and private operational audit findings are intentionally excluded. Sharing this draft does not imply endorsement by anyone mentioned above.
